"""T11-C: only isolated schemas, opaque application IDs and simulated HTTP."""

import httpx
import pytest
from backend.providers.riot.client import RiotHTTPClient
from backend.providers.riot.config import RiotConfig
from backend.providers.riot.exceptions import RiotError
from tests.test_persistence import storage_database as storage_database

STATUS = "/val/status/v1/platform-data"


@pytest.mark.asyncio
async def test_no_quota_no_dispatch(monkeypatch):
    calls = []

    async def record(self, request):
        calls.append(request)
        return httpx.Response(200)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", record)
    client = RiotHTTPClient(RiotConfig(_env_file=None, retries=0), "riot")
    try:
        with pytest.raises(RiotError):
            await client.get(STATUS)
    finally:
        await client.close()
    assert not calls


def test_migration_closed_by_default(storage_database):
    from alembic import command
    from sqlalchemy import inspect, text

    config, engine, _ = storage_database
    command.upgrade(config, "20261214_01")
    command.upgrade(config, "head")
    assert "riot_quota" in inspect(engine).get_table_names()
    with engine.connect() as conn:
        assert conn.scalar(text("select count(*) from riot_quota")) == 0
    command.downgrade(config, "20261214_01")
    assert "riot_quota" not in inspect(engine).get_table_names()
    command.upgrade(config, "head")


def test_single_admission_boundary():
    from backend.providers.riot.quota import Policy, State

    policy = Policy.model_validate(policy_data(2))
    state = State(policy=policy)
    for i in range(2):
        ticket = state.reserve("eu/status", i)
        state.finish(ticket, 200, httpx.Headers(), i)
    with pytest.raises(RiotError):
        state.reserve("eu/status", 2)
    assert len(state.events) == 2
    state.reserve("eu/status", 60_000_000)


def policy_data(capacity=2):
    return dict(
        domain="1" * 32,
        revision=1,
        valid_until=4_000_000_000_000_000,
        windows={
            name: [
                dict(seconds=60, capacity=capacity),
                dict(seconds=600, capacity=capacity * 2),
            ]
            for name in ("global", "eu", "eu/val-status", "eu/status")
        },
    )
