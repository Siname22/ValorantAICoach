"""Strict loopback targets and disposable PostgreSQL schemas for integration tests."""

import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def isolated_url(raw, suite, request):
    url = make_url(raw)
    target = (url.port, url.database)
    local = target == (55432, "vac_t11_test") and url.username == "vac_test"
    legacy = (
        target in {(55455, "t05_test"), (55455, "t05_privacy")}
        if suite == "t05"
        else raw == "postgresql+psycopg://t11@127.0.0.1:55456/t11_test"
    )
    if (
        url.drivername != "postgresql+psycopg"
        or url.host != "127.0.0.1"
        or url.query
        or not (
            local
            or legacy
            or (
                suite == "t11"
                and target == (55455, "t11_test")
                and url.username == "coach_test"
            )
        )
    ):
        pytest.fail("Only dedicated PostgreSQL test targets are allowed")
    schema = suite + "_" + uuid.uuid4().hex
    admin = create_engine(url, pool_pre_ping=True)
    request.addfinalizer(admin.dispose)
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))

    def cleanup():
        with admin.begin() as conn:
            conn.execute(text("SET LOCAL lock_timeout = '2s'"))
            conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))

    request.addfinalizer(cleanup)
    return raw + "?options=-csearch_path%3D" + schema


def dedicated_container(raw):
    import os
    import re
    import subprocess

    url = make_url(raw)
    name = os.environ["PG_CONTAINER"]
    local = (
        name == "vac-t11-pg-test"
        and url.port == 55432
        and url.database == "vac_t11_test"
        and url.username == "vac_test"
    )
    ci = (
        os.getenv("GITHUB_ACTIONS") == "true"
        and re.fullmatch("[a-f0-9]{64}", name)
        and url.username == "coach_test"
        and url.database in {"coach_storage_test_control", "t05_test"}
    )
    if url.host != "127.0.0.1" or not (local or ci):
        pytest.fail("Refusing to restart an unrecognized PostgreSQL service")
    ports = subprocess.check_output(
        ["docker", "port", name, "5432/tcp"], text=True, timeout=10
    )
    if not any(line.endswith(f":{url.port}") for line in ports.splitlines()):
        pytest.fail("Wrong PostgreSQL container port")
    return name, url.username
