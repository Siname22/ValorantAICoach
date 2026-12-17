"""Persistence proof while the isolated T05 schema still exists."""

import os
import subprocess
import time
from uuid import uuid4

from backend.app.storage.models import UserRecord
from sqlalchemy import select
from tests.isolated_postgres import dedicated_container
from tests.test_t05_postgres_integrity import _account
from tests.test_t05_postgres_integrity import postgres_app as postgres_app


def test_t05_nonempty_restart(postgres_app):
    client, store = postgres_app
    container, user = dedicated_container(os.environ["T05_TEST_DATABASE_URL"])
    email = f"restart-{uuid4().hex}@example.test"
    uid, _ = _account(client, email)

    def verify():
        with store.engine.connect() as conn:
            assert conn.execute(
                select(UserRecord.id, UserRecord.email).where(UserRecord.id == uid)
            ).one() == (uid, email)

    verify()
    store.engine.dispose()
    subprocess.run(["docker", "restart", container], check=True, timeout=60)
    for _ in range(30):
        if not subprocess.run(
            [
                "docker",
                "exec",
                container,
                "pg_isready",
                "-U",
                user,
                "-d",
                store.engine.url.database,
            ],
            timeout=5,
        ).returncode:
            break
        time.sleep(1)
    verify()
