"""No external calls. Test the durable state machine and HTTP boundaries."""

import asyncio
from unittest.mock import AsyncMock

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
    finally:
        await client.close()
