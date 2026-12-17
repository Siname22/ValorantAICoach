import asyncio
import multiprocessing
import time
from datetime import timedelta

import httpx
import pytest
from backend.app.core.security import create_access_token
from backend.app.domain.models import PlayerServiceError
from backend.app.storage.player_service import PersistentPlayerService
from backend.main import app
from backend.providers.riot.config import RiotConfig
from backend.providers.riot.provider import RiotProvider
from backend.providers.riot.quota import (
    Closed,
    Exhausted,
    Policy,
    RiotQuota,
    State,
    classify,
)
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from tests import test_riot_quota_postgres as pg
from tests.test_data_engine import detail, rows
from tests.test_riot_quota import STATUS, policy_data

ledger = pg.ledger
acquisition = pg.acquisition


@pytest.mark.parametrize(
    "base",
    [
        "http://eu.api.riotgames.com",
        "https://na.api.riotgames.com",
        "https://eu.api.riotgames.com:443",
        "https://x@eu.api.riotgames.com",
        "https://eu.api.riotgames.com/?x",
        "https://eu.api.riotgames.com/#foo",
    ],
)
def test_base(base):
    with pytest.raises(ValueError):
        RiotConfig(_env_file=None, base_url=base)


@pytest.mark.parametrize("tail", ["?x", "#frag", "%2fother", "%252fother", "%00"])
def test_path(tail):
    with pytest.raises(Closed):
        classify(
            httpx.Request(
                "GET", "https://eu.api.riotgames.com/val/match/v1/matches/a" + tail
            )
        )


def test_counter():
    s = State(policy=Policy.model_validate(policy_data(4)))
    t = s.reserve("eu/status", 0)
    s.finish(
        t,
        200,
        httpx.Headers(
            {"X-App-Rate-Limit": "4:60,8:600", "X-App-Rate-Limit-Count": "2:60,2:600"}
        ),
        1,
    )
    for i in [2, 3]:
        s.finish(s.reserve("eu/status", i), 200, httpx.Headers(), i)
    with pytest.raises(Exhausted):
        s.reserve("eu/status", 4)


@pytest.mark.asyncio
async def test_no_global(acquisition):
    f = acquisition
    await f.engine.sync(f.user, f.account)
    assert all(f.store.get(r.key) is None for r in rows(f))


def test_no_delete(acquisition):
    f = acquisition
    queries = []
    event.listen(
        f.store.engine,
        "before_cursor_execute",
        lambda c, cur, s, *args: queries.append(s),
    )
    with pytest.raises(PlayerServiceError):
        f.sync.grant(f.user, "missing")
    assert not any("DELETE" in s for s in queries)


@pytest.mark.asyncio
@pytest.mark.parametrize("phase", ["reserve", "wire", "finish"])
async def test_cancel(ledger, phase, monkeypatch):
    q = ledger()
    ready = asyncio.Event()
    release = asyncio.Event()

    async def pause():
        ready.set()
        await release.wait()

    async def wire(request):
        if phase == "wire":
            await pause()
        return httpx.Response(200)

    if phase != "wire":
        original = getattr(q, phase)

        async def hook(*args):
            if phase == "finish":
                await pause()
            result = await original(*args)
            if phase == "reserve":
                await pause()
            return result

        monkeypatch.setattr(q, phase, hook)
    c = pg.client(q, wire)
    try:
        job = asyncio.create_task(c.get(STATUS))
        await asyncio.wait_for(ready.wait(), 3)
        job.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await job
        for _ in range(50):
            if not pg.read(q).pending:
                break
            await asyncio.sleep(0.02)
        assert not pg.read(q).pending
        assert len(pg.read(q).events) == int(phase != "reserve")
        await c.get(STATUS)
    finally:
        await c.close()


def contender(url, witness, data, barrier, delay, count):
    q = RiotQuota(create_engine(url), witness, Policy.model_validate(data))

    async def wire(req):
        await asyncio.sleep(delay)
        return httpx.Response(200)

    async def run():
        c = pg.client(q, wire)
        barrier.wait(30)
        try:
            for _ in range(count):
                await c.get(STATUS)
        finally:
            await c.close()

    asyncio.run(run())


@pytest.mark.parametrize("workers,delay", [(2, 0.2), (4, 0.4)])
def test_parallel(acquisition, ledger, workers, delay):
    q = ledger(10)
    ctx = multiprocessing.get_context("spawn")
    b = ctx.Barrier(workers)
    group = [
        ctx.Process(
            target=contender,
            args=(
                acquisition.url,
                q.witness,
                q.policy.model_dump(),
                b,
                delay,
                len(range(i, 10, workers)),
            ),
        )
        for i in range(workers)
    ]
    for p in group:
        p.start()
    for p in group:
        p.join(45)
        if p.is_alive():
            p.terminate()
            p.join()
    assert [p.exitcode for p in group] == [0] * workers
    assert len({e.ticket for e in pg.read(q).events}) == 10
    with pytest.raises(Exhausted):
        asyncio.run(q.reserve("eu/status"))


def full(ledger, handler, retries=0):
    data = policy_data(30)
    for name in (
        "europe",
        "europe/account-v1",
        "europe/shard",
        "europe/account",
        "eu/val-match",
        "eu/history",
        "eu/detail",
    ):
        data["windows"][name] = data["windows"]["global"]
    q = ledger(data=data)
    provider = RiotProvider(
        RiotConfig(
            _env_file=None, api_key="synthetic", retries=retries, backoff_factor=0.01
        ),
        quota=q,
        transport=httpx.MockTransport(handler),
    )
    return q, provider


def test_stack(acquisition, ledger):
    f = acquisition
    sends = []
    ids = ["m1", "m2"]

    def wire(req):
        sends.append(pg.read(q).pending.ticket)
        path = req.url.path
        if "active-shards" in path:
            body = dict(game="val", activeShard="eu", puuid="synthetic-player")
        elif "matchlists" in path:
            body = dict(
                puuid="synthetic-player", history=[dict(matchId=m) for m in ids]
            )
        else:
            body = detail(path.split("/")[-1])
        return httpx.Response(200, json=body)

    q, p = full(ledger, wire)
    headers = {"Authorization": "Bearer " + create_access_token({"sub": f.user})}
    path = "/data-engine/accounts/link-one"
    with TestClient(app) as c:
        service = PersistentPlayerService(store=f.store, riot_provider=p)
        service.riot_engine.store = f.sync
        app.state.player_service = service
        c.get("/health")
        assert not sends
        assert (
            c.get(
                "/data-engine/accounts/" + "a" * 37 + "/matches", headers=headers
            ).status_code
            == 422
        )
        for expected in [4, 4, 7]:
            if expected == 7:
                f.now[0] += timedelta(seconds=61)
                ids.insert(0, "new")
            r = c.post(path + "/sync?limit=2", headers=headers)
            assert r.status_code == 200, r.text
            assert len(sends) == expected
        assert c.delete(path + "/consent", headers=headers).status_code == 204
        assert c.post(path + "/sync", headers=headers).status_code == 404
        assert sends == [e.ticket for e in pg.read(q).events]
        assert not rows(f)


@pytest.mark.asyncio
async def test_page(acquisition):
    import tracemalloc

    from backend.app.storage.models import PlayerSnapshot
    from sqlalchemy.orm import Session

    f = acquisition
    g = f.sync.grant(f.user, f.account)
    await f.engine.sync(f.user, f.account)
    template = next(r.payload["match"] for r in rows(f) if "match" in r.payload)
    with Session(f.store.engine) as s, s.begin():
        for i in range(500):
            mid = f"added-{i}"
            match = dict(template, match_id=mid, timestamp=1800000000000 + i)
            row = PlayerSnapshot(
                key=f.sync.key(g, mid),
                operation="riot_acquisition",
                linked_account_id=f.account,
                providers=["riot"],
                observed_at=f.now[0],
                expires_at=f.now[0] + timedelta(days=1),
                payload={"match": match},
            )
            if hasattr(row, "match_timestamp"):
                row.match_timestamp = match["timestamp"]
            if i >= 497:
                row.providers = []
            s.add(row)
    loaded = []
    queries = []

    def record(target, context):
        loaded.append(target.key)

    event.listen(PlayerSnapshot, "load", record)
    event.listen(
        f.store.engine,
        "before_cursor_execute",
        lambda c, cur, s, *args: queries.append(s),
    )
    try:
        tracemalloc.start()
        start = time.perf_counter()
        page = f.sync.list_matches(g, 5)
        print(
            "PAGE",
            len(loaded),
            len(queries),
            time.perf_counter() - start,
            tracemalloc.get_traced_memory()[1],
        )
    finally:
        tracemalloc.stop()
        event.remove(PlayerSnapshot, "load", record)
    assert list(page.matches) == [f"added-{i}" for i in range(496, 491, -1)]
    assert len(loaded) <= 10


def test_prune_volume(ledger, acquisition):
    from sqlalchemy import text

    f = acquisition
    with f.store.engine.begin() as c:
        c.execute(text("""INSERT INTO player_snapshots
        (key,operation,linked_account_id,providers,payload,observed_at,expires_at)
        SELECT md5(i::text),'riot_acquisition','link-one','[]','{}',
        now(),now()-interval '1 day'
        FROM generate_series(1,50000) AS i"""))
    with pytest.raises(PlayerServiceError):
        f.sync.grant(f.user, "missing")
    with f.store.engine.connect() as c:
        assert c.scalar(text("select count(*) from player_snapshots")) == 50000
    assert f.store.prune_expired_snapshots() == 500
    assert not f.sync.list_matches(f.sync.grant(f.user, f.account), 5).matches


@pytest.mark.asyncio
async def test_expire_incremental(acquisition):
    from backend.app.domain.models import PlayerServiceUnavailableError
    from backend.app.storage.models import PlayerSnapshot
    from sqlalchemy.orm import Session

    f = acquisition
    await f.engine.sync(f.user, f.account)
    g = f.sync.grant(f.user, f.account)
    f.now[0] += timedelta(seconds=61)
    with Session(f.store.engine) as s, s.begin():
        s.get(PlayerSnapshot, f.sync.key(g, "m1")).expires_at = f.now[0] + timedelta(
            seconds=1
        )
    f.provider.get_match_ids.return_value = ["m1", "new"]

    def later(mid):
        f.now[0] += timedelta(seconds=2)
        return detail(mid)

    f.provider.get_match.side_effect = later
    with pytest.raises(PlayerServiceUnavailableError):
        await f.engine.sync(f.user, f.account)
    assert f.provider.get_match.await_count == 3
    assert (await f.engine.sync(f.user, f.account)).downloaded == 1
