import asyncio
import logging
import math
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from ipaddress import ip_address

from backend.app.core.security import decode_access_token
from fastapi import Request, Response, status
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)


class TokenBucketRateLimiter:
    """Thread-safe in-memory token bucket rate limiter per client key."""

    def __init__(
        self,
        rate_per_minute: int = 120,
        burst: int = 30,
        max_buckets: int = 10000,
    ) -> None:
        self.rate_per_second = rate_per_minute / 60.0
        self.capacity = float(burst or rate_per_minute)
        self.max_buckets = max_buckets
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()
        self._lock = asyncio.Lock()

    async def acquire(self, key: str) -> tuple[bool, int]:
        """Try to acquire 1 token. Returns (allowed, retry_after_seconds)."""
        now = time.monotonic()
        async with self._lock:
            if len(self._buckets) >= self.max_buckets and key not in self._buckets:
                oldest, (balance, last) = next(iter(self._buckets.items()))
                refill_in = (self.capacity - balance) / self.rate_per_second - (
                    now - last
                )
                if refill_in > 0:
                    return False, math.ceil(refill_in)
                del self._buckets[oldest]

            tokens, last_time = self._buckets.get(key, (self.capacity, now))
            if key in self._buckets:
                self._buckets.move_to_end(key)
            # Replenish tokens based on elapsed time
            elapsed = now - last_time
            tokens = min(self.capacity, tokens + (elapsed * self.rate_per_second))

            if tokens >= 1.0:
                self._buckets[key] = (tokens - 1.0, now)
                return True, 0

            # Calculate wait time needed for 1 full token
            needed = 1.0 - tokens
            retry_after = max(1, int(needed / self.rate_per_second))
            self._buckets[key] = (tokens, now)
            return False, retry_after


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Enforce request rate limiting per user/IP to protect backend resources."""

    EXEMPT_PATHS = frozenset(
        {
            "/",
            "/health",
            "/health/live",
            "/health/ready",
            "/ready",
            "/docs",
            "/redoc",
            "/openapi.json",
            "/favicon.ico",
        }
    )
    AUTH_PATHS = frozenset({"/auth/login", "/auth/register"})

    def __init__(
        self,
        app: Callable[..., Awaitable[Response]],
        *,
        enabled: bool = True,
        requests_per_minute: int = 120,
        burst: int = 30,
        auth_requests_per_minute: int = 20,
        auth_burst: int = 10,
        trusted_proxies: frozenset[str] | None = None,
    ) -> None:
        super().__init__(app)
        self.enabled = enabled
        self.limiter = TokenBucketRateLimiter(
            rate_per_minute=requests_per_minute, burst=burst
        )
        self.auth_limiter = TokenBucketRateLimiter(
            rate_per_minute=auth_requests_per_minute, burst=auth_burst
        )
        self.trusted_proxies = trusted_proxies

    def _get_client_key(self, request: Request, trusted_proxies: frozenset[str]) -> str:
        peer_ip = (
            request.client.host
            if request.client and request.client.host
            else "127.0.0.1"
        )
        # Only trust X-Forwarded-For if the direct peer is a configured
        # trusted reverse proxy
        if peer_ip.lower() in trusted_proxies:
            forwarded = request.headers.get("x-forwarded-for")
            if forwarded:
                trusted_addresses = set()
                for proxy in trusted_proxies:
                    try:
                        trusted_addresses.add(str(ip_address(proxy)))
                    except ValueError:
                        # Hostnames can identify peers, not forwarded IP hops.
                        continue
                # Walk towards the client only through trusted proxy hops.
                for hop in reversed(forwarded.split(",")):
                    try:
                        candidate = str(ip_address(hop.strip()))
                    except ValueError:
                        return peer_ip
                    if candidate not in trusted_addresses:
                        return candidate
                return candidate
        return peer_ip

    @staticmethod
    def _authenticated_user_id(request: Request) -> str | None:
        auth_header = request.headers.get("authorization") or ""
        if not auth_header.lower().startswith("bearer "):
            return None
        token = auth_header[7:].strip()
        if not token:
            return None
        claims = decode_access_token(token)
        if claims and isinstance(claims.get("sub"), str) and claims["sub"]:
            return claims["sub"]
        return None

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        path = request.url.path
        if not self.enabled or path in self.EXEMPT_PATHS or path.startswith("/health/"):
            return await call_next(request)

        trusted_proxies = self.trusted_proxies
        if trusted_proxies is None:
            from backend.app.core.config import get_settings

            trusted_proxies = get_settings().trusted_proxy_set

        ip_key = self._get_client_key(request, trusted_proxies)
        if path in self.AUTH_PATHS:
            limiter = self.auth_limiter
            bucket_key = f"auth:{ip_key}"
            scope_label = path
        else:
            limiter = self.limiter
            user_id = self._authenticated_user_id(request)
            bucket_key = f"user:{user_id}" if user_id else f"ip:{ip_key}"
            scope_label = f"/{path.strip('/').split('/', 1)[0]}" if path != "/" else "/"

        allowed, retry_after = await limiter.acquire(bucket_key)

        if not allowed:
            logger.warning(
                "Rate limit exceeded on %s (retry_after=%ds)",
                scope_label,
                retry_after,
            )
            return Response(
                content='{"detail":"Rate limit exceeded. Please try again later."}',
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                media_type="application/json",
                headers={"Retry-After": str(retry_after)},
            )

        return await call_next(request)
