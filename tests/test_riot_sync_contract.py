import pytest
import respx
from backend.providers.riot.config import RiotConfig
from backend.providers.riot.exceptions import RiotRateLimitError, RiotResponseError
from backend.providers.riot.provider import RiotProvider

pytestmark = pytest.mark.usefixtures("riot_mock_transport")


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("shard", [[], {}])
async def test_malformed_active_shard_is_a_provider_error(shard):
    provider = RiotProvider(RiotConfig(api_key="synthetic", retries=0))
    respx.get(
        "https://europe.api.riotgames.com/riot/account/v1/active-shards/by-game/val/by-puuid/test"
    ).respond(200, json={"puuid": "test", "game": "val", "activeShard": shard})
    try:
        with pytest.raises(RiotResponseError):
            await provider.get_active_shard("test")
    finally:
        await provider.close()


@pytest.mark.asyncio
@respx.mock
async def test_history_is_sorted_before_applying_local_limit():
    provider = RiotProvider(RiotConfig(api_key="synthetic", retries=0))
    respx.get(
        "https://eu.api.riotgames.com/val/match/v1/matchlists/by-puuid/test"
    ).respond(
        200,
        json={
            "puuid": "test",
            "history": [
                {"matchId": "old", "gameStartTimeMillis": 1, "queueId": "competitive"},
                {"matchId": "new", "gameStartTimeMillis": 3, "queueId": "competitive"},
                {
                    "matchId": "middle",
                    "gameStartTimeMillis": 2,
                    "queueId": "competitive",
                },
            ],
        },
    )
    try:
        assert await provider.get_match_ids("test", limit=2) == ["new", "middle"]
    finally:
        await provider.close()


@pytest.mark.asyncio
@respx.mock
async def test_mismatched_match_detail_is_rejected():
    provider = RiotProvider(RiotConfig(api_key="synthetic", retries=0))
    respx.get("https://eu.api.riotgames.com/val/match/v1/matches/requested").respond(
        200, json={"matchInfo": {"matchId": "different"}}
    )
    try:
        with pytest.raises(RiotResponseError):
            await provider.get_match("requested")
    finally:
        await provider.close()


@pytest.mark.asyncio
@respx.mock
async def test_long_429_never_retries_or_truncates(monkeypatch):
    from unittest.mock import AsyncMock

    sleep = AsyncMock()
    monkeypatch.setattr("backend.providers.base.client.asyncio.sleep", sleep)
    provider = RiotProvider(RiotConfig(api_key="synthetic", retries=2))
    route = respx.get(
        "https://eu.api.riotgames.com/val/status/v1/platform-data"
    ).respond(429, headers={"Retry-After": "7200"})
    try:
        with pytest.raises(RiotRateLimitError) as error:
            await provider.client.get("/val/status/v1/platform-data")
        assert error.value.retry_after == 7200
        assert route.call_count == 1
        sleep.assert_not_awaited()
    finally:
        await provider.close()
