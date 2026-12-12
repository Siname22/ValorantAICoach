"""One exclusive key. PostgreSQL owns quota, an independent witness detects rollback."""

import asyncio
import hashlib
import json
import logging
import math
import os
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from uuid import uuid4

import httpx
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, select, text, update

from backend.app.storage.models import HenrikQuotaRecord
from backend.providers.base.exceptions import HTTPProviderError

from .rate_limit import (
    DEFAULT_RETRY_AFTER_SECONDS,
    LocalRateLimitExceeded,
    parse_non_negative_int,
    parse_retry_after,
)

logger = logging.getLogger(__name__)
SECOND = 1_000_000
# Compare PostgreSQL with the host and a UTC baseline advanced monotonically.
_BOOT_UTC_US = time.time_ns() // 1000
_BOOT_MONO_NS = time.monotonic_ns()
_MAX_SKEW_US = SECOND
WINDOW = 60 * SECOND
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class QuotaUnavailable(HTTPProviderError):
    def __init__(self) -> None:
        super().__init__("Henrik quota cannot be confirmed", status_code=503)


class QuotaState(BaseModel):
    """Integer UTC microseconds. One credit costs WINDOW units."""

    model_config = ConfigDict(strict=True, extra="forbid")
    generation: str = Field(pattern=r"^[0-9a-f]{32}$")
    rpm: int = Field(ge=1, le=150)
    observed: int = Field(ge=0)
    credits: int = Field(ge=0)
    attempts: list[int] = Field(max_length=150)
    pending: str | None = Field(pattern=r"^[0-9a-f]{32}$")
    blocked_until: int | None = Field(ge=0)  # None means indefinite.

    @property
    def capacity(self) -> int:
        return min(6, self.rpm) * WINDOW

    def digest(self) -> bytes:
        payload = json.dumps(self.model_dump(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode()).hexdigest().encode("ascii")

    def check(self, now: int, rpm: int) -> None:
        if (
            rpm != self.rpm
            or now < self.observed
            or self.credits > self.capacity
            or len(self.attempts) > rpm
            or self.attempts != sorted(self.attempts)
            or any(t < 0 or t > self.observed for t in self.attempts)
            or self.blocked_until is None
        ):
            raise QuotaUnavailable()

    def reserve(self, now: int) -> str:
        if self.pending is not None or self.blocked_until is None:
            raise QuotaUnavailable()
        attempts = [t for t in self.attempts if t > now - WINDOW]
        credits = min(self.capacity, self.credits + (now - self.observed) * self.rpm)
        wait = max(
            self.blocked_until - now,
            attempts[0] + WINDOW - now if len(attempts) >= self.rpm else 0,
            (WINDOW - credits + self.rpm - 1) // self.rpm,
        )
        if wait > 0:
            raise LocalRateLimitExceeded(retry_after=wait / SECOND)
        self.attempts = [*attempts, now]
        self.credits = credits - WINDOW
        self.observed = now
        self.pending = uuid4().hex
        return self.pending

    def finish(self, now: int, ticket: str, delay: int | None) -> None:
        if not ticket or self.pending != ticket or not self.attempts:
            raise QuotaUnavailable()
        # Count from completion so a delayed send cannot expire prematurely.
        self.attempts[-1] = now
        self.pending = None
        self.observed = now
        if delay is None or delay > 0:
            self.credits = 0
            self.blocked_until = None if delay is None else now + delay


def retry_delay(status: int, headers: Mapping[str, str], now: int) -> int | None:
    if isinstance(headers, httpx.Headers) and any(
        len(headers.get_list(key)) > 1
        for key in ("retry-after", "x-ratelimit-remaining")
    ):
        return None
    values = {k.lower(): v for k, v in headers.items()}
    zero = parse_non_negative_int(values.get("x-ratelimit-remaining")) == 0
    raw = values.get("retry-after")
    if raw is None:
        if zero:
            return WINDOW
        return int(DEFAULT_RETRY_AFTER_SECONDS * SECOND) if status == 429 else 0
    # Preserve a valid integer exactly. Ambiguous or unbounded values fail closed.
    if raw.strip().isascii() and raw.strip().isdecimal():
        seconds = parse_non_negative_int(raw)
        return None if seconds is None else max(1, seconds) * SECOND
    current = EPOCH + timedelta(microseconds=now)
    delay = parse_retry_after(raw, now_utc=lambda: current)
    if delay is None:
        try:
            target = parsedate_to_datetime(raw)
            if target.tzinfo is None:
                target = target.replace(tzinfo=UTC)
            if target <= current:
                return SECOND
        except (ValueError, OverflowError, TypeError):
            pass
        return None
    if not math.isfinite(delay * SECOND):
        return None
    return max(SECOND, math.ceil(delay * SECOND))


class DurableQuota:
    """Never create or repair either side while serving requests."""

    def __init__(self, engine: Engine, witness: Path, rpm: int):
        if engine.dialect.name != "postgresql" or not witness.is_absolute():
            raise QuotaUnavailable()
        self.engine = engine
        self.witness = witness
        self.rpm = rpm
        self._retirements: set[asyncio.Task[None]] = set()

    def _change(self, apply: Callable[[QuotaState, int], str | None]) -> str | None:
        table = HenrikQuotaRecord.__table__
        phase = "postgres"
        try:
            with self.engine.begin() as conn:
                conn.execute(text("SET LOCAL synchronous_commit = on"))
                conn.execute(text("SET LOCAL statement_timeout = '2s'"))
                row = conn.execute(select(table).with_for_update()).one()
                phase = "state"
                if row.id != 1:
                    raise QuotaUnavailable()
                state = QuotaState.model_validate(row.state)
                phase = "postgres"
                now = conn.scalar(
                    text("SELECT (EXTRACT(EPOCH FROM clock_timestamp())*1e6)::bigint")
                )
                phase = "clock"
                reference = _BOOT_UTC_US + (time.monotonic_ns() - _BOOT_MONO_NS) // 1000
                if (
                    abs(now - reference) > _MAX_SKEW_US
                    or abs(now - time.time_ns() // 1000) > _MAX_SKEW_US
                    or now < state.observed
                ):
                    raise QuotaUnavailable()
                phase = "state"
                state.check(now, self.rpm)
                phase = "witness"
                with self.witness.open("r+b", buffering=0) as file:
                    if file.read(65) != state.digest():
                        raise QuotaUnavailable()
                    phase = "state"
                    result = apply(state, now)
                    state.generation = uuid4().hex
                    phase = "postgres"
                    changed = conn.execute(
                        update(table)
                        .where(table.c.id == 1)
                        .values(state=state.model_dump())
                    )
                    if changed.rowcount != 1:
                        raise QuotaUnavailable()
                    # Write ahead of COMMIT. A torn write or rollback causes mismatch,
                    # never a valid old backup after an acknowledged reservation.
                    phase = "witness"
                    file.seek(0)
                    if file.write(state.digest()) != 64:
                        raise QuotaUnavailable()
                    os.fsync(file.fileno())
                phase = "commit"
            return result
        except LocalRateLimitExceeded:
            raise
        except Exception:
            logger.warning("Henrik quota unavailable phase=%s", phase)
            raise QuotaUnavailable() from None

    async def _retire_unsent(self, worker: asyncio.Task[str | None]) -> None:
        try:
            ticket = await worker
            if ticket:

                def retire(state: QuotaState, now: int) -> None:
                    # No dispatch took place. Keep the attempt and its spent credit.
                    state.finish(now, ticket, 0)

                await asyncio.to_thread(self._change, retire)
        except (QuotaUnavailable, LocalRateLimitExceeded):
            # A failed reconciliation never clears the reservation by force.
            return

    async def reserve(self) -> str:
        worker = asyncio.create_task(
            asyncio.to_thread(self._change, QuotaState.reserve)
        )
        try:
            ticket = await asyncio.shield(worker)
        except asyncio.CancelledError:
            # Only the pre-dispatch await can prove that no send took place.
            cleanup = asyncio.create_task(self._retire_unsent(worker))
            self._retirements.add(cleanup)
            cleanup.add_done_callback(self._retirements.discard)
            raise
        if not ticket:
            raise QuotaUnavailable()
        return ticket

    async def finish(
        self, ticket: str, status: int, headers: Mapping[str, str]
    ) -> None:
        def resolve(state: QuotaState, now: int) -> None:
            state.finish(now, ticket, retry_delay(status, headers, now))

        await asyncio.to_thread(self._change, resolve)
