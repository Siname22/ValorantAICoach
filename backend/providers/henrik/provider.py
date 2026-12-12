from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from time import monotonic, perf_counter
from typing import NoReturn
from urllib.parse import quote

import httpx

from backend.providers.base.exceptions import (
    AuthenticationError,
    HTTPProviderError,
    NotFoundError,
    RateLimitError,
)
from backend.providers.base.models import ProviderHealth, ProviderStatus
from backend.providers.base.provider import BaseProvider

from .client import HenrikHTTPClient
from .config import HenrikConfig
from .durability import DurableQuota
from .exceptions import (
    HenrikAuthenticationError,
    HenrikError,
    HenrikNotFoundError,
    HenrikRateLimitError,
    HenrikResponseError,
)
from .models import HenrikMatch, HenrikMMRData, HenrikPlayer, HenrikRank, HenrikResponse
from .rate_limit import (
    DEFAULT_HEALTH_CACHE_TTL_SECONDS,
    HenrikMetrics,
    OutboundRateLimiter,
)


@dataclass
class _InFlightAccount:
    task: asyncio.Task[HenrikPlayer]
    waiters: int = 0


class HenrikProvider(BaseProvider):
    """
    Implementation of HenrikDev provider for Valorant player data.
    Uses HenrikHTTPClient for global rate limiting, concurrency, and budget control.
    """

    def __init__(
        self,
        config: HenrikConfig,
        *,
        quota: DurableQuota | None = None,
        limiter: OutboundRateLimiter | None = None,
        semaphore: asyncio.Semaphore | None = None,
        metrics: HenrikMetrics | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] | None = None,
        sleeper: Callable[[float], Awaitable[None]] | None = None,
        health_cache_ttl_seconds: float = DEFAULT_HEALTH_CACHE_TTL_SECONDS,
    ) -> None:
        super().__init__(config)
        self.config: HenrikConfig = config
        self._limiter = limiter
        self._semaphore = semaphore
        self._metrics = metrics
        self._quota = quota
        self._transport = transport
        self._clock_override = clock
        self._clock = monotonic if clock is None else clock
        self._sleeper = sleeper
        self._health_cache_ttl_seconds = max(0.0, health_cache_ttl_seconds)
        self._health_cache: tuple[float, ProviderHealth] | None = None
        self._inflight_accounts: dict[tuple[str, str], _InFlightAccount] = {}

    @property
    def name(self) -> str:
        return "henrik"

    @property
    def client(self) -> HenrikHTTPClient:
        """Lazily initializes and returns the HenrikHTTPClient."""
        if self._client is None:
            self._client = HenrikHTTPClient(
                self.config,
                quota=self._quota,
                limiter=self._limiter,
                semaphore=self._semaphore,
                metrics=self._metrics,
                transport=self._transport,
                clock=self._clock_override,
                sleeper=self._sleeper,
            )
        return self._client  # type: ignore[return-value]

    @property
    def metrics(self) -> HenrikMetrics:
        return self.client.metrics

    @property
    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": self.config.api_key} if self.config.api_key else {}

    async def health_check(self) -> ProviderHealth:
        """
        Performs a bounded health check on the HenrikDev API.
        Returns DEGRADED without hitting upstream if a 429 cooldown is active,
        and caches results in memory for health_cache_ttl_seconds.
        """
        if self.client.limiter.current_cooldown_remaining() > 0:
            return ProviderHealth(
                status=ProviderStatus.DEGRADED,
                message="HenrikDev rate limit cooldown active",
                latency_ms=0.0,
            )

        now = self._clock()
        if (
            self._health_cache is not None
            and self._health_cache_ttl_seconds > 0
            and (now - self._health_cache[0]) < self._health_cache_ttl_seconds
        ):
            self.metrics.inc_cache_hit("health")
            return self._health_cache[1]

        started = perf_counter()
        try:
            response = await self.client.get(
                f"/status/{quote(self.config.health_region, safe='')}",
                headers=self._auth_headers,
            )
            if response.status_code == 200:
                health = ProviderHealth(
                    status=ProviderStatus.HEALTHY,
                    message="HenrikDev API is reachable",
                    latency_ms=(perf_counter() - started) * 1000,
                )
            else:
                health = ProviderHealth(
                    status=ProviderStatus.DEGRADED,
                    message=f"Unexpected status: {response.status_code}",
                    latency_ms=(perf_counter() - started) * 1000,
                )
        except Exception as error:
            message = "HenrikDev health check failed"
            if isinstance(error, HTTPProviderError) and error.status_code is not None:
                message += f" (HTTP {error.status_code})"
            health = ProviderHealth(
                status=ProviderStatus.UNHEALTHY,
                message=message,
                latency_ms=(perf_counter() - started) * 1000,
            )

        self._health_cache = (self._clock(), health)
        return health

    async def _fetch_account(
        self, key: tuple[str, str], entry: _InFlightAccount, name: str, tag: str
    ) -> HenrikPlayer:
        endpoint = f"/account/{quote(name, safe='')}/{quote(tag, safe='')}"
        try:
            response = await self.client.get(endpoint, headers=self._auth_headers)
            return (
                HenrikResponse[HenrikPlayer]
                .model_validate(response.json(), strict=True)
                .data
            )
        except Exception as e:
            self._handle_henrik_error(e)
        finally:
            if self._inflight_accounts.get(key) is entry:
                self._inflight_accounts.pop(key, None)

    async def get_account(self, name: str, tag: str) -> HenrikPlayer:
        """
        Fetches account information by name and tag with cancellation-safe
        in-flight single-flight deduplication for concurrent identical lookups.
        """
        key = (name.strip().casefold(), tag.strip().casefold())
        entry = self._inflight_accounts.get(key)
        if entry is None or entry.task.done():
            entry = _InFlightAccount(task=None)  # type: ignore[arg-type]
            entry.task = asyncio.create_task(self._fetch_account(key, entry, name, tag))
            self._inflight_accounts[key] = entry
        else:
            self.metrics.inc_cache_hit("single_flight")

        entry.waiters += 1
        try:
            return await asyncio.shield(entry.task)
        finally:
            entry.waiters -= 1
            if entry.waiters == 0:
                if self._inflight_accounts.get(key) is entry:
                    self._inflight_accounts.pop(key, None)
                if not entry.task.done():
                    entry.task.cancel()
                    with suppress(asyncio.CancelledError, Exception):
                        await entry.task

    async def get_matches(self, region: str, name: str, tag: str) -> list[HenrikMatch]:
        """
        Fetches stored lifetime summaries for a player; history may be incomplete.
        """
        endpoint = (
            f"/stored-matches/{quote(region, safe='')}/"
            f"{quote(name, safe='')}/{quote(tag, safe='')}"
        )
        try:
            response = await self.client.get(endpoint, headers=self._auth_headers)
            return (
                HenrikResponse[list[HenrikMatch]]
                .model_validate(response.json(), strict=True)
                .data
            )
        except Exception as e:
            self._handle_henrik_error(e)

    async def get_rank(self, region: str, name: str, tag: str) -> HenrikRank:
        """Fetch current rank and RR, rather than ELO or the last-match RR change."""
        base_url = httpx.URL(self.config.base_url.rstrip("/") + "/")
        endpoint = str(
            base_url.join(
                f"../v2/mmr/{quote(region, safe='')}/"
                f"{quote(name, safe='')}/{quote(tag, safe='')}"
            )
        )
        try:
            response = await self.client.get(endpoint, headers=self._auth_headers)
            current = (
                HenrikResponse[HenrikMMRData]
                .model_validate(response.json(), strict=True)
                .data.current_data
            )
            return HenrikRank(
                tier_name=current.currenttierpatched,
                points=current.ranking_in_tier,
                rank_icon_url=current.images.small if current.images else None,
            )
        except Exception as e:
            self._handle_henrik_error(e)

    def _handle_henrik_error(self, error: Exception) -> NoReturn:
        """Maps generic provider errors to Henrik-specific exceptions."""
        if isinstance(error, HenrikError):
            raise error
        if isinstance(error, RateLimitError):
            message = "HenrikDev request failed"
            if error.status_code is not None:
                message += f" (HTTP {error.status_code})"
            raise HenrikRateLimitError(
                message,
                status_code=error.status_code,
                retry_after=getattr(error, "retry_after", None),
            ) from error
        if isinstance(error, HTTPProviderError):
            error_type: type[HenrikError] = HenrikError
            if isinstance(error, AuthenticationError):
                error_type = HenrikAuthenticationError
            elif isinstance(error, NotFoundError):
                error_type = HenrikNotFoundError
            message = "HenrikDev request failed"
            if error.status_code is not None:
                message += f" (HTTP {error.status_code})"
            raise error_type(message, status_code=error.status_code) from error
        if isinstance(error, (ValueError, TypeError)):
            raise HenrikResponseError(
                "HenrikDev returned invalid response data"
            ) from error
        raise HenrikError("HenrikDev request failed") from error

    async def close(self) -> None:
        """Cancel any pending in-flight account fetches and close HTTP client."""
        entries = list(self._inflight_accounts.values())
        self._inflight_accounts.clear()
        for entry in entries:
            if not entry.task.done():
                entry.task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await entry.task
        await super().close()
