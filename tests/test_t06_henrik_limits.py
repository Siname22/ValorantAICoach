"""Focused offline tests for T06-B HenrikDev quota protection and optimization.

All tests use httpx.MockTransport (or local SQLite/MockTransport) with injectable
clocks/sleepers; zero real external API calls are executed.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
import respx
from alembic import command
from alembic.config import Config
from backend.app.core.config import get_settings
from backend.app.dependencies import provider_deps
from backend.app.dependencies.auth_deps import get_current_user
from backend.app.domain.models import PlayerServiceRateLimitError
from backend.app.services.player_service import PlayerService
from backend.app.storage.models import PlayerSnapshot
from backend.app.storage.player_service import PersistentPlayerService
from backend.app.storage.repository import SQLPlayerStore
from backend.main import app
from backend.providers.base.exceptions import TimeoutError as ProviderTimeoutError
from backend.providers.base.models import ProviderStatus
from backend.providers.henrik.client import HenrikHTTPClient
from backend.providers.henrik.config import HenrikConfig
from backend.providers.henrik.exceptions import (
    HenrikError,
    HenrikNotFoundError,
    HenrikRateLimitError,
)
from backend.providers.henrik.provider import HenrikProvider
from backend.providers.henrik.rate_limit import (
    InMemoryHenrikRateLimiter,
    LocalRateLimitExceeded,
    parse_retry_after,
    reset_shared_henrik_state,
)
from backend.providers.riot.config import RiotConfig
from backend.providers.riot.provider import RiotProvider
from backend.providers.tracker.config import TrackerConfig
from backend.providers.tracker.provider import TrackerProvider
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session


class FakeClock:
    """Deterministic injectable monotonic + UTC clock and async sleeper."""

    def __init__(
        self,
        start_mono: float = 1000.0,
        start_utc: datetime | None = None,
    ) -> None:
        self.mono = start_mono
        self.utc = start_utc or datetime(2026, 12, 10, 12, 0, 0, tzinfo=UTC)
        self.sleeps: list[float] = []

    def now(self) -> float:
        return self.mono

    def now_utc(self) -> datetime:
        return self.utc

    def advance(self, seconds: float) -> None:
        self.mono += seconds
        self.utc = self.utc + timedelta(seconds=seconds)

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.advance(seconds)
        await asyncio.sleep(0)


def _henrik_config(**overrides) -> HenrikConfig:
    defaults = {
        "api_key": "synthetic-secret-henrik-key",
        "base_url": "https://api.henrikdev.xyz/valorant/v1",
        "retries": 1,
        "rate_limit_per_minute": 24,
        "max_concurrency": 4,
        "total_timeout_seconds": 12.0,
        "_env_file": None,
    }
    defaults.update(overrides)
    return HenrikConfig(**defaults)


def _account_payload(
    name: str = "Alpha",
    tag: str = "EU1",
    region: str = "eu",
    puuid: str = "synthetic-puuid-1",
) -> dict:
    return {
        "status": 200,
        "data": {
            "puuid": puuid,
            "name": name,
            "tag": tag,
            "region": region,
            "account_level": 42,
        },
    }


def _match_payload(match_id: str = "m-1") -> dict:
    return {
        "metadata": {
            "id": match_id,
            "map": {"id": "map-1", "name": "Ascent"},
            "mode": "Competitive",
            "time": "2026-12-09T18:00:00Z",
        },
        "stats": {
            "puuid": "synthetic-puuid-1",
            "name": "Alpha",
            "tag": "EU1",
            "team": "Blue",
            "character": {"id": "agent-1", "name": "Jett"},
            "score": 4800,
            "kills": 18,
            "deaths": 12,
            "assists": 5,
        },
        "teams": {"red": 8, "blue": 13},
    }


def _route_transport(
    handler: Callable[[httpx.Request], httpx.Response],
) -> httpx.MockTransport:
    async def _async_handler(request: httpx.Request) -> httpx.Response:
        return handler(request)

    return httpx.MockTransport(_async_handler)


# ---------------------------------------------------------------------------
# Configuration validation
# ---------------------------------------------------------------------------


def test_henrik_config_validates_positive_reasonable_bounds():
    cfg = _henrik_config()
    assert cfg.rate_limit_per_minute == 24
    assert cfg.max_concurrency == 4
    assert cfg.total_timeout_seconds == 12.0
    assert cfg.retries == 1

    cfg_enhanced = _henrik_config(rate_limit_per_minute=72)
    assert cfg_enhanced.rate_limit_per_minute == 72

    for bad_kwargs in (
        {"rate_limit_per_minute": 0},
        {"rate_limit_per_minute": -5},
        {"rate_limit_per_minute": 500},
        {"max_concurrency": 0},
        {"max_concurrency": 100},
        {"total_timeout_seconds": 0},
        {"total_timeout_seconds": -1.0},
        {"total_timeout_seconds": 300.0},
        {"retries": -1},
    ):
        with pytest.raises(ValidationError):
            _henrik_config(**bad_kwargs)


# ---------------------------------------------------------------------------
# 1. Normal request + 9b. X-RateLimit-* headers never inflate local quota
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_01_normal_request_and_ratelimit_headers_do_not_inflate_quota():
    clock = FakeClock()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json=_account_payload(),
            headers={
                "X-RateLimit-Limit": "900",
                "X-RateLimit-Remaining": "899",
                "X-RateLimit-Reset": "45",
            },
        )

    limiter = InMemoryHenrikRateLimiter(
        rate_per_minute=3,
        burst=3,
        max_wait_seconds=0.0,
        clock=clock.now,
        sleeper=clock.sleep,
    )
    provider = HenrikProvider(
        _henrik_config(rate_limit_per_minute=3),
        limiter=limiter,
        metrics=limiter.metrics,
        transport=_route_transport(handler),
        clock=clock.now,
        sleeper=clock.sleep,
    )
    try:
        player = await provider.get_account("Alpha", "EU1")
        assert player.region == "eu"
        assert calls == 1
        snap = provider.metrics.snapshot()
        assert snap["requests_sent"] == {"account": 1}
        assert snap["last_ratelimit_limit"] == 900
        assert snap["last_ratelimit_remaining"] == 899
        assert snap["last_ratelimit_reset_raw"] == 45
        # Local quota remains capped at 3 despite X-RateLimit-Remaining: 899
        await provider.get_account("Beta", "EU1")
        await provider.get_account("Gamma", "EU1")
        with pytest.raises(HenrikRateLimitError):
            await provider.get_account("Delta", "EU1")
        assert calls == 3
    finally:
        await provider.close()


# ---------------------------------------------------------------------------
# 2. Concurrent requests + 5. Max concurrency respected
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_02_05_concurrent_requests_respect_max_concurrency_and_shared_limiter():
    clock = FakeClock()
    in_flight = 0
    max_seen = 0
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, max_seen, calls
        in_flight += 1
        max_seen = max(max_seen, in_flight)
        calls += 1
        await asyncio.sleep(0.01)
        in_flight -= 1
        name = request.url.path.split("/")[-2]
        return httpx.Response(200, json=_account_payload(name=name))

    limiter = InMemoryHenrikRateLimiter(
        rate_per_minute=24,
        burst=10,
        max_wait_seconds=3.0,
        clock=clock.now,
        sleeper=clock.sleep,
    )
    semaphore = asyncio.Semaphore(3)
    p1 = HenrikProvider(
        _henrik_config(max_concurrency=3),
        limiter=limiter,
        semaphore=semaphore,
        metrics=limiter.metrics,
        transport=httpx.MockTransport(handler),
        clock=clock.now,
        sleeper=clock.sleep,
    )
    p2 = HenrikProvider(
        _henrik_config(max_concurrency=3),
        limiter=limiter,
        semaphore=semaphore,
        metrics=limiter.metrics,
        transport=httpx.MockTransport(handler),
        clock=clock.now,
        sleeper=clock.sleep,
    )
    try:
        results = await asyncio.gather(
            *(
                (p1 if i % 2 == 0 else p2).get_account(f"User{i}", "EU1")
                for i in range(9)
            )
        )
        assert len(results) == 9
        assert calls == 9
        assert max_seen <= 3
        assert limiter.metrics.max_observed_concurrency <= 3
        assert limiter.metrics.active_concurrency == 0
    finally:
        await p1.close()
        await p2.close()


# ---------------------------------------------------------------------------
# 3. Quota exhausted + 4. Temporal window enforced via injectable clock
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_03_04_quota_exhausted_and_temporal_window_respected():
    clock = FakeClock()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json=_account_payload())

    limiter = InMemoryHenrikRateLimiter(
        rate_per_minute=4,
        burst=4,
        max_wait_seconds=1.0,
        clock=clock.now,
        sleeper=clock.sleep,
    )
    provider = HenrikProvider(
        _henrik_config(rate_limit_per_minute=4),
        limiter=limiter,
        metrics=limiter.metrics,
        transport=_route_transport(handler),
        clock=clock.now,
        sleeper=clock.sleep,
    )
    try:
        for i in range(4):
            await provider.get_account(f"P{i}", "EU1")
        assert calls == 4

        # 5th request within same window needs 15s (> max_wait=1s) -> local 429
        with pytest.raises(HenrikRateLimitError) as exc:
            await provider.get_account("P4", "EU1")
        assert exc.value.status_code == 429
        assert exc.value.retry_after is not None and exc.value.retry_after > 1.0
        assert calls == 4
        assert limiter.metrics.rejected_by_quota == 1

        # Advance 30s -> tokens refill to 2, BUT sliding window still has 4 calls!
        clock.advance(30.0)
        with pytest.raises(HenrikRateLimitError):
            await provider.get_account("P4", "EU1")
        assert calls == 4

        # Advance another 30.1s (total > 60s) -> window clears and request succeeds
        clock.advance(30.1)
        await provider.get_account("P4", "EU1")
        assert calls == 5
    finally:
        await provider.close()


# ---------------------------------------------------------------------------
# 6. HTTP 429 (0 retries, FastAPI propagation, never empty report/progression)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_06_http_429_zero_retries_and_propagates_to_fastapi():
    clock = FakeClock()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            429,
            json={"status": 429, "errors": [{"message": "Rate Limited"}]},
            headers={"Retry-After": "12"},
        )

    limiter = InMemoryHenrikRateLimiter(
        rate_per_minute=24,
        clock=clock.now,
        sleeper=clock.sleep,
    )
    provider = HenrikProvider(
        _henrik_config(retries=3),
        limiter=limiter,
        metrics=limiter.metrics,
        transport=_route_transport(handler),
        clock=clock.now,
        sleeper=clock.sleep,
    )
    try:
        with pytest.raises(HenrikRateLimitError) as exc:
            await provider.get_account("Alpha", "EU1")
        assert calls == 1  # Never retried even with retries=3
        assert exc.value.status_code == 429
        assert exc.value.retry_after == 12.0
        assert limiter.metrics.retries == 0
        assert limiter.metrics.responses_429 == 1

        service = PlayerService(henrik_provider=provider)
        with pytest.raises(PlayerServiceRateLimitError) as svc_exc:
            await service.get_player_progression("Alpha", "EU1", region=None)
        assert svc_exc.value.retry_after == 12
        with pytest.raises(PlayerServiceRateLimitError):
            await service.generate_coaching_report("Alpha", "EU1", region="eu")
        assert calls == 1  # Subsequent calls blocked by shared cooldown
    finally:
        await provider.close()


@respx.mock
def test_06b_fastapi_returns_429_with_retry_after_header(monkeypatch):
    monkeypatch.setattr(provider_deps, "_HENRIK_ACTIVATION_ALLOWED", True)
    monkeypatch.setattr(
        provider_deps,
        "_henrik_options",
        lambda store, config: {
            "transport": httpx.MockTransport(respx.mock.async_handler)
        },
    )
    monkeypatch.setenv("DATABASE_ENABLED", "false")
    monkeypatch.setenv("RIOT_API_KEY", "")
    monkeypatch.setenv("TRACKER_API_KEY", "")
    monkeypatch.setenv("HENRIK_ENABLED", "true")
    monkeypatch.setenv("HENRIK_API_KEY", "synthetic-secret-key")
    monkeypatch.setenv("HENRIK_RETRIES", "2")
    get_settings.cache_clear()
    app.dependency_overrides[get_current_user] = lambda: {"id": "t06b-user"}
    monkeypatch.setattr(PlayerService, "has_active_link", AsyncMock(return_value=True))
    route = respx.get("https://api.henrikdev.xyz/valorant/v1/account/Alpha/EU1").mock(
        return_value=httpx.Response(429, headers={"Retry-After": "120"})
    )
    try:
        with TestClient(app) as client:
            resp = client.get("/players/Alpha/EU1/matches?region=eu")
        assert resp.status_code == 429
        assert resp.headers.get("Retry-After") == "120"
        assert resp.json()["retry_after"] == 120
        assert route.call_count == 1
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 7, 8, 9. Retry-After valid (seconds/HTTP-date/extreme), invalid, missing
# ---------------------------------------------------------------------------


def test_07_08_09_parse_retry_after_variants():
    now_utc = datetime(2026, 12, 10, 12, 0, 0, tzinfo=UTC)
    assert parse_retry_after("9", now_utc=lambda: now_utc) == 9.0
    assert parse_retry_after("4.5", now_utc=lambda: now_utc) == 4.5
    assert parse_retry_after("1e9", now_utc=lambda: now_utc) == 1e9
    future_http = "Thu, 10 Dec 2026 12:00:25 GMT"
    assert parse_retry_after(future_http, now_utc=lambda: now_utc) == 25.0
    naive_past = "Thu, 10 Dec 2026 11:59:50 GMT"
    assert parse_retry_after(naive_past, now_utc=lambda: now_utc) is None

    assert (
        parse_retry_after("Thu, 10 Dec 2026 12:02:00 GMT", now_utc=lambda: now_utc)
        == 120
    )
    assert parse_retry_after("9" * 5000) == float("inf")

    for invalid in (None, "", "   ", "abc", "-3", "nan", "inf", "-inf"):
        assert parse_retry_after(invalid, now_utc=lambda: now_utc) is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("headers", "expected_cooldown"),
    [
        ({"Retry-After": "11"}, 11.0),
        ({"Retry-After": "1e9"}, 1e9),
        ({"Retry-After": "invalid-value"}, 15.0),
        ({}, 15.0),
    ],
)
async def test_07_08_09_limiter_cooldown_for_valid_invalid_and_missing_headers(
    headers, expected_cooldown
):
    clock = FakeClock()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, headers=headers)

    limiter = InMemoryHenrikRateLimiter(
        rate_per_minute=24,
        default_retry_after=15.0,
        clock=clock.now,
        sleeper=clock.sleep,
    )
    provider = HenrikProvider(
        _henrik_config(),
        limiter=limiter,
        metrics=limiter.metrics,
        transport=_route_transport(handler),
        clock=clock.now,
        sleeper=clock.sleep,
    )
    try:
        with pytest.raises(HenrikRateLimitError) as exc:
            await provider.get_account("Alpha", "EU1")
        assert exc.value.retry_after == pytest.approx(expected_cooldown, abs=0.01)
        assert limiter.current_cooldown_remaining() == pytest.approx(
            expected_cooldown, abs=0.01
        )
        assert calls == 1
    finally:
        await provider.close()


# ---------------------------------------------------------------------------
# 10. Shared cooldown across instances + process restart effect
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_10_shared_cooldown_across_instances_and_restart_effect():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "20"})
        return httpx.Response(200, json=_account_payload())

    transport = _route_transport(handler)
    p1 = HenrikProvider(_henrik_config(), transport=transport)
    p2 = HenrikProvider(_henrik_config(), transport=transport)
    try:
        with pytest.raises(HenrikRateLimitError):
            await p1.get_account("Alpha", "EU1")
        assert calls == 1

        # Second distinct HenrikProvider in the same process is immediately blocked
        with pytest.raises(HenrikRateLimitError) as exc2:
            await p2.get_account("Beta", "EU1")
        assert exc2.value.retry_after is not None and exc2.value.retry_after > 15.0
        assert calls == 1

        # Process restart wipes in-memory cooldown state (documented limitation)
        reset_shared_henrik_state()
        p3 = HenrikProvider(_henrik_config(), transport=transport)
        try:
            player = await p3.get_account("Beta", "EU1")
            assert player.region == "eu"
            assert calls == 2
        finally:
            await p3.close()
    finally:
        await p1.close()
        await p2.close()


# ---------------------------------------------------------------------------
# 11. Total operation timeout budget (never reset per attempt)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_11_total_timeout_budget_not_reset_across_retries():
    clock = FakeClock()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        clock.advance(4.0)
        return httpx.Response(503, text="Upstream busy")

    limiter = InMemoryHenrikRateLimiter(
        rate_per_minute=24,
        clock=clock.now,
        sleeper=clock.sleep,
    )
    provider = HenrikProvider(
        _henrik_config(retries=3, backoff_factor=2.0, total_timeout_seconds=7.0),
        limiter=limiter,
        metrics=limiter.metrics,
        transport=_route_transport(handler),
        clock=clock.now,
        sleeper=clock.sleep,
    )
    try:
        # Attempt 1 takes 4.0s -> backoff 2.0s fits (4+2=6 < 7)
        # Attempt 2 takes 4.0s (total 10s > 7s) -> budget exhausted, no Attempt 3
        with pytest.raises(HenrikError) as exc:
            await provider.get_account("Alpha", "EU1")
        assert not isinstance(exc.value, HenrikRateLimitError)
        assert calls == 2
        assert limiter.metrics.retries == 1
        assert limiter.metrics.timeouts >= 1
    finally:
        await provider.close()


# ---------------------------------------------------------------------------
# 12 & 13. Cancellation and semaphore/resource release after exceptions
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_12_cancellation_during_wait_and_single_flight_leaves_no_orphans():
    clock = FakeClock()
    started = asyncio.Event()
    release = asyncio.Event()

    async def slow_handler(request: httpx.Request) -> httpx.Response:
        started.set()
        await release.wait()
        return httpx.Response(200, json=_account_payload())

    limiter = InMemoryHenrikRateLimiter(
        rate_per_minute=24,
        clock=clock.now,
        sleeper=clock.sleep,
    )
    semaphore = asyncio.Semaphore(2)
    provider = HenrikProvider(
        _henrik_config(max_concurrency=2),
        limiter=limiter,
        semaphore=semaphore,
        metrics=limiter.metrics,
        transport=httpx.MockTransport(slow_handler),
        clock=clock.now,
        sleeper=clock.sleep,
    )
    try:
        t1 = asyncio.create_task(provider.get_account("Alpha", "EU1"))
        t2 = asyncio.create_task(provider.get_account("Alpha", "EU1"))
        await started.wait()

        # Cancel first caller; second caller must still complete cleanly
        t1.cancel()
        with pytest.raises(asyncio.CancelledError):
            await t1

        release.set()
        player = await t2
        assert player.region == "eu"
        assert semaphore._value == 2
        assert provider._inflight_accounts == {}
        assert limiter.metrics.active_concurrency == 0
    finally:
        await provider.close()


@pytest.mark.asyncio
async def test_13_resources_released_after_exceptions():
    clock = FakeClock()
    mode = "connect_error"

    def handler(request: httpx.Request) -> httpx.Response:
        if mode == "connect_error":
            raise httpx.ConnectError("connection refused", request=request)
        if mode == "500":
            return httpx.Response(500, text="server error")
        return httpx.Response(200, json=_account_payload())

    limiter = InMemoryHenrikRateLimiter(
        rate_per_minute=24,
        clock=clock.now,
        sleeper=clock.sleep,
    )
    semaphore = asyncio.Semaphore(1)
    provider = HenrikProvider(
        _henrik_config(retries=0, max_concurrency=1),
        limiter=limiter,
        semaphore=semaphore,
        metrics=limiter.metrics,
        transport=_route_transport(handler),
        clock=clock.now,
        sleeper=clock.sleep,
    )
    try:
        with pytest.raises(HenrikError):
            await provider.get_account("Alpha", "EU1")
        assert semaphore._value == 1
        assert limiter.metrics.active_concurrency == 0

        mode = "500"
        with pytest.raises(HenrikError):
            await provider.get_account("Alpha", "EU1")
        assert semaphore._value == 1
        assert limiter.metrics.active_concurrency == 0

        mode = "ok"
        player = await provider.get_account("Alpha", "EU1")
        assert player.region == "eu"
        assert semaphore._value == 1
    finally:
        await provider.close()


# ---------------------------------------------------------------------------
# 14 & 15. Authorized transient retry + accounting of all HTTP attempts
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_14_15_transient_503_retried_and_all_attempts_accounted():
    clock = FakeClock()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503, text="temporary outage")
        return httpx.Response(200, json=_account_payload())

    limiter = InMemoryHenrikRateLimiter(
        rate_per_minute=2,
        burst=2,
        max_wait_seconds=0.0,
        clock=clock.now,
        sleeper=clock.sleep,
    )
    provider = HenrikProvider(
        _henrik_config(retries=1, rate_limit_per_minute=2, backoff_factor=0.5),
        limiter=limiter,
        metrics=limiter.metrics,
        transport=_route_transport(handler),
        clock=clock.now,
        sleeper=clock.sleep,
    )
    try:
        player = await provider.get_account("Alpha", "EU1")
        assert player.region == "eu"
        # 1 initial + 1 retry = 2 real HTTP attempts, both counted in window & metrics
        assert calls == 2
        assert limiter.metrics.retries == 1
        assert limiter.metrics.requests_sent == {"account": 2}
        assert limiter.current_cooldown_remaining() == 0.0

        # Window of 2 is now completely consumed by those 2 attempts
        with pytest.raises(HenrikRateLimitError):
            await provider.get_account("Beta", "EU1")
        assert calls == 2
    finally:
        await provider.close()


# ---------------------------------------------------------------------------
# 16, 17, 18, 19, 20. Cache valid/expired, wrong region, unlinked, duplicate get_account
# ---------------------------------------------------------------------------


def _setup_sqlite_store(tmp_path: Path, monkeypatch) -> tuple[Config, SQLPlayerStore]:
    root = Path(__file__).resolve().parents[1]
    url = f"sqlite+pysqlite:///{(tmp_path / 't06b.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("DATABASE_ENABLED", "true")
    monkeypatch.setenv("APP_ENV", "test")
    get_settings.cache_clear()
    alembic_cfg = Config(str(root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(root / "database/migrations"))
    command.upgrade(alembic_cfg, "head")
    store = SQLPlayerStore(url, ttl_seconds=300, test_mode=True)
    return alembic_cfg, store


@pytest.mark.asyncio
async def test_16_17_18_20_cache_expiry_region_and_duplicate_get_account_measured(
    tmp_path, monkeypatch
):
    _, store = _setup_sqlite_store(tmp_path, monkeypatch)
    clock = FakeClock()
    account_calls = 0
    match_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal account_calls, match_calls
        path = request.url.path
        if "/account/" in path:
            account_calls += 1
            return httpx.Response(200, json=_account_payload())
        if "/stored-matches/" in path:
            match_calls += 1
            return httpx.Response(
                200, json={"status": 200, "data": [_match_payload("m-1")]}
            )
        return httpx.Response(404, json={"status": 404})

    limiter = InMemoryHenrikRateLimiter(
        rate_per_minute=24,
        clock=clock.now,
        sleeper=clock.sleep,
    )
    provider = HenrikProvider(
        _henrik_config(),
        limiter=limiter,
        metrics=limiter.metrics,
        transport=_route_transport(handler),
        clock=clock.now,
        sleeper=clock.sleep,
    )
    service = PersistentPlayerService(store=store, henrik_provider=provider)
    try:
        # Cold match history with region="eu":
        # Before T06-B: 2 get_account + 1 get_matches = 3 HTTP requests.
        # After T06-B: 1 get_account + 1 get_matches = 2 HTTP requests.
        matches = await service.get_recent_matches("Alpha", "EU1", region="eu", limit=5)
        assert len(matches) == 1
        assert account_calls == 1
        assert match_calls == 1

        # Cold-profile / warm-matches coaching report v2 (limit=5):
        # Hits matches cache -> 0 extra HTTP requests, v2 schema preserved.
        report = await service.generate_coaching_report(
            "Alpha", "EU1", region="eu", limit=5, user_id="u-1"
        )
        assert report["schema_version"] == 2
        assert (account_calls, match_calls) == (1, 1)

        # 16. Valid cache: 0 additional HTTP calls
        cached_matches = await service.get_recent_matches(
            "Alpha", "EU1", region="eu", limit=5
        )
        assert len(cached_matches) == 1
        assert (account_calls, match_calls) == (1, 1)

        # 20b. Concurrent single-flight on get_account (uncached direct calls)
        p_res = await asyncio.gather(
            provider.get_account("Alpha", "EU1"),
            provider.get_account("Alpha", "EU1"),
            provider.get_account("alpha", "eu1"),
        )
        assert len(p_res) == 3
        assert account_calls == 2  # Coalesced 3 concurrent calls into 1 HTTP call

        # 18. Wrong region fails closed with 404 and 0 get_matches calls
        with pytest.raises(Exception) as wrong_exc:
            await service.get_recent_matches("Alpha", "EU1", region="na", limit=5)
        assert "not found" in str(wrong_exc.value).lower()
        assert match_calls == 1

        # 17. Expired cache refreshes from MockTransport
        with Session(store.engine) as session, session.begin():
            for snap in session.scalars(select(PlayerSnapshot)).all():
                snap.expires_at = datetime.now(UTC) - timedelta(seconds=5)
        refreshed = await service.get_recent_matches(
            "Alpha", "EU1", region="eu", limit=5
        )
        assert len(refreshed) == 1
        assert match_calls == 2
        assert account_calls == 4  # +1 for wrong_region check +1 for refreshed matches
    finally:
        await service.close()
        get_settings.cache_clear()


@respx.mock
def test_19_unlinked_access_returns_404_with_zero_henrik_calls(monkeypatch):
    monkeypatch.setenv("DATABASE_ENABLED", "false")
    monkeypatch.setenv("HENRIK_API_KEY", "synthetic-secret-key")
    get_settings.cache_clear()
    app.dependency_overrides[get_current_user] = lambda: {"id": "unlinked-user"}
    monkeypatch.setattr(PlayerService, "has_active_link", AsyncMock(return_value=False))
    route = respx.get(
        "https://api.henrikdev.xyz/valorant/v1/account/Alpha/EU1"
    ).respond(200, json=_account_payload())
    try:
        with TestClient(app) as client:
            for path in (
                "/players/Alpha/EU1?region=eu",
                "/players/Alpha/EU1/rank?region=eu",
                "/players/Alpha/EU1/matches?region=eu",
            ):
                resp = client.get(path)
                assert resp.status_code == 404
        assert route.call_count == 0
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 21. Health checks bounded and passive during 429 cooldown
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_21_health_checks_cached_and_passive_under_cooldown(monkeypatch):
    clock = FakeClock()
    status_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal status_calls
        if "/status/" in request.url.path:
            status_calls += 1
            return httpx.Response(200)
        return httpx.Response(429, headers={"Retry-After": "20"})

    limiter = InMemoryHenrikRateLimiter(
        rate_per_minute=24,
        clock=clock.now,
        sleeper=clock.sleep,
    )
    provider = HenrikProvider(
        _henrik_config(),
        limiter=limiter,
        metrics=limiter.metrics,
        transport=_route_transport(handler),
        clock=clock.now,
        sleeper=clock.sleep,
        health_cache_ttl_seconds=60.0,
    )
    try:
        h1 = await provider.health_check()
        h2 = await provider.health_check()
        assert h1.status == ProviderStatus.HEALTHY
        assert h2.status == ProviderStatus.HEALTHY
        assert status_calls == 1  # Second call served from 60s cache

        # Trigger 429 cooldown
        with pytest.raises(HenrikRateLimitError):
            await provider.get_account("Alpha", "EU1")

        # During cooldown, health_check returns DEGRADED with 0 upstream calls
        h3 = await provider.health_check()
        assert h3.status == ProviderStatus.DEGRADED
        assert status_calls == 1
    finally:
        await provider.close()


@respx.mock
def test_21b_live_and_ready_endpoints_make_zero_henrik_calls(monkeypatch):
    monkeypatch.setenv("DATABASE_ENABLED", "false")
    monkeypatch.setenv("HENRIK_API_KEY", "synthetic-secret-key")
    get_settings.cache_clear()
    route = respx.get(url__regex=r"https://api\.henrikdev\.xyz/.*").respond(200)
    try:
        with TestClient(app) as client:
            assert client.get("/health/live").status_code == 200
            assert client.get("/health/ready").status_code == 200
        assert route.call_count == 0
    finally:
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 22. Isolation between providers
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@respx.mock
async def test_22_henrik_cooldown_does_not_affect_riot_or_tracker(riot_mock_transport):
    henrik_calls = 0

    def henrik_handler(request: httpx.Request) -> httpx.Response:
        nonlocal henrik_calls
        henrik_calls += 1
        return httpx.Response(429, headers={"Retry-After": "30"})

    henrik = HenrikProvider(
        _henrik_config(),
        transport=_route_transport(henrik_handler),
    )
    riot = RiotProvider(
        RiotConfig(
            api_key="synthetic-riot-key",
            base_url="https://eu.api.riotgames.com",
            account_base_url="https://europe.api.riotgames.com",
            retries=0,
            _env_file=None,
        )
    )
    tracker = TrackerProvider(
        TrackerConfig(
            api_key="synthetic-tracker-key",
            base_url="https://tracker.test",
            retries=0,
            _env_file=None,
        )
    )
    respx.get(
        "https://europe.api.riotgames.com/riot/account/v1/accounts/by-riot-id/Alpha/EU1"
    ).respond(
        200,
        json={"puuid": "riot-p1", "gameName": "Alpha", "tagLine": "EU1"},
    )
    respx.get("https://tracker.test/profile/riot/Alpha%23EU1").respond(
        200,
        json={
            "data": {
                "platformInfo": {
                    "platformId": "riot",
                    "platformUserHandle": "Alpha#EU1",
                    "platformUserIdentifier": "trk-1",
                    "avatarUrl": None,
                },
                "userInfo": {},
                "segments": [],
            }
        },
    )
    service = PlayerService(
        riot_provider=riot,
        henrik_provider=henrik,
        tracker_provider=tracker,
    )
    try:
        with pytest.raises(HenrikRateLimitError):
            await henrik.get_account("Alpha", "EU1")
        assert henrik_calls == 1

        # Henrik cooldown active, yet Tracker and Riot continue functioning normally
        profile = await service.get_player("Alpha", "EU1", region=None)
        assert profile.source == "tracker"
        riot_player = await riot.get_player_by_riot_id("Alpha", "EU1")
        assert riot_player.puuid == "riot-p1"
    finally:
        await service.close()


# ---------------------------------------------------------------------------
# 23. No PII, API keys, JWTs, or report bodies in logs or metrics
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_23_no_pii_or_secrets_in_logs_or_metrics(caplog):
    secret_key = "henrik-super-secret-api-key-12345"
    secret_name = "PrivatePlayerName"
    secret_tag = "9999"

    def handler(request: httpx.Request) -> httpx.Response:
        if "404" in request.url.path:
            return httpx.Response(
                404, text=f"upstream body {secret_name}#{secret_tag} {secret_key}"
            )
        return httpx.Response(
            200, json=_account_payload(name=secret_name, tag=secret_tag)
        )

    provider = HenrikProvider(
        _henrik_config(api_key=secret_key),
        transport=_route_transport(handler),
    )
    caplog.set_level(logging.INFO)
    try:
        await provider.get_account(secret_name, secret_tag)
        with pytest.raises(HenrikNotFoundError):
            await provider.get_account("Missing404", secret_tag)

        combined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
        metrics_str = str(provider.metrics.snapshot())
        for sensitive in (secret_key, secret_name, secret_tag, "Missing404"):
            assert sensitive not in combined_logs
            assert sensitive not in metrics_str
        assert "Operation: account" in combined_logs
    finally:
        await provider.close()


@pytest.mark.asyncio
async def test_candidate_shared_retry_after_allows_next_attempt_only_at_expiry():
    clock = FakeClock()
    calls = []

    def handler(request):
        calls.append(clock.now())
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "120"})
        return httpx.Response(200, json=_account_payload())

    limiter = InMemoryHenrikRateLimiter(clock=clock.now, sleeper=clock.sleep)
    provider = HenrikProvider(
        _henrik_config(),
        limiter=limiter,
        metrics=limiter.metrics,
        clock=clock.now,
        sleeper=clock.sleep,
        transport=httpx.MockTransport(handler),
    )
    try:
        with pytest.raises(HenrikRateLimitError) as first:
            await provider.get_account("Alpha", "EU1")
        clock.advance(61)
        with pytest.raises(HenrikRateLimitError) as second:
            await provider.get_account("Alpha", "EU1")
        assert first.value.retry_after == 120
        assert second.value.retry_after == 59
        assert len(calls) == 1 and not clock.sleeps
        clock.advance(59)
        await provider.get_account("Alpha", "EU1")
        assert len(calls) == 2
    finally:
        await provider.close()


@pytest.mark.asyncio
async def test_candidate_zero_remaining_observes_quota_window():
    clock = FakeClock()
    limiter = InMemoryHenrikRateLimiter(clock=clock.now, sleeper=clock.sleep)
    await limiter.acquire()
    limiter.on_response(200, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "3"})
    clock.advance(3)
    with pytest.raises(LocalRateLimitExceeded) as error:
        await limiter.acquire()
    assert error.value.retry_after == 57
    clock.advance(57)
    assert await limiter.acquire() == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["quota", "backoff", "response_body"])
async def test_candidate_total_deadline_cancels_stalled_stage(stage):
    entered = asyncio.Event()
    cancelled = asyncio.Event()

    async def stall(*args, **kwargs):
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    class SlowBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"first"
            await stall()
            yield b"last"

    async def respond(request):
        if stage == "backoff":
            return httpx.Response(503)
        return httpx.Response(200, stream=SlowBody())

    limiter = InMemoryHenrikRateLimiter()
    if stage == "quota":
        limiter.acquire = stall
    client = HenrikHTTPClient(
        _henrik_config(total_timeout_seconds=0.1, backoff_factor=0.001),
        limiter=limiter,
        metrics=limiter.metrics,
        transport=httpx.MockTransport(respond),
        sleeper=stall,
    )
    try:
        async with asyncio.timeout(1):
            with pytest.raises(ProviderTimeoutError):
                await client.get("/status/eu")
        assert entered.is_set() and cancelled.is_set()
        assert client.metrics.active_concurrency == 0
    finally:
        await client.close()


def test_candidate_conflicting_settings_preserve_shared_quota():
    first = HenrikProvider(_henrik_config()).client
    with pytest.raises(ValueError, match="process"):
        _ = HenrikProvider(_henrik_config(max_concurrency=2)).client
    assert HenrikProvider(_henrik_config()).client.limiter is first.limiter


@pytest.mark.asyncio
async def test_candidate_all_account_subscribers_cancel_underlying_request():
    started = asyncio.Event()
    finished = asyncio.Event()

    async def handler(request):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            finished.set()

    provider = HenrikProvider(_henrik_config(), transport=httpx.MockTransport(handler))
    try:
        callers = [
            asyncio.create_task(provider.get_account("Alpha", "EU1")) for _ in range(2)
        ]
        await started.wait()
        for caller in callers:
            caller.cancel()
        outcomes = await asyncio.gather(*callers, return_exceptions=True)
        assert all(isinstance(outcome, asyncio.CancelledError) for outcome in outcomes)
        assert finished.is_set()
        assert provider._inflight_accounts == {}
        assert provider.metrics.requests_sent == {"account": 1}
        assert provider.metrics.active_concurrency == 0
    finally:
        await provider.close()
