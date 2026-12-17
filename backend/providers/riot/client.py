import asyncio
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from math import isfinite
from typing import Any

import httpx

from backend.providers.base.client import BaseHTTPClient

from .exceptions import (
    RiotAuthenticationError,
    RiotError,
    RiotNotFoundError,
    RiotRateLimitError,
)
from .quota import Closed, RiotQuota, classify


class ReservedTransport(httpx.AsyncBaseTransport):
    """The base retry loop and raw AsyncClient share this one dispatch boundary."""

    def __init__(self, quota, inner, config):
        self.quota = quota
        self.inner = inner
        self.hosts = {
            httpx.URL(config.base_url).host,
            httpx.URL(config.account_base_url).host,
        }
        self._active = set()

    async def handle_async_request(self, request):
        route = classify(request)
        host = request.url.host
        if host not in self.hosts or request.headers.get_list("host") != [host]:
            raise Closed("host")
        cancelled = asyncio.Event()
        task = asyncio.create_task(self._attempt(request, route, cancelled))
        self._active.add(task)
        task.add_done_callback(self._active.discard)
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            cancelled.set()

            def drain(done):
                if (
                    not done.cancelled()
                    and done.exception() is None
                    and done.result() is not None
                ):
                    cleanup = asyncio.create_task(done.result().aclose())
                    self._active.add(cleanup)
                    cleanup.add_done_callback(self._active.discard)

            task.add_done_callback(drain)
            raise

    async def _attempt(self, request, route, cancelled):
        q = self.quota
        start = time.monotonic()
        async with asyncio.timeout(30), q.queue:
            q.metrics["queue_ns"] += int((time.monotonic() - start) * 1e9)
            while not cancelled.is_set():
                started = time.monotonic()
                try:
                    ticket = await q.reserve(route)
                    break
                except Closed as exc:
                    if exc.reason != "pending":
                        raise
                    if time.monotonic() - start >= 8:
                        raise Closed("busy") from None
                    await asyncio.sleep(0.075)
            else:
                return None
            if (
                cancelled.is_set()
                or time.monotonic() - started > 2
                or time.time_ns() // 1000 >= q.policy.valid_until
            ):
                await q.retire_unsent(ticket)
                if cancelled.is_set():
                    return None
                raise Closed()
            try:
                async with asyncio.timeout(12):
                    response = await self.inner.handle_async_request(request)
            except BaseException:
                q.metrics["uncertain"] += 1
                raise
            try:
                await q.finish(ticket, response.status_code, response.headers)
            except BaseException:
                await response.aclose()
                raise
            return response

    async def aclose(self):
        await self.inner.aclose()


class RiotHTTPClient(BaseHTTPClient):
    """
    HTTP client for the Riot API.
    Overrides _handle_error_response to map generic provider exceptions to
    Riot-specific ones.
    """

    def __init__(
        self, config, provider_name, *, quota: RiotQuota | None = None, transport=None
    ):
        super().__init__(config, provider_name)
        self._blocked_until = 0.0
        self.quota = quota
        self._inner = transport

    @staticmethod
    def _sanitize_endpoint_for_log(endpoint):
        return "riot"

    def _transport(self):
        # No production transport until Riot authorization, RSO and policy binding.
        if (
            not isinstance(self.quota, RiotQuota)
            or type(self._inner) is not httpx.MockTransport
        ):
            raise Closed()
        return ReservedTransport(self.quota, self._inner, self.config)

    async def get_client(self):
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.config.base_url,
                timeout=self.config.timeout,
                headers=self.config.default_headers,
                trust_env=False,
                transport=self._transport(),
            )
        return self._client

    def _should_retry(self, error) -> bool:
        return (
            not isinstance(error, Closed)
            and error.status_code in (502, 503, 504)
            and self._blocked_until <= time.monotonic()
        )

    def _before_attempt(self) -> None:
        remaining = self._blocked_until - time.monotonic()
        if remaining > 0:
            error = RiotRateLimitError("Riot cooldown is active", 429)
            error.retry_after = remaining if isfinite(remaining) else None
            raise error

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
        if (
            params
            or any(ord(c) < 32 or c in "?#\\" for c in endpoint)
            or any(x in (".", "..") for x in endpoint.split("/"))
        ):
            raise Closed()
        if not endpoint.startswith("/") and not endpoint.startswith(
            self.config.account_base_url + "/"
        ):
            raise Closed()
        if endpoint.startswith("//"):
            raise Closed()
        request_headers = dict(headers or {})
        if auth_type == "api_key":
            if self.config.api_key:
                request_headers["X-Riot-Token"] = self.config.api_key
            auth_type = None
        async with asyncio.timeout(self.config.total_timeout_seconds):
            return await super().request(
                method,
                endpoint,
                params=params,
                json=json,
                headers=request_headers,
                auth_type=auth_type,
                **kwargs,
            )

    def _handle_error_response(self, response: httpx.Response) -> None:
        """
        Maps HTTP status codes to Riot-specific exceptions.
        """
        status_code = response.status_code
        message = f"HTTP Error {status_code}"

        if status_code == 401 or status_code == 403:
            raise RiotAuthenticationError(message, status_code)
        elif status_code == 404:
            raise RiotNotFoundError(message, status_code)
        elif status_code == 429 or (
            status_code == 503 and "Retry-After" in response.headers
        ):
            error_type = RiotRateLimitError if status_code == 429 else RiotError
            error = error_type(message, status_code)
            try:
                retry_after = float(response.headers["Retry-After"])
            except (KeyError, ValueError):
                try:
                    date = parsedate_to_datetime(response.headers["Retry-After"])
                    retry_after = (date - datetime.now(UTC)).total_seconds()
                except (KeyError, TypeError, ValueError, OverflowError):
                    retry_after = float("inf")
            if isfinite(retry_after) and retry_after >= 0:
                error.retry_after = max(1.0, retry_after)
                self._blocked_until = max(
                    self._blocked_until, time.monotonic() + error.retry_after
                )
            else:
                # Ambiguous quota cannot be treated as permission to send again.
                self._blocked_until = float("inf")
            raise error
        elif status_code >= 500:
            raise RiotError(
                f"Riot Server Error {status_code}",
                status_code,
            )
        else:
            raise RiotError(message, status_code)
