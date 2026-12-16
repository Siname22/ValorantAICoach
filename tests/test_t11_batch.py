"""T11-D cache, authorization and fencing regressions."""

import asyncio
import threading
from datetime import timedelta

import pytest
from backend.app.domain.models import PlayerNotFoundError, PlayerServiceUnavailableError
from backend.app.storage.models import LinkedAccountRecord, PlayerSnapshot
from backend.app.storage.riot_sync import SyncBusy
from sqlalchemy import event
from sqlalchemy.orm import Session
from tests import test_data_engine as fixtures

acquisition = fixtures.acquisition


@pytest.mark.asyncio
@pytest.mark.parametrize("size", [1, 5, 10, 20])
async def test_constant_hot_read(acquisition, size):
    f = acquisition
    ids = [f"m{n}" for n in reversed(range(size))]
    f.provider.get_match_ids.return_value = ids
    await f.engine.sync(f.user, f.account, limit=size)
    statements = []

    def count(conn, cursor, sql, *args):
        statements.append(sql)

    event.listen(f.store.engine, "before_cursor_execute", count)
    try:
        hot = await f.engine.sync(f.user, f.account, limit=size)
    finally:
        event.remove(f.store.engine, "before_cursor_execute", count)
    assert [m.match_id for m in hot.matches] == ids
    assert hot.status == "cached" and hot.reused == size
    assert f.provider.get_match.await_count == size
    assert (
        f.provider.get_match_ids.await_count
        == f.provider.get_active_shard.await_count
        == 1
    )
    assert len(statements) <= 15
    assert (
        sum("FROM player_snapshots" in s and s.startswith("SELECT") for s in statements)
        == 2
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad",
    [
        "wrong_id",
        "provider",
        "metadata",
        "shape",
        "manifest",
        "stats",
        "reserved",
        "oversize",
    ],
)
async def test_broken_cache_never_delivered(acquisition, bad):
    f = acquisition
    await f.engine.sync(f.user, f.account)
    g = f.sync.grant(f.user, f.account)
    with Session(f.store.engine) as s, s.begin():
        row = s.get(PlayerSnapshot, f.sync.key(g, "m1"))
        manifest = s.get(PlayerSnapshot, f.sync.key(g, "manifest"))
        if bad == "metadata":
            row.providers = ["henrik"]
        elif bad == "shape":
            row.payload = []
        elif bad == "manifest":
            manifest.payload = {"ids": ["m1", "m1"], "limit": 20, "at": "invalid"}
        elif bad in ("reserved", "oversize"):
            manifest.payload = {
                **manifest.payload,
                "ids": ["manifest"] if bad == "reserved" else ["m1"] * 21,
            }
        else:
            field, value = {
                "provider": ("provider", "henrik"),
                "wrong_id": ("match_id", "m2"),
                "stats": ("kills", -1),
            }[bad]
            row.payload = {"match": {**row.payload["match"], field: value}}
    result = await f.engine.sync(f.user, f.account)
    assert result.status == "synced"
    assert [m.match_id for m in result.matches] == ["m1", "m2"]
    assert all(m.provider == "riot" and m.kills == 20 for m in result.matches)
    assert result.downloaded == (
        0 if bad in ("manifest", "reserved", "oversize") else 1
    )


@pytest.mark.asyncio
async def test_batch_unique_order_missing_expired_and_fencing(acquisition):
    f = acquisition
    f.provider.get_match_ids.return_value = ["m1", "m2", "m3"]
    await f.engine.sync(f.user, f.account)
    g = f.sync.grant(f.user, f.account)
    with Session(f.store.engine) as s, s.begin():
        s.get(PlayerSnapshot, f.sync.key(g, "m2")).expires_at = f.now[0]
    assert not f.sync.read_many(g, []).matches
    batch = f.sync.read_many(g, ["m3", "missing", "m1", "m2", "m3"])
    assert list(batch.matches) == ["m3", "m1"]
    for invalid in (["m1"] * 21, ["manifest"], [None], ["x" * 129]):
        with pytest.raises(ValueError):
            f.sync.read_many(g, invalid)
    old = f.sync.claim(g)
    f.now[0] += timedelta(seconds=61)
    new = f.sync.claim(g)
    with pytest.raises(SyncBusy):
        f.sync.read_many(g, ["m1"], old)
    assert list(f.sync.read_many(g, ["m1"], new).matches) == ["m1"]
    with pytest.raises(SyncBusy):
        f.sync.put(g, old, "manifest", {}, manifest=True)
    f.sync.release(g, new)
    result = await f.engine.sync(f.user, f.account)
    assert (result.downloaded, result.reused) == (1, 2)


@pytest.mark.asyncio
@pytest.mark.parametrize("change", ["revoke", "consent", "snapshot", "replace"])
async def test_change_after_batch_before_delivery(acquisition, change):
    f = acquisition
    await f.engine.sync(f.user, f.account)
    g = f.sync.grant(f.user, f.account)
    with Session(f.store.engine) as s, s.begin():
        s.get(PlayerSnapshot, f.sync.key(g, "m2")).expires_at = f.now[0] + timedelta(
            seconds=2
        )
    ready, resume = threading.Event(), threading.Event()
    original = f.sync.read_cached

    def pause(*args):
        result = original(*args)
        assert result is not None
        ready.set()
        assert resume.wait(5)
        return result

    f.sync.read_cached = pause
    task = asyncio.create_task(f.engine.sync(f.user, f.account))
    try:
        assert await asyncio.to_thread(ready.wait, 5)
        if change == "revoke":
            await f.engine.revoke(f.user, f.account)
        elif change == "replace":
            with Session(f.store.engine) as s, s.begin():
                s.get(LinkedAccountRecord, f.account).riot_consent_id = "next"
        else:
            f.now[0] += timedelta(seconds=3 if change == "snapshot" else 172801)
    finally:
        resume.set()
    with pytest.raises(
        PlayerServiceUnavailableError if change == "snapshot" else PlayerNotFoundError
    ):
        await task
    assert f.provider.get_match.await_count == 2


@pytest.mark.asyncio
async def test_same_identity_distinct_accounts_and_scope(acquisition):
    from dataclasses import replace

    f = acquisition
    await f.engine.sync(f.user, f.account)
    user = f.store.create_user("peer@example.test", "synthetic")["id"]
    g = f.sync.grant(f.user, f.account)
    with Session(f.store.engine) as s, s.begin():
        s.add(
            LinkedAccountRecord(
                id="second",
                user_id=user,
                puuid=g.puuid,
                region=g.region,
                game_name="Other",
                tag_line="TEST",
                linked_at=f.now[0],
                riot_consent_id=g.consent_id,
                riot_consent_puuid=g.puuid,
                riot_consent_expires_at=f.now[0] + timedelta(days=1),
            )
        )
    peer = f.sync.grant(user, "second")
    assert not f.sync.read_many(peer, ["m1"]).matches
    for wrong in (
        replace(g, user_id=user),
        replace(g, region="na"),
        replace(g, account_id="second"),
    ):
        with pytest.raises(PlayerNotFoundError):
            f.sync.read_many(wrong, ["m1"])
    with Session(f.store.engine) as s, s.begin():
        s.get(PlayerSnapshot, f.sync.key(g, "m1")).linked_account_id = "second"
    assert not f.sync.read_many(g, ["m1"]).matches
    assert not f.sync.read_many(peer, ["m1"]).matches


@pytest.mark.asyncio
async def test_batch_disconnect_and_recovery(acquisition):
    f = acquisition
    await f.engine.sync(f.user, f.account)

    def disconnect(conn, cursor, sql, params, ctx, many):
        if "FROM player_snapshots" in sql and " IN (" in sql:
            conn.connection.driver_connection.close()

    event.listen(f.store.engine, "before_cursor_execute", disconnect)
    try:
        with pytest.raises(PlayerServiceUnavailableError):
            await f.engine.sync(f.user, f.account)
    finally:
        event.remove(f.store.engine, "before_cursor_execute", disconnect)
    assert (await f.engine.sync(f.user, f.account)).reused == 2
    assert f.provider.get_match.await_count == 2


@pytest.mark.asyncio
async def test_cancel_during_hot_batch(acquisition):
    f = acquisition
    await f.engine.sync(f.user, f.account)
    ready, resume = threading.Event(), threading.Event()

    def pause(conn, cursor, sql, params, ctx, many):
        if "FROM player_snapshots" in sql and " IN (" in sql:
            ready.set()
            assert resume.wait(5)

    event.listen(f.store.engine, "before_cursor_execute", pause)
    task = asyncio.create_task(f.engine.sync(f.user, f.account))
    try:
        assert await asyncio.to_thread(ready.wait, 5)
        task.cancel()
        resume.set()
        with pytest.raises(asyncio.CancelledError):
            await task
    finally:
        resume.set()
        event.remove(f.store.engine, "before_cursor_execute", pause)
    await f.engine.revoke(f.user, f.account)
    assert fixtures.rows(f) == []


@pytest.mark.asyncio
async def test_stored_excludes_corrupt_details_and_wrong_operation(acquisition):
    f = acquisition
    await f.engine.sync(f.user, f.account)
    g = f.sync.grant(f.user, f.account)
    with Session(f.store.engine) as s, s.begin():
        s.get(PlayerSnapshot, f.sync.key(g, "m1")).operation = "legacy"
        s.get(PlayerSnapshot, f.sync.key(g, "m2")).payload = {
            "match": {"provider": "riot"}
        }
    assert (await f.engine.stored(f.user, f.account)).matches == []
    assert f.sync.read_many(g, ["m1", "m2"]).matches == {}


@pytest.mark.asyncio
async def test_empty_manifest_and_duplicate_provider_ids(acquisition):
    f = acquisition
    f.provider.get_match_ids.return_value = []
    assert not (await f.engine.sync(f.user, f.account)).matches
    assert (await f.engine.sync(f.user, f.account)).status == "cached"
    f.now[0] += timedelta(seconds=61)
    f.provider.get_match_ids.return_value = ["m2", "m1", "m2"]
    result = await f.engine.sync(f.user, f.account)
    assert [m.match_id for m in result.matches] == ["m2", "m1"]
    assert f.provider.get_match.await_count == 2
