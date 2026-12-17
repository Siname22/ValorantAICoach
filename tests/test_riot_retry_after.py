import os
from unittest.mock import AsyncMock

import httpx
import pytest
import pytest_asyncio
import respx
from backend.providers.riot.client import RiotHTTPClient
from backend.providers.riot.config import RiotConfig
from backend.providers.riot.exceptions import RiotRateLimitError

STATUS_URL = "https://eu.api.riotgames.com/val/status/v1/platform-data"
STATUS_ENDPOINT = "/val/status/v1/platform-data"


@pytest.mark.parametrize("first", ["7200", "invalid"])
def test_late_short_429_cannot_reduce_existing_cooldown(first):
    client = RiotHTTPClient(RiotConfig(api_key="synthetic", _env_file=None), "riot")
    with pytest.raises(RiotRateLimitError):
        client._handle_error_response(
            httpx.Response(429, headers={"Retry-After": first})
        )
    blocked = client._blocked_until
    with pytest.raises(RiotRateLimitError):
        client._handle_error_response(httpx.Response(429, headers={"Retry-After": "2"}))
    assert client._blocked_until >= blocked


@pytest.fixture(autouse=True)
def isolate_riot_environment(monkeypatch, riot_mock_transport):
    for name in os.environ:
        if name.startswith("RIOT_"):
            monkeypatch.delenv(name)


@pytest_asyncio.fixture
async def riot_client():
    config = RiotConfig(
        api_key="test-riot-key",
        base_url="https://eu.api.riotgames.com",
        timeout=0.01,
        retries=1,
        backoff_factor=0.5,
        default_headers={},
        _env_file=None,
    )
    client = RiotHTTPClient(config, provider_name="riot")
    try:
        yield client
    finally:
        await client.close()


@pytest.fixture
def sleep(monkeypatch):
    intercepted_sleep = AsyncMock()
    monkeypatch.setattr(
        "backend.providers.base.client.asyncio.sleep", intercepted_sleep
    )
    return intercepted_sleep


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize(
    ("retry_after", "expected_delay"),
    [
        pytest.param("1e9", 1e9, id="billion-seconds"),
        pytest.param("1e308", 1e308, id="huge-finite"),
        pytest.param("30.001", 30.001, id="above-former-cap"),
        pytest.param("30", 30.0, id="at-former-cap"),
        pytest.param("29.999", 29.999, id="below-former-cap"),
        pytest.param("2", 2.0, id="short-delay"),
        pytest.param("0", 1.0, id="zero-conservative-floor"),
        pytest.param(None, None, id="absent"),
        pytest.param("", None, id="empty"),
        pytest.param("invalid", None, id="malformed"),
        pytest.param("-1", None, id="negative"),
        pytest.param("inf", None, id="infinity"),
        pytest.param("-inf", None, id="negative-infinity"),
        pytest.param("nan", None, id="nan"),
        pytest.param("1e309", None, id="overflow-to-infinity"),
    ],
)
async def test_riot_retry_after_is_not_truncated_or_retried(
    riot_client, sleep, retry_after, expected_delay
):
    headers = {} if retry_after is None else {"Retry-After": retry_after}
    route = respx.get(STATUS_URL).mock(
        side_effect=[
            httpx.Response(429, headers=headers),
            httpx.Response(200, json={"status": "ok"}),
        ]
    )

    with pytest.raises(RiotRateLimitError) as error:
        await riot_client.get(STATUS_ENDPOINT)
    assert error.value.retry_after == expected_delay
    # Even a new call cannot reach the queued 200 while cooldown is active.
    with pytest.raises(RiotRateLimitError):
        await riot_client.get(STATUS_ENDPOINT)
    assert route.call_count == 1
    sleep.assert_not_awaited()


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("retries", [0, 1, 2])
async def test_riot_429_ignores_transient_error_retry_budget(
    riot_client, sleep, retries
):
    riot_client.config.retries = retries
    route = respx.get(STATUS_URL).respond(
        429, headers={"Retry-After": "1e9"}, text="rate limited"
    )

    with pytest.raises(RiotRateLimitError) as error:
        await riot_client.get(STATUS_ENDPOINT)

    assert error.value.status_code == 429
    assert error.value.response_body is None
    assert "rate limited" not in str(error.value)
    assert error.value.retry_after == 1e9
    assert route.call_count == 1
    sleep.assert_not_awaited()


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("retry_after", [None, "invalid", "-1", "inf", "nan"])
async def test_riot_ambiguous_retry_after_keeps_client_closed(
    riot_client, sleep, retry_after
):
    riot_client.config.retries = 2
    headers = {} if retry_after is None else {"Retry-After": retry_after}
    route = respx.get(STATUS_URL).mock(
        side_effect=[
            httpx.Response(429, headers=headers),
            httpx.Response(429, headers=headers),
            httpx.Response(200, json={"status": "ok"}),
        ]
    )

    for _ in range(3):
        with pytest.raises(RiotRateLimitError):
            await riot_client.get(STATUS_ENDPOINT)
    assert route.call_count == 1
    sleep.assert_not_awaited()


@pytest.mark.asyncio
@respx.mock
async def test_riot_cooldown_expires_only_after_full_delay(riot_client, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr("backend.providers.riot.client.time.monotonic", lambda: now[0])
    route = respx.get(STATUS_URL).mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "120"}),
            httpx.Response(200, json={"status": "ok"}),
        ]
    )
    with pytest.raises(RiotRateLimitError):
        await riot_client.get(STATUS_ENDPOINT)
    now[0] += 119
    with pytest.raises(RiotRateLimitError):
        await riot_client.get(STATUS_ENDPOINT)
    assert route.call_count == 1
    now[0] += 1
    assert (await riot_client.get(STATUS_ENDPOINT)).status_code == 200
    assert route.call_count == 2


@pytest.mark.asyncio
@respx.mock
async def test_concurrent_429_stops_retry_after_backoff(riot_client, monkeypatch):
    async def backoff(delay):
        with pytest.raises(RiotRateLimitError):
            riot_client._handle_error_response(
                httpx.Response(429, headers={"Retry-After": "60"})
            )

    monkeypatch.setattr("backend.providers.base.client.asyncio.sleep", backoff)
    route = respx.get(STATUS_URL).respond(502)
    with pytest.raises(RiotRateLimitError):
        await riot_client.get(STATUS_ENDPOINT)
    assert route.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_503_retry_after_defers_future_attempts(riot_client):
    from backend.providers.riot.exceptions import RiotError

    route = respx.get(STATUS_URL).respond(503, headers={"Retry-After": "120"})
    with pytest.raises(RiotError) as exc:
        await riot_client.get(STATUS_ENDPOINT)
    assert exc.value.status_code == 503
    with pytest.raises(RiotRateLimitError):
        await riot_client.get(STATUS_ENDPOINT)
    assert route.call_count == 1
