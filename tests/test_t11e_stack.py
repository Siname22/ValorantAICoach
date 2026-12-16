"""Cross the real dispatch boundary. Only the Riot wire is simulated."""

import asyncio
from contextlib import suppress
from datetime import timedelta

import httpx
import pytest
from backend.app.core.security import create_access_token
from backend.app.storage.player_service import PersistentPlayerService
from backend.main import app
from backend.providers.riot.quota import Closed, Exhausted, Policy, State
from fastapi.testclient import TestClient
from tests import test_t11e as base
from tests.test_riot_quota import policy_data
from tests.test_riot_quota_postgres import read

ledger = base.ledger
acquisition = base.acquisition


@pytest.mark.parametrize(
    "scenario,status,count",
    [
        ("retry", 200, 3),
        ("throttle", 429, 1),
        ("unavailable", 503, 1),
        ("timeout", 503, 1),
        ("expired", 404, 0),
        ("wrong_user", 404, 0),
    ],
)
def test_failure_stack(acquisition, ledger, scenario, status, count):
    f = acquisition
    sent = []

    def wire(req):
        sent.append(read(q).pending.ticket)
        if scenario == "timeout":
            raise httpx.ReadTimeout("synthetic")
        if scenario in ("throttle", "unavailable"):
            return httpx.Response(status, headers={"Retry-After": "60"})
        if len(sent) == 1:
            return httpx.Response(502)
        if "active-shards" in req.url.path:
            return httpx.Response(
                200, json=dict(game="val", activeShard="eu", puuid="synthetic-player")
            )
        return httpx.Response(200, json=dict(puuid="synthetic-player", history=[]))

    q, p = base.full(ledger, wire, retries=int(scenario == "retry"))
    uid = f.user
    if scenario == "expired":
        f.now[0] += timedelta(days=3)
    if scenario == "wrong_user":
        uid = f.store.create_user("other@example.test", "synthetic")["id"]
    headers = {"Authorization": "Bearer " + create_access_token({"sub": uid})}
    with TestClient(app) as c:
        service = PersistentPlayerService(store=f.store, riot_provider=p)
        service.riot_engine.store = f.sync
        app.state.player_service = service
        response = c.post("/data-engine/accounts/link-one/sync", headers=headers)
        assert response.status_code == status, response.text
        assert len(set(sent)) == len(sent) == count == q.metrics["accepted"]
        state = read(q)
        if scenario == "timeout":
            assert state.pending.ticket == sent[0]
            with pytest.raises(Closed):
                asyncio.run(q.reserve("eu/status"))
            # A late, correlated receipt retains both spend and cooldown.
            asyncio.run(q.finish(sent[0], 429, httpx.Headers({"Retry-After": "60"})))
            with pytest.raises(Exhausted):
                asyncio.run(q.reserve("eu/status"))
            state = read(q)
        assert [e.ticket for e in state.events] == sent
        if status in (429, 503):
            assert state.cooldowns["global"] > state.observed


@pytest.mark.asyncio
async def test_consumer_cancel(acquisition, ledger):
    f = acquisition
    started = asyncio.Event()
    release = asyncio.Event()

    async def wire(req):
        started.set()
        await release.wait()
        return httpx.Response(429, headers={"Retry-After": "60"})

    q, p = base.full(ledger, wire)
    path = "/data-engine/accounts/link-one/sync"
    headers = {"Authorization": "Bearer " + create_access_token({"sub": f.user})}
    async with app.router.lifespan_context(app):
        service = PersistentPlayerService(store=f.store, riot_provider=p)
        service.riot_engine.store = f.sync
        app.state.player_service = service
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as c:
            job = asyncio.create_task(c.post(path, headers=headers))
            await asyncio.wait_for(started.wait(), 5)
            job.cancel()
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await job
            for _ in range(50):
                if not read(q).pending:
                    break
                await asyncio.sleep(0.02)
            state = read(q)
            assert not state.pending and len(state.events) == 1
            assert state.cooldowns["global"] > state.observed
            assert not base.rows(f)


@pytest.mark.parametrize("value", ["Fri, 02 Jan 1970 00:00:00 GMT", "99999999999"])
def test_date(value):
    s = State(policy=Policy.model_validate(policy_data()))
    s.finish(s.reserve("eu/status", 0), 429, httpx.Headers({"Retry-After": value}), 0)
    assert s.cooldowns["global"] == (86400000000 if value.startswith("Fri") else None)


@pytest.mark.asyncio
async def test_unusable_detail_recovers(acquisition):
    f = acquisition
    broken = base.detail("m1")
    broken["players"] = []
    f.provider.get_match.side_effect = [
        broken,
        base.detail("m2"),
        broken,
        base.detail("m1"),
    ]
    for _ in range(2):
        result = await f.engine.sync(f.user, f.account)
        assert result.status == "partial" and result.incomplete == 1
        assert [m.match_id for m in result.matches] == ["m2"]
    assert f.provider.get_match.await_count == 3
    assert (await f.engine.sync(f.user, f.account)).downloaded == 1
    assert (await f.engine.sync(f.user, f.account)).status == "cached"


@pytest.mark.asyncio
@pytest.mark.parametrize("bad", [-1, True, "2", 2.0])
@pytest.mark.parametrize(
    "field", ["kills", "deaths", "assists", "score", "roundsPlayed"]
)
async def test_bad_stats(acquisition, bad, field):
    f = acquisition
    data = base.detail()
    data["players"][0]["stats"][field] = bad
    f.provider.get_match_ids.return_value = ["m1"]
    f.provider.get_match.side_effect = lambda mid: data
    with suppress(base.PlayerServiceError):
        await f.engine.sync(f.user, f.account)
    assert not base.rows(f)


def test_drift(monkeypatch):
    from types import SimpleNamespace

    from backend.providers.riot import quota

    ns = 10**9
    monkeypatch.setattr(quota, "_BOOT", 100 * ns)
    for step in (0, 1, 2, 3, 4):
        local = (100 + step) * ns + step * 300_000_000
        monkeypatch.setattr(
            quota,
            "time",
            SimpleNamespace(
                time_ns=lambda local=local: local,
                monotonic_ns=lambda step=step: step * ns,
            ),
        )
        db = SimpleNamespace(scalar=lambda sql, local=local: local // 1000)
        if step < 4:
            assert quota.database_time(db, 0) == local // 1000
        else:
            with pytest.raises(Closed) as error:
                quota.database_time(db, 0)
            assert error.value.reason == "clock"


def test_duplicate_headers():
    s = State(policy=Policy.model_validate(policy_data()))
    h = httpx.Headers(
        [
            ("X-App-Rate-Limit", "2:60"),
            ("X-App-Rate-Limit", "4:600"),
            ("X-App-Rate-Limit-Count", "1:60,1:600"),
        ]
    )
    s.finish(s.reserve("eu/status", 0), 200, h, 0)
    assert s.cooldowns == {"eu": None}


@pytest.mark.asyncio
async def test_bound_host(ledger):
    data = policy_data()
    for key in ["na", "na/val-status", "na/status"]:
        data["windows"][key] = data["windows"]["global"]
    q = ledger(data=data)
    sent = []
    c = base.pg.client(q, lambda r: sent.append(r) or httpx.Response(200))
    try:
        with pytest.raises(Closed):
            await (await c.get_client()).get(
                "https://na.api.riotgames.com" + base.STATUS
            )
        with pytest.raises(Closed):
            await (await c.get_client()).get(
                base.STATUS, headers={"Host": "na.api.riotgames.com"}
            )
        assert not sent and not q.metrics["accepted"]
    finally:
        await c.close()


def test_migration_with_live_spend(acquisition, ledger):
    from pathlib import Path

    from alembic import command
    from alembic.config import Config

    f = acquisition
    q = ledger()
    asyncio.run(f.engine.sync(f.user, f.account))
    ticket = asyncio.run(q.reserve("eu/status"))
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "database/migrations"))
    command.downgrade(config, "20261215_01")
    command.upgrade(config, "head")
    command.upgrade(config, "head")
    assert len(f.sync.list_matches(f.sync.grant(f.user, f.account), 5).matches) == 2
    assert read(q).pending.ticket == ticket
    asyncio.run(q.finish(ticket, 200, httpx.Headers()))
    assert len(read(q).events) == 1


@pytest.mark.asyncio
async def test_cancel_before_dispatch(ledger):
    q = ledger()
    calls = []
    c = base.pg.client(q, lambda r: calls.append(r))
    try:
        async with q.queue:
            job = asyncio.create_task(c.get(base.STATUS))
            await asyncio.sleep(0.01)
            job.cancel()
            with pytest.raises(asyncio.CancelledError):
                await job
        await asyncio.sleep(0.02)
        assert not calls and not read(q).pending and not read(q).events
    finally:
        await c.close()


@pytest.mark.asyncio
async def test_t11f_uncertain_admin_recovery(ledger, monkeypatch):
    from backend.providers.riot import quota

    q = ledger(3)
    now = [100 * quota.SECOND]
    monkeypatch.setattr(quota, "database_time", lambda conn, observed: now[0])
    first = await q.reserve("eu/status")
    await q.finish(first, 200, httpx.Headers())

    def timeout(req):
        raise httpx.ReadTimeout("synthetic")

    c = base.pg.client(q, timeout)
    try:
        with pytest.raises(base.pg.ProviderTimeout):
            await c.get(base.STATUS)
    finally:
        await c.close()
    snapshot = read(q)
    ticket = snapshot.pending.ticket
    other = quota.RiotQuota(q.engine, q.witness, q.policy)
    with pytest.raises(Closed):
        await other.reconcile_uncertain(ticket, snapshot.generation)
    now[0] += 60 * quota.SECOND
    with pytest.raises(Closed):
        await other.reconcile_uncertain(ticket, "0" * 32)
    assert read(q).digest() == snapshot.digest()
    await other.reconcile_uncertain(ticket, snapshot.generation)
    state = read(q)
    assert not state.pending
    assert [e.ticket for e in state.events] == [first, ticket]
    assert state.events[-1].uncertain
    assert q.witness.read_bytes() == state.digest()
    with pytest.raises(Closed):
        await q.reconcile_uncertain(ticket, snapshot.generation)
    with pytest.raises(Closed):
        await q.finish(ticket, 200, httpx.Headers())
    now[0] += 600 * quota.SECOND - 1
    with pytest.raises(Exhausted):
        await q.reserve("eu/status")
    now[0] += 1
    await other.finish(await other.reserve("eu/status"), 200, httpx.Headers())
    assert len(read(q).events) == 1


@pytest.mark.parametrize("label", ["App", "Method"])
def test_t11f_increase_never_raises_local_budget(label):
    from backend.providers.riot.quota import SECOND

    s = State(policy=Policy.model_validate(policy_data(3)))
    name = f"X-{label}-Rate-Limit"
    for t, n in [(0, 2), (SECOND, 3)]:
        h = httpx.Headers({name: "9:60,18:600", name + "-Count": f"{n}:60,{n}:600"})
        s.finish(s.reserve("eu/status", t), 200, h, t)
        s = State.model_validate_json(s.model_dump_json())
    with pytest.raises(Exhausted):
        s.reserve("eu/status", 2 * SECOND)
    assert s.policy.windows["eu"][0].capacity == 3


def test_t11f_slow_clock_slew(monkeypatch):
    from types import SimpleNamespace

    from backend.providers.riot import quota

    ns = 10**9
    monkeypatch.setattr(quota, "_BOOT", 100 * ns)
    monkeypatch.setattr(quota, "_LAST_MONO", 0, raising=False)
    clock = SimpleNamespace()
    monkeypatch.setattr(quota, "time", clock)
    observed = 0
    for i in range(6):
        mono = i * 1000 * ns
        wall = 100 * ns + mono + i * 300_000_000
        clock.time_ns = lambda wall=wall: wall
        clock.monotonic_ns = lambda mono=mono: mono
        db = SimpleNamespace(scalar=lambda sql, wall=wall: wall // 1000)
        observed = quota.database_time(db, observed)
    with pytest.raises(Closed):
        quota.database_time(db, observed + 1)


@pytest.mark.asyncio
async def test_t11f_deferred_partial(acquisition):
    f = acquisition
    broken = base.detail("m1")
    broken["players"] = []
    f.provider.get_match.side_effect = lambda mid: (
        broken if mid == "m1" else base.detail(mid)
    )
    for _ in range(3):
        assert (await f.engine.sync(f.user, f.account)).status == "partial"
    calls = f.provider.get_match_ids.await_count
    hot = await f.engine.sync(f.user, f.account)
    assert hot.status == "partial" and hot.incomplete == 1
    assert hot.downloaded == 0 and hot.last_synced_at is None
    assert f.provider.get_match_ids.await_count == calls
    assert [m.match_id for m in hot.matches] == ["m2"]
    f.now[0] += timedelta(seconds=61)
    assert (await f.engine.sync(f.user, f.account)).downloaded == 0
    assert f.provider.get_match.await_count == 4
    f.now[0] += timedelta(minutes=15)
    f.provider.get_match.side_effect = lambda mid: base.detail(mid)
    recovered = await f.engine.sync(f.user, f.account)
    assert recovered.status == "synced" and recovered.downloaded == 1
    assert (await f.engine.sync(f.user, f.account)).status == "cached"
    await f.engine.revoke(f.user, f.account)
    assert not base.rows(f)


@pytest.mark.parametrize(
    "value,expected",
    [("1e308", None), ("2147483648", None), ("2147483647.5", None), ("2", 2)],
)
def test_t11f_http_retry_after(acquisition, ledger, value, expected):
    f = acquisition
    q, p = base.full(
        ledger, lambda req: httpx.Response(429, headers={"Retry-After": value})
    )
    headers = {"Authorization": "Bearer " + create_access_token({"sub": f.user})}
    with TestClient(app) as c:
        service = PersistentPlayerService(store=f.store, riot_provider=p)
        service.riot_engine.store = f.sync
        app.state.player_service = service
        response = c.post("/data-engine/accounts/link-one/sync", headers=headers)
        assert response.status_code == 429
        assert response.headers.get("Retry-After") == (
            str(expected) if expected else None
        )
        assert response.json().get("retry_after") == expected
        assert ("retry_after" in response.json()) == (expected is not None)
        assert len(read(q).events) == 1 and q.metrics["accepted"] == 1
        with pytest.raises(Exhausted):
            asyncio.run(q.reserve("eu/status"))


def test_t11f_uncertain_cannot_override_longer_hold():
    from backend.providers.riot.quota import SECOND

    s = State(policy=Policy.model_validate(policy_data()))
    ticket = s.reserve("eu/status", 0)
    s.cooldowns["global"] = 1200 * SECOND
    with pytest.raises(Closed):
        s.reconcile_uncertain(ticket, s.generation, SECOND)
    with pytest.raises(Closed):
        s.reconcile_uncertain("0" * 32, s.generation, 60 * SECOND)
    s.reconcile_uncertain(ticket, s.generation, 60 * SECOND)
    assert s.cooldowns["global"] == 1200 * SECOND
    assert s.events[0].at == 60 * SECOND


def test_t11f_raised_limit_stable_and_then_lower():
    from backend.providers.riot.quota import SECOND

    s = State(policy=Policy.model_validate(policy_data(5)))

    def observe(t, limits, count):
        headers = httpx.Headers(
            {
                "X-App-Rate-Limit": limits,
                "X-App-Rate-Limit-Count": f"{count}:60,{count}:600",
            }
        )
        s.finish(s.reserve("eu/status", t), 200, headers, t)

    observe(0, "6:60,10:600", 1)
    with pytest.raises(Exhausted):
        s.reserve("eu/status", SECOND - 1)
    observe(SECOND, "6:60,10:600", 2)
    observe(SECOND + 1, "4:60,10:600", 3)
    with pytest.raises(Exhausted):
        s.reserve("eu/status", 1000 * SECOND)
    assert s.cooldowns["eu"] is None


@pytest.mark.asyncio
async def test_t11f_partial_is_scoped_and_revoked(acquisition):
    from backend.app.domain.models import PlayerNotFoundError
    from backend.app.storage.models import LinkedAccountRecord
    from sqlalchemy.orm import Session

    f = acquisition
    broken = base.detail("m1")
    broken["players"][0]["stats"] = {}
    f.provider.get_match_ids.return_value = ["m1"]
    f.provider.get_match.side_effect = lambda mid: broken
    for _ in range(4):
        result = await f.engine.sync(f.user, f.account)
        assert not result.matches and result.last_synced_at is None
    assert f.provider.get_match.await_count == 3
    assert not (await f.engine.stored(f.user, f.account)).matches
    with Session(f.store.engine) as session:
        assert session.get(LinkedAccountRecord, f.account).last_synced_at is None
    for row in base.rows(f):
        assert f.store.get(row.key) is None
        assert "players" not in row.payload
    with pytest.raises(PlayerNotFoundError):
        await f.engine.sync("another", f.account)
    await f.engine.revoke(f.user, f.account)
    assert not base.rows(f)
    with pytest.raises(PlayerNotFoundError):
        await f.engine.sync(f.user, f.account)


@pytest.mark.asyncio
async def test_t11f_live_match_never_deferred(acquisition):
    f = acquisition
    f.provider.get_match_ids.return_value = ["m1"]
    f.provider.get_match.side_effect = lambda mid: base.detail(mid, completed=False)
    for _ in range(4):
        result = await f.engine.sync(f.user, f.account)
        assert result.incomplete == 1 and result.downloaded == 1
    assert not base.rows(f)
