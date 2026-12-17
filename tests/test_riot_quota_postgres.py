"""T11-C durable dispatch tests. No API credentials, internet or shared tables."""

import asyncio
import json
import multiprocessing
import os
import time
from pathlib import Path
from statistics import median

import httpx
import pytest
from alembic import command
from alembic.config import Config
from backend.app.storage.models import RiotQuotaRecord
from backend.providers.base.exceptions import TimeoutError as ProviderTimeout
from backend.providers.riot.client import RiotHTTPClient
from backend.providers.riot.config import RiotConfig
from backend.providers.riot.exceptions import RiotRateLimitError
from backend.providers.riot.quota import Closed, Exhausted, Policy, RiotQuota, State
from sqlalchemy import create_engine, select, update
from tests import test_data_engine
from tests.test_riot_quota import STATUS, policy_data

acquisition = test_data_engine.acquisition
TABLE = RiotQuotaRecord.__table__


@pytest.fixture
def ledger(acquisition, tmp_path):
    if not acquisition.url.startswith("postgresql"):
        pytest.skip("Set T11_TEST_DATABASE_URL for isolated PostgreSQL")

    def create(capacity=2, *, data=None):
        policy = Policy.model_validate(
            data if data is not None else policy_data(capacity)
        )
        initial = State(policy=policy)
        witness = tmp_path / "independent.sha256"
        with acquisition.store.engine.begin() as conn:
            conn.execute(
                TABLE.insert().values(domain=policy.domain, state=initial.model_dump())
            )
        witness.write_bytes(initial.digest())
        return RiotQuota(acquisition.store.engine, witness, policy)

    return create


def read(q):
    with q.engine.connect() as conn:
        return State.model_validate(conn.scalar(select(TABLE.c.state)))


def client(q, handler, retries=0):
    return RiotHTTPClient(
        RiotConfig(
            _env_file=None,
            retries=retries,
            backoff_factor=0.01,
            total_timeout_seconds=60,
        ),
        "riot",
        quota=q,
        transport=httpx.MockTransport(handler),
    )


@pytest.mark.asyncio
async def test_wire_retry_spends_twice_and_restart_denies(ledger):
    q = ledger()
    seen = []

    def handler(request):
        seen.append(read(q).pending.ticket)
        return httpx.Response(502 if len(seen) == 1 else 200, content=b"malformed")

    c = client(q, handler, 1)
    try:
        response = await c.get(STATUS)
        with pytest.raises(ValueError):
            response.json()
        assert len(set(seen)) == 2
        assert [e.ticket for e in read(q).events] == seen
    finally:
        await c.close()
    other = client(RiotQuota(q.engine, q.witness, q.policy), handler)
    try:
        with pytest.raises(Exhausted):
            await (await other.get_client()).get(STATUS)
        assert len(seen) == 2
    finally:
        await other.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["timeout", "cancel", "lost_finish", "network"])
async def test_unresolved_attempt_survives_restart(ledger, failure):
    q = ledger()
    calls = []

    async def handler(request):
        calls.append(1)
        if failure == "cancel":
            raise asyncio.CancelledError
        if failure == "timeout":
            raise httpx.ReadTimeout("test")
        if failure == "network":
            raise httpx.ReadError("test")
        q.witness.write_bytes(b"broken")
        return httpx.Response(200)

    c = client(q, handler)
    try:
        with pytest.raises(
            {
                "timeout": ProviderTimeout,
                "cancel": asyncio.CancelledError,
                "network": ProviderTimeout,
                "lost_finish": Closed,
            }[failure]
        ):
            await c.get(STATUS)
        assert read(q).pending
        with pytest.raises(Closed):
            await RiotQuota(q.engine, q.witness, q.policy).reserve("eu/status")
        assert len(calls) == 1
    finally:
        await c.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [429, 503])
async def test_cooldown_durable_on_backoff(ledger, status):
    from backend.providers.riot.exceptions import RiotError

    q = ledger()
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(status, headers={"Retry-After": "120"})

    c = client(q, handler, 2)
    try:
        with pytest.raises(RiotError) as err:
            await c.get(STATUS)
        assert err.value.status_code == status
        assert len(calls) == 1
        with pytest.raises(Exhausted) as blocked:
            await RiotQuota(q.engine, q.witness, q.policy).reserve("eu/status")
        assert blocked.value.retry_after > 100
    finally:
        await c.close()


@pytest.mark.asyncio
async def test_concurrent_429_stops_retry_across_instances(ledger, monkeypatch):
    q = ledger()
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(
            502 if len(calls) == 1 else 429, headers={"Retry-After": "60"}
        )

    a = client(q, handler, 1)
    b = client(RiotQuota(q.engine, q.witness, q.policy), handler)

    async def race(delay):
        with pytest.raises(RiotRateLimitError):
            await b.get(STATUS)

    monkeypatch.setattr("backend.providers.base.client.asyncio.sleep", race)
    try:
        with pytest.raises(Exhausted) as denied:
            await a.get(STATUS)
        assert denied.value.reason == "cooldown"
        assert len(calls) == 2
    finally:
        await a.close()
        await b.close()


@pytest.mark.asyncio
async def test_restore_and_policy_mismatch(ledger):
    q = ledger()
    before = read(q)
    ticket = await q.reserve("eu/status")
    await q.finish(ticket, 200, httpx.Headers())
    with pytest.raises(Closed):
        await q.finish(ticket, 200, httpx.Headers())
    with pytest.raises(Closed):
        await RiotQuota(
            q.engine, q.witness, q.policy.model_copy(update={"revision": 2})
        ).reserve("eu/status")
    with q.engine.begin() as conn:
        conn.execute(update(TABLE).values(state=before.model_dump()))
    with pytest.raises(Closed, match="quota"):
        await q.reserve("eu/status")
    assert q.metrics["continuity"] == 1


@pytest.mark.asyncio
async def test_db_lock_connection_loss_and_recovery(ledger):
    q = ledger()
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(200)

    c = client(q, handler)
    try:
        with q.engine.begin() as conn:
            conn.execute(select(TABLE).with_for_update())
            with pytest.raises(Closed):
                await c.get(STATUS)
        assert q.metrics["lock_timeout"] == 1
        from sqlalchemy import event

        def disconnect(conn, cursor, statement, parameters, context, many):
            if "FOR UPDATE" in statement:
                conn.connection.driver_connection.close()

        event.listen(q.engine, "before_cursor_execute", disconnect)
        try:
            with pytest.raises(Closed):
                await c.get(STATUS)
        finally:
            event.remove(q.engine, "before_cursor_execute", disconnect)
        assert not calls
        assert (await c.get(STATUS)).status_code == 200
        assert len(calls) == 1
    finally:
        await c.close()


def worker(url, witness, data, barrier, mode):
    engine = create_engine(url)
    q = RiotQuota(engine, witness, Policy.model_validate(data))

    async def run():
        barrier.wait(15)
        try:
            ticket = await q.reserve("eu/status")
        except Closed as exc:
            return 11 if exc.reason == "pending" else 12
        except Exhausted as exc:
            return 10 if exc.reason == "exhausted" else 13
        if mode == "crash":
            os._exit(22)
        await q.finish(
            ticket,
            429 if mode == "cooldown" else 200,
            httpx.Headers({"Retry-After": "60"}),
        )
        return 0

    raise SystemExit(asyncio.run(run()))


@pytest.mark.parametrize("mode", ["race", "crash", "cooldown"])
def test_worker_contention_and_crash(ledger, acquisition, mode):
    q = ledger(1 if mode == "race" else 10)
    ctx = multiprocessing.get_context("spawn")

    def launch(count, action):
        barrier = ctx.Barrier(count)
        group = [
            ctx.Process(
                target=worker,
                args=(
                    acquisition.url,
                    q.witness,
                    q.policy.model_dump(),
                    barrier,
                    action,
                ),
            )
            for _ in range(count)
        ]
        for proc in group:
            proc.start()
        for proc in group:
            proc.join(30)
            if proc.is_alive():
                proc.terminate()
                proc.join()
        return sorted(proc.exitcode for proc in group)

    if mode == "race":
        codes = launch(3, mode)
        assert codes.count(0) == 1 and set(codes) <= {0, 10, 11}
        assert len(read(q).events) == 1
    else:
        assert launch(1, mode) == [22 if mode == "crash" else 0]
        if mode == "crash":
            assert read(q).pending
        else:
            assert read(q).cooldowns["global"] > read(q).observed
    assert launch(1, "restart") == [{"crash": 11, "race": 10, "cooldown": 13}[mode]]


def test_downgrade_refuses_live_ledger(ledger):
    q = ledger()
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "database/migrations"))
    with pytest.raises(RuntimeError, match="Cannot discard"):
        command.downgrade(config, "20261214_01")
    assert read(q).policy == q.policy


@pytest.mark.asyncio
@pytest.mark.parametrize("users", [5, 10, 50, 100, 500, 1000])
async def test_bounded_load(ledger, users):
    capacity = users // 2
    q = ledger(capacity)
    sent = []

    async def handle(req):
        sent.append(req.extensions["logical"])
        return httpx.Response(200)

    c = client(q, handle)
    timings = []
    gate = asyncio.Semaphore(8)

    async def one(user):
        begin = time.perf_counter()
        async with gate:
            try:
                await c.get(STATUS, extensions={"logical": user})
                return True
            except Exhausted:
                return False
            finally:
                timings.append((time.perf_counter() - begin) * 1000)

    try:
        start = time.perf_counter()
        accepted = sum(await asyncio.gather(*(one(i) for i in range(users))))
        seconds = time.perf_counter() - start
        state = read(q)
        assert accepted == len(sent) == len(set(sent)) == capacity == len(state.events)
        assert q.metrics["accepted"] == q.metrics["finished"] == capacity
        assert q.metrics["exhausted"] == users - capacity
        assert not state.pending
        timings.sort()
        record = dict(
            users=users,
            accepted=accepted,
            rejected=users - accepted,
            sent=len(sent),
            excess=max(0, len(sent) - capacity),
            duplicates=len(sent) - len(set(sent)),
            p50=round(median(timings), 3),
            p95=round(timings[(95 * users - 1) // 100], 3),
            p99=round(timings[(99 * users - 1) // 100], 3) if users >= 100 else None,
            decisions_s=round(users / seconds, 2),
            sends_s=round(len(sent) / seconds, 2),
            metrics=dict(q.metrics),
        )
        if path := os.getenv("T11_QUOTA_OUTPUT"):
            with Path(path).open("a", encoding="utf-8") as out:
                out.write(json.dumps(record) + "\n")
    finally:
        await c.close()


@pytest.mark.asyncio
async def test_real_scopes_and_minimization(ledger):
    from tests.test_riot_quota_rules import multi

    data = multi()
    data["windows"]["eu/val-match"][0]["capacity"] = 1
    data["windows"]["global"][0]["capacity"] = 3
    q = ledger(data=data)
    c = client(
        q, lambda request: httpx.Response(200, json={"discard": "private-content"})
    )
    try:
        await c.get("/val/match/v1/matchlists/by-puuid/synthetic-private")
        with pytest.raises(Exhausted):
            await c.get("/val/match/v1/matches/different")
        await c.get(STATUS)
        other = RiotHTTPClient(
            RiotConfig(region="na", _env_file=None),
            "riot",
            quota=q,
            transport=httpx.MockTransport(lambda req: httpx.Response(200)),
        )
        try:
            await other.get("/val/match/v1/matchlists/by-puuid/second")
        finally:
            await other.close()
        with pytest.raises(Exhausted):
            await c.get(STATUS)
        state = read(q)
        assert [e.route for e in state.events] == [
            "eu/history",
            "eu/status",
            "na/history",
        ]
        assert "private" not in state.model_dump_json()
        assert '"second"' not in state.model_dump_json()
    finally:
        await c.close()


@pytest.mark.asyncio
async def test_missing_ledger_and_unavailable_witness(ledger, acquisition, tmp_path):
    p = Policy.model_validate(policy_data())
    empty = RiotQuota(acquisition.store.engine, tmp_path / "unavailable", p)
    with pytest.raises(Closed):
        await empty.reserve("eu/status")
    q = ledger()
    with pytest.raises(Closed):
        await empty.reserve("eu/status")
    assert not read(q).pending
    with pytest.raises(Closed):
        await RiotHTTPClient(RiotConfig(_env_file=None), "riot", quota=q).get_client()


@pytest.mark.asyncio
async def test_witness_write_failure_rolls_back_but_blocks_dispatch(
    ledger, monkeypatch
):
    q = ledger()
    calls = []

    def broken(fd):
        raise OSError("synthetic")

    c = client(q, lambda req: calls.append(req))
    try:
        with monkeypatch.context() as patch:
            patch.setattr(os, "fsync", broken)
            with pytest.raises(Closed):
                await c.get(STATUS)
        assert read(q).pending is None
        with pytest.raises(Closed):
            await c.get(STATUS)
        assert q.metrics["continuity"] == 1
        assert not calls
    finally:
        await c.close()


@pytest.mark.asyncio
async def test_expired_cooldown_reopens_without_resetting_quota(ledger):
    q = ledger(2)
    ticket = await q.reserve("eu/status")
    await q.finish(ticket, 429, httpx.Headers({"Retry-After": "1"}))
    with pytest.raises(Exhausted):
        await q.reserve("eu/status")
    await asyncio.sleep(1.05)
    ticket = await q.reserve("eu/status")
    await q.finish(ticket, 200, httpx.Headers())
    with pytest.raises(Exhausted) as exc:
        await q.reserve("eu/status")
    assert exc.value.reason == "exhausted"
