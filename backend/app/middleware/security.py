from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Request, Response, status
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Enforce defense-in-depth HTTP security headers on all responses."""

    def __init__(
        self,
        app: Callable[..., Awaitable[Response]],
        *,
        enable_hsts: bool = True,
        content_security_policy: str = "default-src 'self'; frame-ancestors 'none';",
    ) -> None:
        super().__init__(app)
        self.enable_hsts = enable_hsts
        self.content_security_policy = content_security_policy

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)

        # Baseline security headers
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("X-XSS-Protection", "1; mode=block")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), camera=(), microphone=()"
        )

        if (
            request.headers.get("authorization")
            or request.url.path.startswith("/auth/")
            or request.url.path == "/auth"
        ):
            response.headers.setdefault("Cache-Control", "no-store")

        if self.content_security_policy:
            response.headers.setdefault(
                "Content-Security-Policy", self.content_security_policy
            )

        if self.enable_hsts:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )

        return response


class _PayloadTooLargeError(Exception):
    """Internal signal raised when streaming request body exceeds limit."""


class ContentLengthLimitMiddleware:
    """Guard against oversized HTTP request bodies (Content-Length and chunked)."""

    def __init__(
        self,
        app: Callable[..., Awaitable[None]],
        max_content_length: int = 25 * 1024 * 1024,  # 25 MB default
    ) -> None:
        self.app = app
        self.max_content_length = max_content_length

    @staticmethod
    async def _send_json_error(
        send: Callable[[dict[str, Any]], Awaitable[None]],
        status_code: int,
        detail: str,
    ) -> None:
        body = f'{{"detail":"{detail}"}}'.encode()
        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        content_length_raw: bytes | None = None
        for key, value in scope.get("headers") or ():
            if key.lower() == b"content-length":
                content_length_raw = value
                break

        if content_length_raw is not None:
            try:
                length = int(content_length_raw.decode("ascii"))
            except (UnicodeDecodeError, ValueError):
                await self._send_json_error(
                    send,
                    status.HTTP_400_BAD_REQUEST,
                    "Invalid Content-Length header",
                )
                return
            if length < 0:
                await self._send_json_error(
                    send,
                    status.HTTP_400_BAD_REQUEST,
                    "Invalid Content-Length header",
                )
                return
            if length > self.max_content_length:
                logger.warning(
                    "Rejected request with payload size %d bytes (limit: %d)",
                    length,
                    self.max_content_length,
                )
                await self._send_json_error(
                    send,
                    status.HTTP_413_CONTENT_TOO_LARGE,
                    "Payload Too Large",
                )
                return

        total_bytes = 0
        response_started = False

        async def bounded_receive() -> dict[str, Any]:
            nonlocal total_bytes
            message = await receive()
            if message.get("type") == "http.request":
                chunk = message.get("body", b"")
                total_bytes += len(chunk)
                if total_bytes > self.max_content_length:
                    raise _PayloadTooLargeError()
            return message

        async def tracked_send(message: dict[str, Any]) -> None:
            nonlocal response_started
            if message.get("type") == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, bounded_receive, tracked_send)
        except _PayloadTooLargeError:
            logger.warning(
                "Rejected streamed request exceeding limit %d bytes",
                self.max_content_length,
            )
            if not response_started:
                await self._send_json_error(
                    send,
                    status.HTTP_413_CONTENT_TOO_LARGE,
                    "Payload Too Large",
                )
