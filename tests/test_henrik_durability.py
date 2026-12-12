"""No external calls. Test the durable state machine and HTTP boundaries."""

import asyncio
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from backend.providers.base.exceptions import RateLimitError
from backend.providers.base.exceptions import TimeoutError as ProviderTimeoutError
from backend.providers.henrik.client import HenrikHTTPClient
from backend.providers.henrik.config import HenrikConfig
from backend.providers.henrik.durability import (
    SECOND,
    WINDOW,
    DurableQuota,
    QuotaState,
    QuotaUnavailable,
    retry_delay,
)
from backend.providers.henrik.rate_limit import LocalRateLimitExceeded
from sqlalchemy import create_engine


def initial(rpm=24):
    return QuotaState(
        generation="a" * 32,
        rpm=rpm,
        observed=0,
        credits=min(6, rpm) * WINDOW,
        attempts=[],
        pending=None,
        blocked_until=0,
    )


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({}, 15 * SECOND),
        ({"Retry-After": "3721"}, 3721 * SECOND),
        ({"retry-after": "Thu, 01 Jan 1970 01:00:00 GMT"}, 3600 * SECOND),
        ({"Retry-After": "9" * 100}, None),
        ({"Retry-After": "invalid"}, None),
        (httpx.Headers([("retry-after", "5"), ("retry-after", "3600")]), None),
        ({"Retry-After": "0"}, SECOND),
        ({"Retry-After": "9007199254740993"}, 9007199254740993 * SECOND),
        ({"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1"}, WINDOW),
    ],
)
def test_absolute_cooldown(headers, expected):
    assert retry_delay(429, headers, 0) == expected
    state = initial()
    ticket = state.reserve(0)
    state.finish(SECOND, ticket, expected)
    restored = QuotaState.model_validate_json(state.model_dump_json())
    if expected is None:
        with pytest.raises(QuotaUnavailable):
            restored.check(10**30, 24)
    else:
        assert restored.blocked_until == SECOND + expected
        with pytest.raises(LocalRateLimitExceeded):
            restored.reserve(SECOND + expected - 1)


def test_persistent_window_and_burst():
    state = initial(2)
    for _ in range(2):
        state.finish(0, state.reserve(0), 0)
    with pytest.raises(LocalRateLimitExceeded):
        state.reserve(WINDOW - 1)
    assert state.reserve(WINDOW)
    state = initial()
    for _ in range(6):
        state.finish(0, state.reserve(0), 0)
    with pytest.raises(LocalRateLimitExceeded):
        state.reserve(SECOND)
    assert state.reserve(2500000)


def test_unresolved_ticket_never_expires_or_accepts_another_response():
    state = initial()
    ticket = state.reserve(100)
    with pytest.raises(QuotaUnavailable):
        state.finish(101, "b" * 32, 0)
    with pytest.raises(QuotaUnavailable):
        state.reserve(10**30)
    assert state.pending == ticket
    assert state.attempts == [100]
    with pytest.raises(QuotaUnavailable):
        state.check(99, 24)
    with pytest.raises(QuotaUnavailable):
        state.check(101, 25)


def test_sqlite_cannot_be_a_production_fallback(tmp_path):
    with pytest.raises(QuotaUnavailable):
        DurableQuota(create_engine("sqlite://"), tmp_path / "proof", 24)


@pytest.mark.asyncio
async def test_missing_ledger_cannot_reach_network(monkeypatch):
    async def forbidden(*args, **kwargs):
        pytest.fail("unexpected network")

    monkeypatch.setattr(httpx.AsyncClient, "send", forbidden)
    client = HenrikHTTPClient(HenrikConfig(_env_file=None))
    with pytest.raises(QuotaUnavailable):
        await client.get("/status/eu")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "stage", ["reserve", "timeout", "cancel", "finish", "429", "retry"]
)
async def test_each_http_attempt_is_fenced(stage):
    events = []
    quota = AsyncMock(spec=DurableQuota)

    async def reserve():
        events.append("reserve")
        if stage == "reserve":
            raise QuotaUnavailable()
        return "ticket"

    async def finish(ticket, status, headers):
        events.append(("finish", ticket, status))
        if stage == "finish":
            raise QuotaUnavailable()

    async def send(request):
        events.append("send")
        if stage == "timeout":
            raise httpx.ReadTimeout("synthetic")
        if stage == "cancel":
            raise asyncio.CancelledError()
        if stage == "retry":
            return httpx.Response(503 if events.count("send") == 1 else 200)
        return httpx.Response(429, headers={"Retry-After": "1234"})

    quota.reserve.side_effect = reserve
    quota.finish.side_effect = finish
    client = HenrikHTTPClient(
        HenrikConfig(retries=2, backoff_factor=0.001, _env_file=None),
        quota=quota,
        transport=httpx.MockTransport(send),
    )
    try:
        if stage == "retry":
            assert (await client.get("/status/eu")).status_code == 200
            assert events == [
                "reserve",
                "send",
                ("finish", "ticket", 503),
                "reserve",
                "send",
                ("finish", "ticket", 200),
            ]
        else:
            error = {
                "cancel": asyncio.CancelledError,
                "timeout": ProviderTimeoutError,
                "429": RateLimitError,
            }.get(stage, QuotaUnavailable)
            with pytest.raises(error):
                await client.get("/status/eu")
            expected = ["reserve"]
            if stage != "reserve":
                expected.append("send")
            if stage in ("finish", "429"):
                expected.append(("finish", "ticket", 429))
            assert events == expected
            assert client.metrics.quota_unavailable == int(
                stage in {"reserve", "finish"}
            )
    finally:
        await client.close()


def test_expired_http_date_uses_minimum_instead_of_permanent_block():
    headers = {"Retry-After": "Thu, 01 Jan 1970 01:00:00 GMT"}
    assert retry_delay(429, headers, 3601 * SECOND) == SECOND
    assert retry_delay(429, {"Retry-After": "-1"}, 0) is None


@pytest.mark.asyncio
async def test_custom_retry_transport_cannot_share_one_reservation():
    class InternalRetry(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            pytest.fail("custom transport must be rejected before use")

    client = HenrikHTTPClient(
        HenrikConfig(_env_file=None),
        quota=AsyncMock(spec=DurableQuota),
        transport=InternalRetry(),
    )
    try:
        with pytest.raises(QuotaUnavailable):
            await client.get_client()
    finally:
        await client.close()


def simulated_ledger(tmp_path):
    engine = MagicMock()
    engine.dialect.name = "postgresql"
    return DurableQuota(engine, tmp_path / "witness", 24)


@pytest.mark.asyncio
async def test_forward_jump_cannot_refill_or_expire(tmp_path, caplog):
    ledger = simulated_ledger(tmp_path)
    conn = ledger.engine.begin.return_value.__enter__.return_value
    state = initial()
    now = time.time_ns() // 1000
    state.finish(now, state.reserve(now), 3600 * SECOND)
    ledger.witness.write_bytes(state.digest())
    row = conn.execute.return_value.one.return_value
    row.id, row.state = 1, state.model_dump()
    conn.scalar.return_value = now + 7200 * SECOND
    conn.execute.return_value.rowcount = 1
    with pytest.raises(QuotaUnavailable):
        await ledger.reserve()
    assert ledger.witness.read_bytes() == state.digest()
    assert "clock" in caplog.text


@pytest.mark.asyncio
async def test_cancel_while_confirming_spends_credit_without_sending(tmp_path):
    ledger = simulated_ledger(tmp_path)
    state = initial()
    entered = threading.Event()
    release = threading.Event()
    retired = threading.Event()

    def change(apply):
        if state.pending is None:
            entered.set()
            assert release.wait(5)
            return apply(state, 1)
        apply(state, 2)
        retired.set()

    ledger._change = change

    def forbidden(request):
        pytest.fail("cancelled attempt reached transport")

    client = HenrikHTTPClient(
        HenrikConfig(_env_file=None),
        quota=ledger,
        transport=httpx.MockTransport(forbidden),
    )
    try:
        task = asyncio.create_task(client.get("/status/eu"))
        assert await asyncio.to_thread(entered.wait, 3)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 1)
        release.set()
        assert await asyncio.to_thread(retired.wait, 2)
        assert state.pending is None and len(state.attempts) == 1
        assert state.credits == state.capacity - WINDOW
    finally:
        release.set()
        await client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["short_write", "fsync"])
async def test_interrupted_witness_never_sends_or_reopens(
    tmp_path, monkeypatch, caplog, stage
):
    ledger = simulated_ledger(tmp_path)
    conn = ledger.engine.begin.return_value.__enter__.return_value
    state = initial()
    ledger.witness.write_bytes(state.digest())
    row = conn.execute.return_value.one.return_value
    row.id, row.state = 1, state.model_dump()
    conn.scalar.return_value = time.time_ns() // 1000
    conn.execute.return_value.rowcount = 1
    original = Path.open

    @contextmanager
    def partial(path, *args, **kwargs):
        with original(path, *args, **kwargs) as file:
            wrapped = MagicMock(wraps=file)
            wrapped.write.side_effect = lambda data: file.write(data[:17])
            yield wrapped

    def fail_sync(fd):
        raise OSError("private-synthetic-detail")

    def forbidden(request):
        pytest.fail("unconfirmed reservation reached transport")

    client = HenrikHTTPClient(
        HenrikConfig(_env_file=None),
        quota=ledger,
        transport=httpx.MockTransport(forbidden),
    )
    try:
        with monkeypatch.context() as patch:
            if stage == "fsync":
                patch.setattr(os, "fsync", fail_sync)
            else:
                patch.setattr(Path, "open", partial)
            with pytest.raises(QuotaUnavailable):
                await client.get("/status/eu")
        assert ledger.witness.read_bytes() != state.digest()
        with pytest.raises(QuotaUnavailable):
            await ledger.reserve()
        assert "phase=witness" in caplog.text
        assert "private-synthetic-detail" not in caplog.text
        assert client.metrics.quota_unavailable == 1
    finally:
        await client.close()
