"""Run explicitly with pytest. Same measurements on both revisions."""

import asyncio
import json
import os
from collections import Counter
from datetime import timedelta
from pathlib import Path
from time import perf_counter_ns

import pytest
from backend.app.storage.models import LinkedAccountRecord, PlayerSnapshot
from sqlalchemy import delete, event
from sqlalchemy.orm import Session
from tests import test_data_engine as fixtures

acquisition = fixtures.acquisition


@pytest.mark.asyncio
@pytest.mark.parametrize("size", [5, 10, 20])
async def test_sql_profile(acquisition, size):
    f = acquisition
    assert f.store.engine.dialect.name == "postgresql"
    output = Path(os.environ["T11_SQL_OUTPUT"])
    assert output.is_absolute()
    peer = f.store.create_user("peer@example.test", "synthetic")["id"]
    with Session(f.store.engine) as session, session.begin():
        session.add(
            LinkedAccountRecord(
                id="peer",
                user_id=peer,
                game_name="Other",
                tag_line="TEST",
                puuid="synthetic-player",
                region="eu",
                linked_at=f.now[0],
                riot_consent_id="other",
                riot_consent_puuid="synthetic-player",
                riot_consent_expires_at=f.now[0] + timedelta(days=2),
            )
        )
    stats = Counter()
    p = f.provider
    calls = []

    def timed(name, fn):
        async def run(*args, **kwargs):
            start = perf_counter_ns()
            try:
                calls.append((name, args[0]))
                return await fn(*args, **kwargs)
            finally:
                stats["provider_ns"] += perf_counter_ns() - start

        return run

    for name in ("get_active_shard", "get_match_ids", "get_match"):
        setattr(p, name, timed(name, getattr(p, name)))

    def begin(conn):
        stats["tx"] += 1

    def before(conn, cursor, statement, parameters, context, many):
        context.t11_start = perf_counter_ns()

    def after(conn, cursor, statement, parameters, context, many):
        stats["sql_ns"] += perf_counter_ns() - context.t11_start
        stats["sql"] += 1
        stats[statement.split()[0]] += 1
        stats["locks"] += int("FOR UPDATE" in statement.upper())

    def error(ctx):
        stats["errors"] += 1
        stats["lock_errors"] += int(
            getattr(ctx.original_exception, "sqlstate", None) in ("55P03", "40P01")
        )

    hooks = [
        ("begin", begin),
        ("before_cursor_execute", before),
        ("after_cursor_execute", after),
        ("handle_error", error),
    ]
    for name, fn in hooks:
        event.listen(f.store.engine, name, fn)
    ids = [f"m{i}" for i in range(size)]
    original = fixtures.provider(ids).get_match_ids
    p.get_match_ids = timed("get_match_ids", original)
    owners = [(f.user, f.account), (peer, "peer")]

    async def measure(rep, label, expected, n=1):
        stats.clear()
        calls.clear()
        start = perf_counter_ns()
        results = await asyncio.gather(
            *(f.engine.sync(*owner, limit=size) for owner in owners[:n])
        )
        elapsed = perf_counter_ns() - start
        assert all(
            [m.match_id for m in r.matches] == original.return_value for r in results
        )
        hits = sum(r.reused for r in results)
        misses = sum(r.downloaded for r in results)
        assert hits + misses == n * size
        assert len(calls) == expected
        record = dict(
            size=size,
            scenario=label,
            rep=rep,
            ns=elapsed,
            calls=len(calls),
            duplicates=len(calls) - len(set(calls)),
            hits=hits,
            misses=misses,
            **stats,
        )
        assert not record["duplicates"] and not stats["errors"]
        if rep >= 0:
            with output.open("a", encoding="utf-8") as file:
                file.write(json.dumps(record) + "\n")

    try:
        for rep in range(-2, 20):
            with f.store.engine.begin() as conn:
                conn.execute(
                    delete(PlayerSnapshot).where(
                        PlayerSnapshot.operation == "riot_acquisition"
                    )
                )
            original.return_value = ids
            await measure(rep, "cold", size + 2)
            await measure(rep, "hot", 0)
            await f.engine.sync(peer, "peer", limit=size)
            await measure(rep, "two_hot", 0, 2)
            if size == 20:
                for k in (0, 1, 3, 5):
                    f.now[0] += timedelta(seconds=61)
                    original.return_value = [
                        f"new{k}-{i}" for i in range(k)
                    ] + original.return_value[: size - k]
                    await measure(rep, f"new_{k}", 2 + k)
    finally:
        for name, fn in hooks:
            event.remove(f.store.engine, name, fn)


@pytest.mark.asyncio
async def test_batch_plan(acquisition):
    """Explain the actual bound SELECTs separately from latency samples."""
    from sqlalchemy import text

    f = acquisition
    assert f.store.engine.dialect.name == "postgresql"
    f.provider.get_match_ids.return_value = [f"m{i}" for i in range(20)]
    await f.engine.sync(f.user, f.account)
    with f.store.engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO player_snapshots
                (key, operation, payload, providers, observed_at, expires_at)
            SELECT md5(i::text), 'legacy', '{}', '[]', now(), now()+interval '1 day'
            FROM generate_series(1,5000) AS i
        """))
        conn.execute(text("ANALYZE player_snapshots"))

    plans = []

    def capture(conn, cursor, statement, parameters, context, many):
        if (
            not statement.startswith("SELECT")
            or "FROM player_snapshots" not in statement
        ):
            return
        # The statement is SQLAlchemy compiler output. Keep all values bound.
        cursor.execute(
            "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + statement, parameters
        )
        plan = cursor.fetchone()[0][0]["Plan"]
        plans.append((plan["Node Type"], plan.get("Index Name"), plan["Actual Rows"]))

    event.listen(f.store.engine, "before_cursor_execute", capture)
    try:
        assert (await f.engine.sync(f.user, f.account)).reused == 20
    finally:
        event.remove(f.store.engine, "before_cursor_execute", capture)
    assert [plan[2] for plan in plans] == [1, 20]
    print("Snapshot plans", plans)
