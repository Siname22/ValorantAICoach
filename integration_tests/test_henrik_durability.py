"""Only UUID-owned PostgreSQL test databases, synthetic transport and CI service."""

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from alembic import command
from backend.app.storage.models import HenrikQuotaRecord
from backend.providers.henrik.client import HenrikHTTPClient
from backend.providers.henrik.config import HenrikConfig
from backend.providers.henrik.durability import (
    SECOND,
    WINDOW,
    DurableQuota,
    QuotaState,
    QuotaUnavailable,
)
from backend.providers.henrik.rate_limit import LocalRateLimitExceeded
from integration_tests.test_postgres_storage import postgres_database  # noqa: F401
from sqlalchemy import create_engine, event, select, update

TABLE = HenrikQuotaRecord.__table__


def read(engine):
    with engine.connect() as conn:
        return QuotaState.model_validate(conn.scalar(select(TABLE.c.state)))


@pytest.fixture
def ledger(postgres_database, tmp_path):  # noqa: F811
    config, engine, _ = postgres_database
    command.upgrade(config, "head")
    path = tmp_path / "independent.sha256"
    initial = QuotaState(
        generation=uuid4().hex,
        rpm=24,
        observed=0,
        credits=6 * WINDOW,
        attempts=[],
        pending=None,
        blocked_until=0,
    )
    with engine.begin() as conn:
        conn.execute(TABLE.insert().values(id=1, state=initial.model_dump()))
    path.write_bytes(initial.digest())
    return DurableQuota(engine, path, 24)


@pytest.mark.asyncio
async def test_empty_migration_never_opens(postgres_database, tmp_path):  # noqa: F811
    config, engine, _ = postgres_database
    command.upgrade(config, "head")
    quota = DurableQuota(engine, tmp_path / "missing", 24)
    with pytest.raises(QuotaUnavailable):
        await quota.reserve()
    assert not quota.witness.exists()


@pytest.mark.asyncio
async def test_parallel_clients_and_committed_probe(ledger):
    other = DurableQuota(ledger.engine, ledger.witness, 24)
    results = await asyncio.gather(
        ledger.reserve(), other.reserve(), return_exceptions=True
    )
    assert sum(isinstance(x, QuotaUnavailable) for x in results) == 1
    ticket = next(x for x in results if isinstance(x, str))
    assert read(ledger.engine).pending == ticket
    await ledger.finish(ticket, 200, {})
    calls = []

    async def probe(request):
        current = read(ledger.engine)
        assert current.pending and current.digest() == ledger.witness.read_bytes()
        calls.append(current.pending)
        return httpx.Response(503 if len(calls) == 1 else 200)

    client = HenrikHTTPClient(
        HenrikConfig(retries=1, backoff_factor=0.01, _env_file=None),
        quota=other,
        transport=httpx.MockTransport(probe),
    )
    try:
        assert (await client.get("/status/eu")).status_code == 200
        assert len(set(calls)) == 2
        assert len(read(ledger.engine).attempts) == 3
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_corruption_and_missing_witness_fail_closed(ledger):
    digest = ledger.witness.read_bytes()
    ledger.witness.rename(ledger.witness.with_suffix(".offline"))
    with pytest.raises(QuotaUnavailable):
        await ledger.reserve()
    ledger.witness.write_bytes(digest)
    with ledger.engine.begin() as conn:
        conn.execute(update(TABLE).values(state={"invalid": True}))
    with pytest.raises(QuotaUnavailable):
        await ledger.reserve()


@pytest.mark.asyncio
async def test_failed_commit_blocks_even_if_old_snapshot_is_intact(ledger):
    def fail(conn):
        raise RuntimeError("interrupted commit")

    event.listen(ledger.engine, "commit", fail, once=True)
    with pytest.raises(QuotaUnavailable):
        await ledger.reserve()
    assert read(ledger.engine).pending is None
    with pytest.raises(QuotaUnavailable):
        await ledger.reserve()


async def crash(stage, path):
    engine = create_engine(os.environ["DATABASE_URL"])
    quota = DurableQuota(engine, path, 24)

    async def respond(request):
        if stage == "inflight":
            os._exit(73)
        return httpx.Response(429, headers={"Retry-After": "7200"})

    if stage == "before":
        event.listen(
            engine,
            "before_cursor_execute",
            lambda *args: os._exit(73) if args[2].startswith("UPDATE") else None,
        )
    if stage == "reserved":
        await quota.reserve()
        os._exit(73)
    if stage == "stored":
        original = quota.finish

        async def stored(ticket, status, headers):
            await original(ticket, status, headers)
            os._exit(73)

        quota.finish = stored
    if stage == "received":

        async def interrupt(ticket, status, headers):
            assert status == 429
            os._exit(73)

        quota.finish = interrupt
    client = HenrikHTTPClient(
        HenrikConfig(_env_file=None),
        quota=quota,
        transport=httpx.MockTransport(respond),
    )
    await client.get("/status/eu")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "stage", ["before", "reserved", "inflight", "received", "stored"]
)
async def test_killed_worker(ledger, stage):
    child = subprocess.run(
        [
            sys.executable,
            "-m",
            "integration_tests.test_henrik_durability",
            stage,
            str(ledger.witness),
        ],
        cwd=Path(__file__).resolve().parents[1],
        timeout=30,
    )
    assert child.returncode == 73
    state = read(ledger.engine)
    if stage == "before":
        assert state.attempts == []
        assert await ledger.reserve()
    elif stage == "stored":
        assert state.pending is None
        assert state.blocked_until - state.observed == 7200 * SECOND
        with pytest.raises(LocalRateLimitExceeded):
            await ledger.reserve()
    else:
        assert state.pending and len(state.attempts) == 1
        with pytest.raises(QuotaUnavailable):
            await ledger.reserve()


@pytest.mark.asyncio
async def test_clean_restart_reopens_only_after_expiry(ledger):
    from backend.providers.henrik.provider import HenrikProvider

    ticket = await ledger.reserve()
    await ledger.finish(ticket, 429, {"Retry-After": "1"})
    state = read(ledger.engine)
    ledger.engine.dispose()
    recovered = DurableQuota(ledger.engine, ledger.witness, 24)
    calls = []

    async def send(request):
        calls.append(read(ledger.engine).pending)
        return httpx.Response(200)

    provider = HenrikProvider(
        HenrikConfig(_env_file=None),
        quota=recovered,
        health_cache_ttl_seconds=0,
        transport=httpx.MockTransport(send),
    )
    try:
        # Even callers holding the raw httpx client pass through the ledger.
        raw = await provider.client.get_client()
        with pytest.raises(LocalRateLimitExceeded):
            await raw.get("/status/eu")
        assert not calls
        # Bucket refills at 24/minute, more slowly than this short cooldown.
        await asyncio.sleep(2.6)
        await provider.health_check()
        assert len(calls) == 1 and calls[0]
        after = read(ledger.engine)
        assert after.pending is None
        assert after.attempts[0] == state.attempts[0]
        assert after.attempts[1] >= state.blocked_until
    finally:
        await provider.close()


@pytest.mark.asyncio
async def test_postgres_outage_restart_and_dump_rollback(ledger):
    # This isolated GitHub job owns the service, never stop a developer's server.
    assert os.environ.get("GITHUB_ACTIONS") == "true"
    container = os.environ["PG_CONTAINER"]
    db = ledger.engine.url.database
    assert db.startswith("coach_storage_test_")

    def docker(*args, data=None):
        return subprocess.run(
            ["docker", *args],
            input=data,
            stdout=subprocess.PIPE,
            check=True,
            timeout=45,
        ).stdout

    def dump():
        return docker(
            "exec",
            container,
            "pg_dump",
            "-U",
            "coach_test",
            "-d",
            db,
            "--table=henrik_quota",
            "--data-only",
            "--inserts",
        )

    def restore(data):
        docker(
            "exec",
            "-i",
            container,
            "psql",
            "-X",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "coach_test",
            "-d",
            db,
            data=b"TRUNCATE henrik_quota;\n" + data,
        )

    old = dump()
    ticket = await ledger.reserve()
    await ledger.finish(ticket, 429, {"Retry-After": "7200"})
    current = read(ledger.engine)
    assert current.blocked_until - current.observed == 7200 * SECOND
    latest = dump()
    ledger.engine.dispose()
    docker("stop", container)
    try:
        with pytest.raises(QuotaUnavailable):
            await ledger.reserve()
    finally:
        docker("start", container)
        for _ in range(30):
            if (
                subprocess.run(
                    [
                        "docker",
                        "exec",
                        container,
                        "pg_isready",
                        "-U",
                        "coach_test",
                        "-d",
                        db,
                    ]
                ).returncode
                == 0
            ):
                break
            time.sleep(1)
    with pytest.raises(LocalRateLimitExceeded) as rejected:
        await ledger.reserve()
    assert rejected.value.retry_after > 7000
    restore(old)
    with pytest.raises(QuotaUnavailable):
        await ledger.reserve()
    restore(latest)
    assert read(ledger.engine) == current
    with pytest.raises(LocalRateLimitExceeded):
        await ledger.reserve()


if __name__ == "__main__":
    asyncio.run(crash(sys.argv[1], Path(sys.argv[2])))
