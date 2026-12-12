"""HenrikDev-specific HTTP client with global rate limiting and timeouts."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from backend.providers.base.client import BaseHTTPClient
from backend.providers.base.exceptions import RateLimitError
from backend.providers.base.exceptions import TimeoutError as ProviderTimeoutError

from .config import HenrikConfig
from .durability import DurableQuota, QuotaUnavailable
from .rate_limit import (
    HenrikMetrics,
    InMemoryHenrikRateLimiter,
    LocalRateLimitExceeded,
    OperationBudgetExceeded,
    OutboundRateLimiter,
    classify_operation,
    get_shared_henrik_coordinator,
)

logger = logging.getLogger(__name__)


class _ReservedTransport(httpx.AsyncBaseTransport):
    """Fence every wire attempt, including direct AsyncClient usage."""

    def __init__(
        self,
        quota: DurableQuota,
        inner: httpx.AsyncBaseTransport,
        metrics: HenrikMetrics,
    ):
        self.quota = quota
        self.inner = inner
        self.metrics = metrics

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        try:
            ticket = await self.quota.reserve()
        except QuotaUnavailable:
            self.metrics.quota_unavailable += 1
            raise
        except LocalRateLimitExceeded:
            self.metrics.rejected_by_quota += 1
            raise
        self.metrics.inc_request(classify_operation(request.url.path))
        response = await self.inner.handle_async_request(request)
        try:
            # Commit headers before reading the body, even if it later stalls.
            await self.quota.finish(ticket, response.status_code, response.headers)
        except BaseException as exc:
            if isinstance(exc, QuotaUnavailable):
                self.metrics.quota_unavailable += 1
            await response.aclose()
            raise
        return response

    async def aclose(self) -> None:
        await self.inner.aclose()


class HenrikHTTPClient(BaseHTTPClient):
    """HTTP client for HenrikDev enforcing global rate limits, concurrency,
    total operation budgets, zero retries on 429, and PII-free request logs.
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
    ) -> None:
        super().__init__(config, provider_name="henrik")
        self.config: HenrikConfig = config
        self._quota = quota
        self._transport = transport
        self._clock: Callable[[], float] = time.monotonic if clock is None else clock
        self._sleeper: Callable[[float], Awaitable[None]] = (
            asyncio.sleep if sleeper is None else sleeper
        )

        if (
            limiter is None
            and semaphore is None
            and metrics is None
            and clock is None
            and sleeper is None
        ):
            coordinator = get_shared_henrik_coordinator(config)
            self.metrics = coordinator.metrics
            self.limiter: OutboundRateLimiter = coordinator.limiter
            self._semaphore = coordinator.semaphore
        else:
            self.metrics = metrics or HenrikMetrics()
            if limiter is not None:
                self.limiter = limiter
            else:
                self.limiter = InMemoryHenrikRateLimiter(
                    rate_per_minute=config.rate_limit_per_minute,
                    burst=min(
                        max(6, config.max_concurrency), config.rate_limit_per_minute
                    ),
                    metrics=self.metrics,
                    clock=self._clock,
                    sleeper=self._sleeper,
                )
            self._semaphore = semaphore or asyncio.Semaphore(config.max_concurrency)

    async def get_client(self) -> httpx.AsyncClient:
        """Lazily initialize the httpx.AsyncClient with granular timeouts."""
        # Only the built-in no-retry transport can perform real network I/O.
        if (
            self._transport is not None
            and type(self._transport) is not httpx.MockTransport
        ):
            raise QuotaUnavailable()
        if self._quota is None and self._transport is None:
            raise QuotaUnavailable()
        if self._client is None or self._client.is_closed:
            timeout = httpx.Timeout(
                connect=min(3.0, self.config.timeout),
                read=self.config.timeout,
                write=min(5.0, self.config.timeout),
                pool=min(3.0, self.config.timeout),
            )
            client_kwargs: dict[str, Any] = {
                "base_url": self.config.base_url,
                "timeout": timeout,
                "headers": self.config.default_headers,
            }
            if self._quota is not None:
                inner = self._transport or httpx.AsyncHTTPTransport(
                    retries=0, trust_env=False
                )
                client_kwargs["transport"] = _ReservedTransport(
                    self._quota, inner, self.metrics
                )
            else:
                client_kwargs["transport"] = self._transport
            self._client = httpx.AsyncClient(**client_kwargs)
        return self._client

    def _log_henrik_request(
        self, method: str, operation: str, status_code: int, duration_ms: float
    ) -> None:
        logger.info(
            "Provider: henrik | Method: %s | Operation: %s | "
            "Status: %s | Duration: %.2fms",
            method,
            operation,
            status_code,
            duration_ms,
        )

    async def request(
        self,
        method: str,
        endpoint: str,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        auth_type: str | None = None,
        **kwargs: Any,
    ) -> httpx.Response:
        normalized_endpoint = self._normalize_endpoint(endpoint)
        operation = classify_operation(endpoint)

        request_headers = dict(headers or {})
        if auth_type == "api_key" and self.config.api_key:
            request_headers["X-API-Key"] = self.config.api_key
        elif auth_type == "bearer" and self.config.api_key:
            request_headers["Authorization"] = f"Bearer {self.config.api_key}"

        budget = self.config.total_timeout_seconds
        deadline = self._clock() + budget
        try:
            async with asyncio.timeout(budget):
                return await self._request_with_deadline(
                    method,
                    normalized_endpoint,
                    operation,
                    deadline,
                    params=params,
                    json=json,
                    headers=request_headers,
                    **kwargs,
                )
        except TimeoutError as exc:
            self.metrics.timeouts += 1
            raise ProviderTimeoutError(
                "HenrikDev total operation timeout exceeded"
            ) from exc

    async def _request_with_deadline(
        self,
        method: str,
        normalized_endpoint: str,
        operation: str,
        deadline: float,
        **request_options: Any,
    ) -> httpx.Response:
        client = await self.get_client()
        for attempt in range(self.config.retries + 1):
            remaining = deadline - self._clock()
            if remaining <= 0:
                self.metrics.timeouts += 1
                raise ProviderTimeoutError("HenrikDev total operation timeout exceeded")

            cooldown_remaining = self.limiter.current_cooldown_remaining()
            if cooldown_remaining > 0:
                self.metrics.rejected_by_quota += 1
                raise RateLimitError(
                    "HenrikDev rate limit cooldown active",
                    status_code=429,
                    retry_after=cooldown_remaining,
                )

            try:
                async with asyncio.timeout(remaining):
                    await self._semaphore.acquire()
            except TimeoutError as exc:
                self.metrics.timeouts += 1
                raise ProviderTimeoutError(
                    "HenrikDev concurrency wait timed out"
                ) from exc

            retry_backoff: float | None = None
            response: httpx.Response | None = None
            started = 0.0
            try:
                await self.limiter.acquire(deadline=deadline)
                # No redirect or network retry may bypass the per-attempt ledger.
                if request_options.get("follow_redirects") or request_options.get(
                    "auth"
                ):
                    raise QuotaUnavailable()
                remaining_after_limit = deadline - self._clock()
                if remaining_after_limit <= 0:
                    self.metrics.timeouts += 1
                    raise ProviderTimeoutError(
                        "HenrikDev total operation timeout exceeded"
                    )

                started = self._clock()
                if self._quota is None:
                    self.metrics.inc_request(operation)
                self.metrics.active_concurrency += 1
                if (
                    self.metrics.active_concurrency
                    > self.metrics.max_observed_concurrency
                ):
                    self.metrics.max_observed_concurrency = (
                        self.metrics.active_concurrency
                    )
                try:
                    async with asyncio.timeout(remaining_after_limit):
                        response = await client.request(
                            method=method,
                            url=normalized_endpoint,
                            timeout=min(self.config.timeout, remaining_after_limit),
                            **request_options,
                        )
                finally:
                    self.metrics.active_concurrency -= 1
            except LocalRateLimitExceeded as exc:
                raise RateLimitError(
                    "HenrikDev outbound rate limit exceeded",
                    status_code=429,
                    retry_after=exc.retry_after,
                ) from None
            except OperationBudgetExceeded as exc:
                self.metrics.timeouts += 1
                raise ProviderTimeoutError(
                    "HenrikDev operation timeout exceeded while waiting for quota"
                ) from exc
            except (httpx.TimeoutException, httpx.NetworkError, TimeoutError) as e:
                self.metrics.timeouts += 1
                logger.warning(
                    "henrik request failed on operation=%s (attempt %s/%s): %s",
                    operation,
                    attempt + 1,
                    self.config.retries + 1,
                    type(e).__name__,
                )
                # A missing response leaves a durable unresolved reservation.
                if self._quota is None and attempt < self.config.retries:
                    candidate = min(self.config.backoff_factor * (2**attempt), 3.0)
                    if self._clock() + candidate < deadline:
                        retry_backoff = candidate
                if retry_backoff is None:
                    raise ProviderTimeoutError("HenrikDev request timed out") from e
            finally:
                self._semaphore.release()

            if retry_backoff is not None:
                self.metrics.retries += 1
                if retry_backoff > 0:
                    await self._sleeper(retry_backoff)
                continue

            assert response is not None
            duration_ms = max(0.0, (self._clock() - started) * 1000.0)
            self._log_henrik_request(
                method, operation, response.status_code, duration_ms
            )
            cooldown = self.limiter.on_response(response.status_code, response.headers)

            if response.is_success:
                return response

            if response.status_code == 429:
                # Never automatically retry HTTP 429 on HenrikDev.
                raise RateLimitError(
                    "HTTP Error 429: Rate Limited",
                    status_code=429,
                    response_body=response.text,
                    retry_after=cooldown,
                )

            if (
                response.status_code in (502, 503, 504)
                and attempt < self.config.retries
            ):
                if self._clock() >= deadline:
                    self.metrics.timeouts += 1
                    raise ProviderTimeoutError(
                        "HenrikDev total operation timeout exceeded"
                    )
                candidate = min(self.config.backoff_factor * (2**attempt), 3.0)
                if self._clock() + candidate < deadline:
                    self.metrics.retries += 1
                    if candidate > 0:
                        await self._sleeper(candidate)
                    continue
                self.metrics.timeouts += 1
                raise ProviderTimeoutError(
                    "HenrikDev total operation timeout exceeded before retry"
                )

            self._handle_error_response(response)

        raise ProviderTimeoutError("HenrikDev operation budget exhausted")
