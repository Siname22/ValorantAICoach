"""Synthetic consent and transport only; never use operator databases or APIs."""

import asyncio
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from alembic import command
from alembic.config import Config
from backend.app.core.config import get_settings
from backend.app.core.security import create_access_token
from backend.app.domain.models import (
    PlayerNotFoundError,
    PlayerServiceError,
    PlayerServiceRateLimitError,
    PlayerServiceUnavailableError,
)
from backend.app.services.riot_data_engine import RiotDataEngine
from backend.app.storage.models import LinkedAccountRecord, PlayerSnapshot, UserRecord
from backend.app.storage.repository import SQLPlayerStore
from backend.app.storage.riot_sync import RiotSyncStore, SyncBusy
from backend.providers.riot.exceptions import RiotRateLimitError
from backend.providers.riot.provider import RiotProvider
from sqlalchemy import delete, select
from sqlalchemy.orm import Session


def detail(mid="m1", *, completed=True, region="eu", puuid="synthetic-player"):
    return {
        "matchInfo": {
            "matchId": mid,
            "region": region,
            "isCompleted": completed,
            "mapId": "/Game/Maps/Ascent/Ascent",
            "gameMode": "competitive",
            "gameStartMillis": 1712345678000,
            "gameLengthMillis": 1800000,
        },
        "players": [
            {
                "puuid": puuid,
                "teamId": "Blue",
                "characterId": "add6443a-41bd-e414-f6ad-e58d267f4e95",
                "stats": {
                    "kills": 20,
                    "deaths": 10,
                    "assists": 5,
                    "score": 4000,
                    "roundsPlayed": 20,
                },
            },
            {"puuid": "raw-private-other", "gameName": "NeverPersist", "stats": {}},
        ],
        "teams": [
            {"teamId": "Blue", "won": True, "roundsWon": 13, "roundsPlayed": 20},
            {"teamId": "Red", "won": False, "roundsWon": 7, "roundsPlayed": 20},
        ],
    }


def provider(ids=None):
    return SimpleNamespace(
        config=SimpleNamespace(region="eu"),
        get_active_shard=AsyncMock(return_value="eu"),
        get_match_ids=AsyncMock(return_value=ids or ["m1", "m2"]),
        get_match=AsyncMock(side_effect=lambda mid: detail(mid)),
        _summarize_match=RiotProvider._summarize_match,
    )


@pytest.fixture
def acquisition(monkeypatch, tmp_path, request):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.chdir(tmp_path)
    url = f"sqlite+pysqlite:///{(tmp_path / 'acquisition.db').as_posix()}"
    postgres_url = os.environ.get("T11_TEST_DATABASE_URL")
    if postgres_url:
        from tests.isolated_postgres import isolated_url

        url = isolated_url(postgres_url, "t11", request)
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("DATABASE_ENABLED", "true")
    monkeypatch.setenv("APP_ENV", "test")
    get_settings.cache_clear()
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "database/migrations"))
    command.upgrade(config, "head")
    store = SQLPlayerStore(url, ttl_seconds=60, test_mode=True)
    now = [datetime.now(UTC)]
    user = store.create_user("owner@example.test", "synthetic-hash")
    with Session(store.engine) as session, session.begin():
        session.add(
            LinkedAccountRecord(
                id="link-one",
                user_id=user["id"],
                game_name="Synthetic",
                tag_line="TEST",
                puuid="synthetic-player",
                region="eu",
                linked_at=now[0],
                riot_consent_id="synthetic-consent",
                riot_consent_puuid="synthetic-player",
                riot_consent_expires_at=now[0] + timedelta(days=2),
            )
        )
    sync_store = RiotSyncStore(store, clock=lambda: now[0])
    p = provider()
    fixture = SimpleNamespace(
        store=store,
        sync=sync_store,
        now=now,
        provider=p,
        engine=RiotDataEngine(sync_store, p),
        user=user["id"],
        account="link-one",
        url=url,
    )
    try:
        yield fixture
    finally:
        store.close()
        get_settings.cache_clear()


def rows(f):
    with Session(f.store.engine) as session:
        return session.scalars(select(PlayerSnapshot)).all()


@pytest.mark.asyncio
async def test_cold_hot_restart_incremental_and_minimization(acquisition):
    f = acquisition
    cold = await f.engine.sync(f.user, f.account, limit=2)
    assert (cold.status, cold.downloaded, cold.reused) == ("synced", 2, 0)
    assert f.provider.get_active_shard.await_count == 1
    assert f.provider.get_match_ids.await_count == 1
    hot = await f.engine.sync(f.user, f.account, limit=1)
    assert (hot.status, hot.downloaded, hot.reused) == ("cached", 0, 1)
    # New SQL engine and acquisition service simulate an application restart.
    restarted_store = SQLPlayerStore(f.url, ttl_seconds=60, test_mode=True)
    p = provider(["m3", "m2"])
    restarted = RiotDataEngine(
        RiotSyncStore(restarted_store, clock=lambda: f.now[0]), p
    )
    try:
        cached = await restarted.sync(f.user, f.account, limit=2)
        assert cached.status == "cached"
        p.get_match_ids.assert_not_awaited()
        f.now[0] += timedelta(seconds=61)
        incremental = await restarted.sync(f.user, f.account, limit=2)
        assert (incremental.downloaded, incremental.reused) == (1, 1)
        p.get_match.assert_awaited_once_with("m3")
        assert p.get_active_shard.await_count == p.get_match_ids.await_count == 1
    finally:
        restarted_store.close()
    payloads = json.dumps([r.payload for r in rows(f)])
    assert "raw-private-other" not in payloads
    assert "NeverPersist" not in payloads
    assert "synthetic-player" not in payloads
    assert len(rows(f)) == 4  # Three summaries plus one replaced manifest.


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invalid", ["foreign_owner", "no_consent", "expired", "changed_puuid", "inactive"]
)
async def test_invalid_authorization_blocks_hot_and_cold_reads(acquisition, invalid):
    f = acquisition
    await f.engine.sync(f.user, f.account)
    with Session(f.store.engine) as session, session.begin():
        a = session.get(LinkedAccountRecord, f.account)
        if invalid == "no_consent":
            a.riot_consent_id = None
        elif invalid == "expired":
            a.riot_consent_expires_at = f.now[0]
        elif invalid == "changed_puuid":
            a.puuid = "other"
        elif invalid == "inactive":
            session.get(UserRecord, f.user).is_active = False
    user = "foreign-owner" if invalid == "foreign_owner" else f.user
    count = f.provider.get_match_ids.await_count
    for action in (f.engine.sync, f.engine.stored):
        with pytest.raises(PlayerNotFoundError):
            await action(user, f.account)
    assert f.provider.get_match_ids.await_count == count


@pytest.mark.asyncio
async def test_closed_activation_blocks_transport_even_with_cached_manifest(
    acquisition,
):
    f = acquisition
    await f.engine.sync(f.user, f.account)
    closed = RiotDataEngine(f.sync, None)
    with pytest.raises(PlayerServiceUnavailableError):
        await closed.sync(f.user, f.account)
    assert (await closed.stored(f.user, f.account)).reused == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "change", ["revoke", "unlink", "delete_user", "replace_consent", "expire_lease"]
)
async def test_change_during_download_cannot_resurrect_data(acquisition, change):
    f = acquisition

    async def download(mid):
        if change == "revoke":
            f.sync.revoke(f.user, f.account)
        elif change == "delete_user":
            f.store.delete_user(f.user)
        elif change == "expire_lease":
            f.now[0] += timedelta(seconds=61)
        else:
            with Session(f.store.engine) as session, session.begin():
                if change == "unlink":
                    session.execute(delete(LinkedAccountRecord))
                else:
                    session.get(LinkedAccountRecord, f.account).riot_consent_id = (
                        "new-consent"
                    )
        return detail(mid)

    f.provider.get_match.side_effect = download
    with pytest.raises((PlayerNotFoundError, SyncBusy)):
        await f.engine.sync(f.user, f.account)
    assert rows(f) == []


def test_stale_lease_cannot_write_or_release_new_owner(acquisition):
    f = acquisition
    grant = f.sync.grant(f.user, f.account)
    old = f.sync.claim(grant)
    with pytest.raises(SyncBusy):
        f.sync.claim(grant)
    f.now[0] += timedelta(seconds=61)
    new = f.sync.claim(grant)
    with pytest.raises(SyncBusy):
        f.sync.put(grant, old, "m1", {"match": {}})
    f.sync.release(grant, old)
    f.sync.check(grant, new)


@pytest.mark.asyncio
async def test_simultaneous_calls_share_one_acquisition(acquisition):
    f = acquisition
    results = await asyncio.gather(
        *(f.engine.sync(f.user, f.account) for _ in range(5))
    )
    assert sum(r.downloaded for r in results) == 2
    assert f.provider.get_match_ids.await_count == 1
    assert f.provider.get_match.await_count == 2


@pytest.mark.asyncio
async def test_incomplete_match_retried_without_redownloading_completed_match(
    acquisition,
):
    f = acquisition
    f.provider.get_match.side_effect = lambda mid: detail(mid, completed=mid != "m2")
    first = await f.engine.sync(f.user, f.account)
    assert (first.status, first.incomplete, first.last_synced_at) == (
        "partial",
        1,
        None,
    )
    assert len(rows(f)) == 1
    f.provider.get_match.reset_mock()
    f.provider.get_match.side_effect = lambda mid: detail(mid)
    second = await f.engine.sync(f.user, f.account)
    assert (second.status, second.downloaded, second.reused) == ("synced", 1, 1)
    f.provider.get_match.assert_awaited_once_with("m2")


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", ["id", "region", "player"])
async def test_invalid_match_identity_not_persisted(acquisition, invalid):
    f = acquisition
    f.provider.get_match_ids.return_value = ["m1"]
    f.provider.get_match.side_effect = None
    f.provider.get_match.return_value = detail(
        "other" if invalid == "id" else "m1",
        region="na" if invalid == "region" else "eu",
        puuid="other" if invalid == "player" else "synthetic-player",
    )
    if invalid == "player":
        result = await f.engine.sync(f.user, f.account)
        assert result.status == "partial"
    else:
        with pytest.raises(PlayerServiceError):
            await f.engine.sync(f.user, f.account)
    assert rows(f) == []


@pytest.mark.asyncio
async def test_shard_mismatch_prevents_matchlist_transport(acquisition):
    f = acquisition
    f.provider.get_active_shard.return_value = "na"
    with pytest.raises(PlayerNotFoundError):
        await f.engine.sync(f.user, f.account)
    f.provider.get_match_ids.assert_not_awaited()


@pytest.mark.asyncio
async def test_rate_limit_releases_lease_without_retry(acquisition):
    f = acquisition
    error = RiotRateLimitError("synthetic", 429)
    error.retry_after = 7200
    f.provider.get_match_ids.side_effect = error
    with pytest.raises(PlayerServiceRateLimitError) as raised:
        await f.engine.sync(f.user, f.account)
    assert raised.value.retry_after == 7200
    assert f.provider.get_match_ids.await_count == 1
    assert rows(f) == []
    grant = f.sync.grant(f.user, f.account)
    assert f.sync.claim(grant)


@pytest.mark.asyncio
async def test_delete_owner_cascades_private_snapshots(acquisition):
    f = acquisition
    await f.engine.sync(f.user, f.account)
    assert len(rows(f)) == 3
    assert f.store.delete_user(f.user)
    assert rows(f) == []


def test_authenticated_api_sync_read_owner_isolation_and_revoke(
    acquisition, monkeypatch
):
    from backend.main import app
    from fastapi.testclient import TestClient

    f = acquisition
    for name in ("RIOT", "HENRIK", "TRACKER"):
        monkeypatch.setenv(name + "_ENABLED", "false")
        monkeypatch.setenv(name + "_API_KEY", "")
    headers = {"Authorization": "Bearer " + create_access_token({"sub": f.user})}
    other = f.store.create_user("other@example.test", "synthetic-hash")
    other_headers = {
        "Authorization": "Bearer " + create_access_token({"sub": other["id"]})
    }
    path = "/data-engine/accounts/" + f.account
    with TestClient(app) as client:
        # Authentication and SQL user lookup remain real; only Riot is synthetic.
        app.state.player_service.riot_engine = f.engine
        assert client.post(path + "/sync").status_code == 401
        assert client.post(path + "/sync", headers=other_headers).status_code == 404
        assert client.post(path + "/sync?limit=21", headers=headers).status_code == 422
        cold = client.post(path + "/sync?limit=2", headers=headers)
        assert cold.status_code == 200, cold.text
        assert cold.json()["downloaded"] == 2
        stored = client.get(path + "/matches", headers=headers)
        assert stored.status_code == 200
        assert len(stored.json()["matches"]) == 2
        assert (
            client.delete(path + "/consent", headers=other_headers).status_code == 404
        )
        assert client.delete(path + "/consent", headers=headers).status_code == 204
        assert client.get(path + "/matches", headers=headers).status_code == 404
        assert client.post(path + "/sync", headers=headers).status_code == 404
    assert f.provider.get_match.await_count == 2
    assert rows(f) == []


def test_migration_downgrade_removes_private_snapshots_only(acquisition):
    f = acquisition
    # Migration roundtrip is tested on this fresh, isolated DB, never live data.
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option(
        "script_location",
        str(Path(__file__).resolve().parents[1] / "database/migrations"),
    )
    now = f.now[0]
    with Session(f.store.engine) as session, session.begin():
        for key, link in [("private", f.account), ("legacy", None)]:
            session.add(
                PlayerSnapshot(
                    key=key,
                    operation="fixture",
                    linked_account_id=link,
                    payload={},
                    providers=[],
                    observed_at=now,
                    expires_at=now + timedelta(days=1),
                )
            )
    command.downgrade(config, "20261212_01")
    command.upgrade(config, "head")
    command.upgrade(config, "head")
    assert [r.key for r in rows(f)] == ["legacy"]
    with Session(f.store.engine) as session:
        assert session.get(LinkedAccountRecord, f.account).riot_consent_id is None
