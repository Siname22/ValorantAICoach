"""Global in-process outbound rate limiter, cooldown gate, and PII-free metrics."""

from __future__ import annotations

import asyncio
import math
import threading
import time
from collections import deque
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from .config import HenrikConfig

WINDOW_SECONDS = 60.0
DEFAULT_MAX_WAIT_SECONDS = 3.0
DEFAULT_RETRY_AFTER_SECONDS = 15.0
MIN_COOLDOWN_SECONDS = 1.0
DEFAULT_HEALTH_CACHE_TTL_SECONDS = 60.0


class LocalRateLimitExceeded(Exception):
    """Raised when the outbound limiter rejects a call before hitting upstream."""

    def __init__(self, *, retry_after: float) -> None:
        super().__init__("Outbound HenrikDev rate limit exceeded")
        self.retry_after = retry_after


class OperationBudgetExceeded(Exception):
    """Raised when waiting for quota would exceed the operation's deadline."""


class OutboundRateLimiter(Protocol):
    """Swappable outbound rate limiter contract for HenrikDev HTTP calls."""

    async def acquire(self, *, deadline: float | None = None) -> float: ...

    def on_response(
        self, status_code: int, headers: Mapping[str, str]
    ) -> float | None: ...

    def current_cooldown_remaining(self) -> float: ...

    def snapshot_metrics(self) -> dict[str, Any]: ...


@dataclass
class HenrikMetrics:
    """PII-free aggregated counters for HenrikDev outbound traffic."""

    requests_sent: dict[str, int] = field(default_factory=dict)
    cache_hits: dict[str, int] = field(default_factory=dict)
    rejected_by_quota: int = 0
    quota_unavailable: int = 0
    responses_429: int = 0
    timeouts: int = 0
    retries: int = 0
    active_concurrency: int = 0
    max_observed_concurrency: int = 0
    cooldown_activations: int = 0
    last_ratelimit_limit: int | None = None
    last_ratelimit_remaining: int | None = None
    last_ratelimit_reset_raw: int | None = None

    def inc_request(self, operation: str) -> None:
        self.requests_sent[operation] = self.requests_sent.get(operation, 0) + 1

    def inc_cache_hit(self, bucket: str) -> None:
        self.cache_hits[bucket] = self.cache_hits.get(bucket, 0) + 1

    def snapshot(self) -> dict[str, Any]:
        return {
            "requests_sent": dict(self.requests_sent),
            "cache_hits": dict(self.cache_hits),
            "rejected_by_quota": self.rejected_by_quota,
            "quota_unavailable": self.quota_unavailable,
            "responses_429": self.responses_429,
            "timeouts": self.timeouts,
            "retries": self.retries,
            "active_concurrency": self.active_concurrency,
            "max_observed_concurrency": self.max_observed_concurrency,
            "cooldown_activations": self.cooldown_activations,
            "last_ratelimit_limit": self.last_ratelimit_limit,
            "last_ratelimit_remaining": self.last_ratelimit_remaining,
            "last_ratelimit_reset_raw": self.last_ratelimit_reset_raw,
        }


def classify_operation(endpoint: str) -> str:
    """Map a HenrikDev endpoint path to a low-cardinality operation label."""
    clean = endpoint.lower()
    if "/account/" in clean:
        return "account"
    if "/stored-matches/" in clean:
        return "stored_matches"
    if "/mmr/" in clean:
        return "mmr"
    if "/status/" in clean:
        return "status"
    return "other"


def parse_retry_after(
    raw: str | None,
    *,
    now_utc: Callable[[], datetime] | None = None,
) -> float | None:
    """Parse HTTP Retry-After (delta-seconds or RFC 7231 HTTP-date) safely."""
    if raw is None:
        return None
    text = raw.strip()
    if not text:
        return None
    try:
        seconds = float(text)
    except ValueError:
        try:
            target = parsedate_to_datetime(text)
        except (TypeError, ValueError, OverflowError):
            return None
        if target.tzinfo is None:
            target = target.replace(tzinfo=UTC)
        current_utc = datetime.now(UTC) if now_utc is None else now_utc()
        if current_utc.tzinfo is None:
            current_utc = current_utc.replace(tzinfo=UTC)
        try:
            seconds = (target - current_utc).total_seconds()
        except (OverflowError, ValueError):
            return None
    # An unrepresentably long delta must not reopen the gate on the short fallback.
    if text.isascii() and text.isdecimal() and seconds >= 2**53:
        return math.inf
    if not math.isfinite(seconds) or seconds < 0:
        return None
    return seconds


def parse_non_negative_int(raw: str | None) -> int | None:
    """Parse a non-negative integer header value without guessing semantics."""
    if raw is None:
        return None
    text = raw.strip()
    if not text.isascii() or not text.isdecimal() or len(text) > 19:
        return None
    return int(text)


class InMemoryHenrikRateLimiter:
    """Process-local outbound rate limiter combining sliding window, token bucket,
    and a shared 429 cooldown gate.

    Note: In-memory enforcement applies only within a single backend process
    (1 instance, 1 worker) sharing one provider API key.
    """

    def __init__(
        self,
        *,
        rate_per_minute: int = 24,
        burst: int | None = None,
        max_wait_seconds: float = DEFAULT_MAX_WAIT_SECONDS,
        default_retry_after: float = DEFAULT_RETRY_AFTER_SECONDS,
        min_cooldown_seconds: float = MIN_COOLDOWN_SECONDS,
        metrics: HenrikMetrics | None = None,
        clock: Callable[[], float] | None = None,
        sleeper: Callable[[float], Awaitable[None]] | None = None,
        now_utc: Callable[[], datetime] | None = None,
    ) -> None:
        if rate_per_minute < 1:
            raise ValueError("rate_per_minute must be >= 1")
        self.rate_per_minute = rate_per_minute
        self.rate_per_second = rate_per_minute / WINDOW_SECONDS
        effective_burst = (
            min(6, rate_per_minute)
            if burst is None
            else min(max(1, burst), rate_per_minute)
        )
        self.capacity = float(effective_burst)
        self.max_wait_seconds = max(0.0, max_wait_seconds)
        self.default_retry_after = default_retry_after
        self.min_cooldown_seconds = min_cooldown_seconds
        self.metrics = metrics or HenrikMetrics()
        self._clock: Callable[[], float] = time.monotonic if clock is None else clock
        self._sleeper: Callable[[float], Awaitable[None]] = (
            asyncio.sleep if sleeper is None else sleeper
        )
        self._now_utc = now_utc

        self._tokens = self.capacity
        self._last_refill = self._clock()
        self._window: deque[float] = deque()
        self._cooldown_until = 0.0
        self._lock = asyncio.Lock()

    def current_cooldown_remaining(self) -> float:
        now = self._clock()
        return max(0.0, self._cooldown_until - now)

    def _prune_window(self, now: float) -> None:
        cutoff = now - WINDOW_SECONDS
        while self._window and self._window[0] <= cutoff:
            self._window.popleft()

    async def acquire(self, *, deadline: float | None = None) -> float:
        """Reserve 1 request slot in the temporal window or reject cleanly."""
        waited_total = 0.0
        while True:
            wait_for = 0.0
            async with self._lock:
                now = self._clock()
                if now < self._cooldown_until:
                    remaining_cd = self._cooldown_until - now
                    self.metrics.rejected_by_quota += 1
                    raise LocalRateLimitExceeded(retry_after=remaining_cd)

                elapsed = max(0.0, now - self._last_refill)
                self._tokens = min(
                    self.capacity, self._tokens + elapsed * self.rate_per_second
                )
                self._last_refill = now
                self._prune_window(now)

                token_wait = (
                    0.0
                    if self._tokens >= 1.0
                    else (1.0 - self._tokens) / self.rate_per_second
                )
                window_wait = (
                    0.0
                    if len(self._window) < self.rate_per_minute
                    else max(0.0, (self._window[0] + WINDOW_SECONDS) - now)
                )
                needed = max(token_wait, window_wait)

                if needed <= 0.0:
                    self._tokens -= 1.0
                    self._window.append(now)
                    return waited_total

                if needed > self.max_wait_seconds or waited_total + needed > (
                    self.max_wait_seconds + 1e-9
                ):
                    self.metrics.rejected_by_quota += 1
                    raise LocalRateLimitExceeded(retry_after=needed)

                if deadline is not None and now + needed >= deadline:
                    raise OperationBudgetExceeded()

                wait_for = max(needed, 1e-6)

            waited_total += wait_for
            # Never hold _lock while sleeping so cancellation proceeds cleanly.
            await self._sleeper(wait_for)

    def on_response(self, status_code: int, headers: Mapping[str, str]) -> float | None:
        """Update sanitized quota observations and activate shared cooldown on 429."""
        ci = {k.lower(): v for k, v in headers.items()}
        now = self._clock()

        limit_val = parse_non_negative_int(ci.get("x-ratelimit-limit"))
        remaining_val = parse_non_negative_int(ci.get("x-ratelimit-remaining"))
        reset_raw = parse_non_negative_int(ci.get("x-ratelimit-reset"))

        if limit_val is not None:
            self.metrics.last_ratelimit_limit = limit_val
        if remaining_val is not None:
            self.metrics.last_ratelimit_remaining = remaining_val
        if reset_raw is not None:
            self.metrics.last_ratelimit_reset_raw = reset_raw

        if status_code != 429 and remaining_val != 0:
            return None

        if status_code == 429:
            self.metrics.responses_429 += 1
        delay = parse_retry_after(ci.get("retry-after"), now_utc=self._now_utc)
        if delay is None:
            # Reset has no verified unit. With zero quota, hold a full local window.
            delay = WINDOW_SECONDS if remaining_val == 0 else self.default_retry_after
        cooldown = max(self.min_cooldown_seconds, delay)
        previous_remaining = self.current_cooldown_remaining()
        new_until = now + cooldown
        self._tokens = 0.0
        self._last_refill = now
        if new_until > self._cooldown_until:
            self._cooldown_until = new_until
            self.metrics.cooldown_activations += 1
        return max(previous_remaining, cooldown)

    def snapshot_metrics(self) -> dict[str, Any]:
        snap = self.metrics.snapshot()
        remaining = self.current_cooldown_remaining()
        snap["cooldown_remaining_seconds"] = (
            round(remaining, 3) if math.isfinite(remaining) else None
        )
        return snap


@dataclass
class HenrikSharedCoordinator:
    """Process-wide shared limiter, concurrency semaphore, and metrics."""

    rate_limit_per_minute: int
    max_concurrency: int
    metrics: HenrikMetrics
    limiter: InMemoryHenrikRateLimiter
    semaphore: asyncio.Semaphore


_coordinator_lock = threading.Lock()
_shared_coordinator: HenrikSharedCoordinator | None = None


def get_shared_henrik_coordinator(config: HenrikConfig) -> HenrikSharedCoordinator:
    """Return the process-shared HenrikDev limiter/semaphore for this configuration."""
    global _shared_coordinator
    with _coordinator_lock:
        if _shared_coordinator is not None and (
            _shared_coordinator.rate_limit_per_minute != config.rate_limit_per_minute
            or _shared_coordinator.max_concurrency != config.max_concurrency
        ):
            raise ValueError(
                "Henrik quota and concurrency must agree within one process"
            )
        if _shared_coordinator is None:
            metrics = HenrikMetrics()
            limiter = InMemoryHenrikRateLimiter(
                rate_per_minute=config.rate_limit_per_minute,
                burst=min(max(6, config.max_concurrency), config.rate_limit_per_minute),
                metrics=metrics,
            )
            semaphore = asyncio.Semaphore(config.max_concurrency)
            _shared_coordinator = HenrikSharedCoordinator(
                rate_limit_per_minute=config.rate_limit_per_minute,
                max_concurrency=config.max_concurrency,
                metrics=metrics,
                limiter=limiter,
                semaphore=semaphore,
            )
        return _shared_coordinator


def reset_shared_henrik_state() -> None:
    """Reset the process-shared HenrikDev coordinator (for test isolation/restarts)."""
    global _shared_coordinator
    with _coordinator_lock:
        _shared_coordinator = None
