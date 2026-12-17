"""Deterministic synthetic regressions for the consolidation audit."""

import asyncio
import json
import multiprocessing
import os
import threading
import time
from datetime import timedelta
from pathlib import Path

import pytest
from backend.app.domain.models import (
    PlayerNotFoundError,
    PlayerServiceError,
    PlayerServiceUnavailableError,
)
from backend.app.storage.models import LinkedAccountRecord
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from tests import test_data_engine as fixtures
from tests.test_data_engine import detail, provider, rows

acquisition = fixtures.acquisition


@pytest.mark.asyncio
async def test_exhausted_transport_timeout_is_unavailable(acquisition):
    from backend.providers.base.exceptions import TimeoutError as ProviderTimeoutError

    f = acquisition
    f.provider.get_match.side_effect = ProviderTimeoutError("synthetic timeout")
    with pytest.raises(PlayerServiceUnavailableError):
        await f.engine.sync(f.user, f.account)


@pytest.mark.asyncio
async def test_missing_official_region_fails_closed(acquisition):
    f = acquisition

    async def download(mid):
        value = detail(mid)
        del value["matchInfo"]["region"]
        return value

    f.provider.get_match.side_effect = download
    # Live official MatchInfoDto (2026-12-14) includes region. Do not weaken it.
    with pytest.raises(PlayerServiceError):
        await f.engine.sync(f.user, f.account)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["cached", "stored"])
async def test_revocation_after_last_cache_read_blocks_return(acquisition, mode):
    f = acquisition
    await f.engine.sync(f.user, f.account)
    operation = "read_cached" if mode == "cached" else "list_matches"
    original = getattr(f.sync, operation)

    def revoke_after_read(*args):
        value = original(*args)
        assert value is not None
        f.sync.revoke(f.user, f.account)
        return value

    setattr(f.sync, operation, revoke_after_read)
    action = f.engine.sync if mode == "cached" else f.engine.stored
    with pytest.raises(PlayerNotFoundError):
        await action(f.user, f.account)


@pytest.mark.asyncio
async def test_cancel_during_claim_does_not_orphan_lease(acquisition):
    f = acquisition
    started, finish = threading.Event(), threading.Event()
    original = f.sync.claim

    def delayed_claim(grant, token=None):
        started.set()
        assert finish.wait(5)
        return original(grant, token)

    f.sync.claim = delayed_claim
    task = asyncio.create_task(f.engine.sync(f.user, f.account))
    assert await asyncio.to_thread(started.wait, 5)
    task.cancel()
    finish.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    # Drain executor work before inspecting the SQL lease.
    await asyncio.to_thread(lambda: None)
    with Session(f.store.engine) as session:
        assert session.get(LinkedAccountRecord, f.account).riot_sync_token is None


@pytest.mark.asyncio
async def test_expired_snapshots_are_physically_purged(acquisition):
    f = acquisition
    await f.engine.sync(f.user, f.account)
    f.now[0] += timedelta(days=3)
    f.sync.prune_expired()
    assert rows(f) == []


@pytest.mark.asyncio
async def test_revocation_during_release_blocks_return(acquisition):
    f = acquisition
    original = f.sync.release

    def release(grant, token):
        original(grant, token)
        f.sync.revoke(f.user, f.account)

    f.sync.release = release
    with pytest.raises(PlayerNotFoundError):
        await f.engine.sync(f.user, f.account)


@pytest.mark.asyncio
async def test_cancel_during_download_releases_lease(acquisition):
    f = acquisition
    started = asyncio.Event()

    async def download(mid):
        started.set()
        await asyncio.Event().wait()

    f.provider.get_match.side_effect = download
    task = asyncio.create_task(f.engine.sync(f.user, f.account))
    await asyncio.wait_for(started.wait(), 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    with Session(f.store.engine) as session:
        assert session.get(LinkedAccountRecord, f.account).riot_sync_token is None
    assert rows(f) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["put", "read_cached"])
async def test_cancellation_drains_inflight_sql(acquisition, operation):
    f = acquisition
    started, finish, committed = threading.Event(), threading.Event(), threading.Event()
    original = getattr(f.sync, operation)

    def delayed(*args, **kwargs):
        started.set()
        assert finish.wait(5)
        try:
            return original(*args, **kwargs)
        finally:
            committed.set()

    setattr(f.sync, operation, delayed)
    task = asyncio.create_task(f.engine.sync(f.user, f.account))
    assert await asyncio.to_thread(started.wait, 5)
    task.cancel()
    finish.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert committed.is_set()
    with Session(f.store.engine) as session:
        assert session.get(LinkedAccountRecord, f.account).riot_sync_token is None


@pytest.mark.asyncio
@pytest.mark.parametrize("interrupt", ["none", "revoke", "cancel", "expire"])
async def test_different_owners_sync_without_cross_account_leases(
    acquisition, interrupt
):
    from backend.app.storage.models import UserRecord

    f = acquisition
    with Session(f.store.engine) as session, session.begin():
        session.add(
            UserRecord(
                id="second-user",
                email="second@example.test",
                hashed_password="synthetic",
                created_at=f.now[0],
            )
        )
        session.flush()
        session.add(
            LinkedAccountRecord(
                id="second-link",
                user_id="second-user",
                game_name="Second",
                tag_line="TEST",
                puuid="synthetic-player",
                region="eu",
                linked_at=f.now[0],
                riot_consent_id="second-consent",
                riot_consent_puuid="synthetic-player",
                riot_consent_expires_at=f.now[0] + timedelta(days=2),
            )
        )
    from backend.app.services.riot_data_engine import RiotDataEngine

    second = provider()
    other = RiotDataEngine(f.sync, second)
    started, resume = asyncio.Event(), asyncio.Event()

    async def paused(mid):
        started.set()
        await resume.wait()
        return detail(mid)

    f.provider.get_match.side_effect = paused
    start = time.perf_counter()
    first = asyncio.create_task(f.engine.sync(f.user, f.account))
    await asyncio.wait_for(started.wait(), 5)
    peer = asyncio.create_task(other.sync("second-user", "second-link"))
    if interrupt == "revoke":
        await f.engine.revoke(f.user, f.account)
    elif interrupt == "cancel":
        first.cancel()
    elif interrupt == "expire":
        with Session(f.store.engine) as session, session.begin():
            session.get(LinkedAccountRecord, f.account).riot_consent_expires_at = f.now[
                0
            ]
    resume.set()
    results = await asyncio.gather(first, peer, return_exceptions=True)
    elapsed = round((time.perf_counter() - start) * 1000, 3)
    assert results[1].downloaded == 2
    if interrupt == "none":
        assert results[0].downloaded == 2
    else:
        expected = (
            asyncio.CancelledError if interrupt == "cancel" else PlayerNotFoundError
        )
        assert isinstance(results[0], expected)
        assert all(row.linked_account_id == "second-link" for row in rows(f))
    with Session(f.store.engine) as session:
        assert session.get(LinkedAccountRecord, f.account).riot_sync_token is None
    providers = [f.provider, second]
    misses = sum(p.get_match.await_count for p in providers)
    calls = misses + sum(
        p.get_active_shard.await_count + p.get_match_ids.await_count for p in providers
    )
    assert calls == (8 if interrupt == "none" else 7)
    if target := os.environ.get("T11_BENCHMARK_OUTPUT"):
        with Path(target).open("a", encoding="utf-8") as output:
            output.write(
                json.dumps(
                    dict(
                        scenario="owners_" + interrupt,
                        elapsed_ms=elapsed,
                        calls=calls,
                        misses=misses,
                        hits=0,
                        avoided=8 - calls,
                        duplicates=misses
                        - sum(
                            len({c.args[0] for c in p.get_match.await_args_list})
                            for p in providers
                        ),
                        errors=sum(isinstance(r, BaseException) for r in results),
                    )
                )
                + "\n"
            )
    f.sync.revoke(f.user, f.account)
    assert (await f.engine.stored("second-user", "second-link")).reused == 2
    with pytest.raises(PlayerNotFoundError):
        await f.engine.stored(f.user, "second-link")


@pytest.mark.asyncio
async def test_storage_and_cleanup_failure_preserves_cancellation(acquisition):
    f = acquisition
    original = f.sync.release

    def unavailable(*args):
        raise OperationalError("synthetic", {}, Exception("offline"))

    f.sync.release = unavailable
    f.provider.get_match.side_effect = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        await f.engine.sync(f.user, f.account)
    # Cleanup cannot succeed while SQL is down; expiry fences the stale token.
    f.now[0] += timedelta(seconds=61)
    f.sync.release = original
    grant = f.sync.grant(f.user, f.account)
    assert f.sync.claim(grant)
    f.sync.grant = unavailable
    with pytest.raises(PlayerServiceUnavailableError):
        await f.engine.stored(f.user, f.account)


def _process_claim(url, user, account, ready, output):
    from backend.app.storage.repository import SQLPlayerStore
    from backend.app.storage.riot_sync import RiotSyncStore, SyncBusy

    store = SQLPlayerStore(url, ttl_seconds=60, test_mode=True)
    sync = RiotSyncStore(store)
    try:
        grant = sync.grant(user, account)
        ready.wait(15)
        try:
            sync.claim(grant)
            output.put("claimed")
        except SyncBusy:
            output.put("busy")
    finally:
        store.close()


def test_postgres_independent_processes_have_one_lease(acquisition):
    f = acquisition
    if not f.url.startswith("postgresql"):
        pytest.skip("Requires isolated real PostgreSQL")
    ctx = multiprocessing.get_context("spawn")
    ready, output = ctx.Barrier(2), ctx.Queue()
    processes = [
        ctx.Process(
            target=_process_claim, args=(f.url, f.user, f.account, ready, output)
        )
        for _ in range(2)
    ]
    for process in processes:
        process.start()
    try:
        results = [output.get(timeout=20) for _ in processes]
        assert sorted(results) == ["busy", "claimed"]
    finally:
        for process in processes:
            process.join(20)
            if process.is_alive():
                process.terminate()
                process.join()
        output.close()
    assert all(process.exitcode == 0 for process in processes)


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [5, 10, 20])
async def test_measured_synthetic_sync_scenarios(acquisition, count):
    from backend.app.services.riot_data_engine import RiotDataEngine

    f = acquisition
    p = provider([f"m{i}" for i in range(count)])
    f.engine = RiotDataEngine(f.sync, p)
    statements = []

    def trace(*args):
        statements.append(args[2].split()[0])

    event.listen(f.store.engine, "before_cursor_execute", trace)
    measurements = []

    async def measure(name, concurrent=1):
        statements.clear()
        p.get_match.reset_mock()
        p.get_match_ids.reset_mock()
        p.get_active_shard.reset_mock()
        started = time.perf_counter()
        results = await asyncio.gather(
            *(f.engine.sync(f.user, f.account, limit=count) for _ in range(concurrent))
        )
        calls = (
            p.get_match.await_count
            + p.get_match_ids.await_count
            + p.get_active_shard.await_count
        )
        hits = sum(r.reused for r in results)
        assert hits + p.get_match.await_count == concurrent * count
        assert calls == (
            0
            if all(r.status == "cached" for r in results)
            else 2 + p.get_match.await_count
        )
        measurements.append(
            {
                "scenario": name,
                "calls": calls,
                "hits": hits,
                "misses": p.get_match.await_count,
                "avoided": concurrent * (count + 2) - calls,
                "duplicates": p.get_match.await_count
                - len({c.args[0] for c in p.get_match.await_args_list}),
                "errors": sum(r.incomplete for r in results),
                "limit": count,
                "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
                "sql_statements": len(statements),
                "detail_calls": p.get_match.await_count,
                "manifest_calls": p.get_match_ids.await_count,
                "shard_calls": p.get_active_shard.await_count,
            }
        )
        return results

    try:
        assert (await measure("cold"))[0].downloaded == count
        assert (await measure("hot"))[0].downloaded == 0
        f.now[0] += timedelta(seconds=61)
        assert (await measure("unchanged"))[0].downloaded == 0
        for new_count in (1, 3, 5):
            f.now[0] += timedelta(seconds=61)
            p.get_match_ids.return_value = [
                f"new{new_count}-{i}" for i in range(new_count)
            ] + p.get_match_ids.return_value[: count - new_count]
            assert (await measure(f"new_{new_count}"))[0].downloaded == new_count
        await measure("concurrent_hot_5", 5)
        f.engine = RiotDataEngine(f.sync, p)
        await measure("service_restart")
    finally:
        event.remove(f.store.engine, "before_cursor_execute", trace)
    target = os.environ.get("T11_BENCHMARK_OUTPUT")
    if target:
        with Path(target).open("a", encoding="utf-8") as output:
            for record in measurements:
                output.write(json.dumps(record) + "\n")


@pytest.mark.asyncio
async def test_postgres_lock_timeout_rollback_and_recovery(acquisition):
    from sqlalchemy import select, text

    f = acquisition
    if not f.url.startswith("postgresql"):
        pytest.skip("PostgreSQL row locks required")
    with f.sync._transaction() as tx:
        assert tx.scalar(text("SHOW statement_timeout")) == "2s"
        assert tx.scalar(text("SHOW lock_timeout")) == "500ms"
    with Session(f.store.engine) as session, session.begin():
        session.scalar(select(LinkedAccountRecord).with_for_update())
        with pytest.raises(PlayerServiceUnavailableError):
            await asyncio.wait_for(f.engine.sync(f.user, f.account), 5)
    f.provider.get_active_shard.assert_not_awaited()
    assert (await f.engine.sync(f.user, f.account)).downloaded == 2
    with pytest.raises(OperationalError) as timeout, f.sync._transaction() as tx:
        tx.get(LinkedAccountRecord, f.account).riot_consent_id = None
        tx.flush()
        tx.execute(text("SELECT pg_sleep(4)"))
    assert timeout.value.orig.sqlstate == "57014"
    assert (await f.engine.stored(f.user, f.account)).reused == 2
