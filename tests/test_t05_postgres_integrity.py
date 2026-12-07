"""T05 account-deletion contract against the isolated PostgreSQL test database."""

import os
import uuid

import pytest
from backend.app.core.config import get_settings
from backend.app.storage.models import (
    CoachingReportRecord,
    MatchRecord,
    PlayerMatchHistory,
    PlayerRecord,
    PlayerSnapshot,
    UserRecord,
)
from backend.app.storage.repository import request_key
from backend.main import app
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session


@pytest.fixture
def postgres_app(monkeypatch):
    url = os.environ.get("T05_TEST_DATABASE_URL")
    if not url:
        pytest.skip("T05_TEST_DATABASE_URL is required for isolated PostgreSQL")
    if "127.0.0.1:55455/t05_test" not in url:
        pytest.fail("T05 tests require the dedicated local PostgreSQL database")
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("DATABASE_ENABLED", "true")
    monkeypatch.setenv("APP_ENV", "test")
    for provider in ("RIOT", "HENRIK", "TRACKER"):
        monkeypatch.setenv(f"{provider}_ENABLED", "false")
        monkeypatch.setenv(f"{provider}_API_KEY", "")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            yield client, app.state.player_service.store
    finally:
        get_settings.cache_clear()


def _account(client, email):
    password = "SyntheticPassword123!"
    registered = client.post(
        "/auth/register", json={"email": email, "password": password}
    )
    assert registered.status_code == 201, registered.text
    login = client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return registered.json()["id"], {
        "Authorization": f"Bearer {login.json()['access_token']}"
    }


def test_delete_account_preserves_other_owner_and_shared_matches(postgres_app):
    client, store = postgres_app
    suffix = uuid.uuid4().hex[:12]
    user_a, headers_a = _account(client, f"t05-a-{suffix}@example.test")
    user_b, headers_b = _account(client, f"t05-b-{suffix}@example.test")
    shared = f"Shared{suffix}"
    exclusive = f"OnlyA{suffix}"
    for headers, name in (
        (headers_a, shared),
        (headers_b, shared),
        (headers_a, exclusive),
    ):
        result = client.post(
            "/auth/me/accounts",
            headers=headers,
            json={"game_name": name, "tag_line": "T05", "region": "eu"},
        )
        assert result.status_code == 201, result.text
    player_id = request_key("identity", {"game_name": shared, "tag_line": "T05"})
    exclusive_id = request_key("identity", {"game_name": exclusive, "tag_line": "T05"})
    match_id = f"t05-{suffix}"
    store.put(
        request_key(
            "matches", {"game_name": shared, "tag_line": "T05", "region": "eu"}
        ),
        "matches",
        {"game_name": shared, "tag_line": "T05", "region": "eu"},
        [
            {
                "provider": "riot",
                "match_id": match_id,
                "map_name": "Ascent",
                "mode": "Competitive",
                "timestamp": 1_700_000_000_000,
            }
        ],
        ["synthetic"],
    )
    exclusive_match_id = f"t05-exclusive-{suffix}"
    store.put(
        request_key(
            "matches", {"game_name": exclusive, "tag_line": "T05", "region": "eu"}
        ),
        "matches",
        {"game_name": exclusive, "tag_line": "T05", "region": "eu"},
        [
            {
                "provider": "riot",
                "match_id": exclusive_match_id,
                "map_name": "Haven",
                "mode": "Competitive",
                "timestamp": 1_700_000_000_000,
            }
        ],
        ["synthetic"],
    )
    exclusive_detail_key = request_key("match_detail", {"match_id": exclusive_match_id})
    store.put(
        exclusive_detail_key,
        "match_detail",
        {"match_id": exclusive_match_id},
        {"matchInfo": {"matchId": exclusive_match_id}},
        ["synthetic"],
    )
    store.put(
        request_key(
            "matches", {"game_name": shared, "tag_line": "T05", "region": "eu"}
        ),
        "matches",
        {"game_name": shared, "tag_line": "T05", "region": "eu"},
        [
            {
                "provider": "riot",
                "match_id": match_id,
                "map_name": "Ascent",
                "mode": "Competitive",
                "timestamp": 1_700_000_000_000,
            }
        ],
        ["synthetic"],
    )
    reports = {}
    for owner in (user_a, user_b):
        report_id = str(uuid.uuid4())
        store.save_coaching_report(
            player_id,
            {
                "schema_version": 2,
                "region": "eu",
                "grounded_priorities": [],
                "sample_matches": 1,
            },
            [],
            report_id=report_id,
            identity={"game_name": shared, "tag_line": "T05"},
            owner_user_id=owner,
        )
        reports[owner] = report_id
    exclusive_report = str(uuid.uuid4())
    store.save_coaching_report(
        exclusive_id,
        {"schema_version": 2, "region": "eu", "grounded_priorities": []},
        [],
        report_id=exclusive_report,
        identity={"game_name": exclusive, "tag_line": "T05"},
        owner_user_id=user_a,
    )
    own = client.get(
        f"/players/{shared}/T05/reports/{reports[user_a]}?region=eu", headers=headers_a
    )
    assert own.status_code == 200, own.text
    cross = client.get(
        f"/players/{shared}/T05/reports/{reports[user_a]}?region=eu", headers=headers_b
    )
    assert cross.status_code == 404
    wrong_region = client.get(
        f"/players/{shared}/T05/reports/{reports[user_b]}?region=na", headers=headers_b
    )
    assert wrong_region.status_code == 404
    a_links = client.get("/auth/me/accounts", headers=headers_a).json()
    shared_link = next(item["id"] for item in a_links if item["game_name"] == shared)
    assert (
        client.delete(f"/auth/me/accounts/{shared_link}", headers=headers_a).status_code
        == 200
    )
    assert len(client.get("/auth/me/accounts", headers=headers_b).json()) == 1
    assert client.delete("/auth/me", headers=headers_a).status_code == 200
    assert client.get("/auth/me", headers=headers_a).status_code == 401
    assert client.get("/auth/me", headers=headers_b).status_code == 200
    with Session(store.engine) as session:
        assert session.get(UserRecord, user_a) is None
        assert session.get(UserRecord, user_b) is not None
        assert session.get(CoachingReportRecord, reports[user_a]) is None
        assert session.get(CoachingReportRecord, reports[user_b]) is not None
        assert session.get(CoachingReportRecord, exclusive_report) is None
        assert session.get(PlayerRecord, exclusive_id) is None
        assert session.get(PlayerRecord, player_id) is not None
        assert session.get(MatchRecord, ("riot", match_id)) is not None
        assert session.get(MatchRecord, ("riot", exclusive_match_id)) is None
        assert session.get(PlayerSnapshot, exclusive_detail_key) is None
        assert (
            session.scalar(
                select(PlayerSnapshot).where(PlayerSnapshot.player_id == exclusive_id)
            )
            is None
        )
        assert (
            session.scalar(
                select(PlayerMatchHistory).where(
                    PlayerMatchHistory.match_id == match_id
                )
            )
            is not None
        )


def test_repeated_link_does_not_duplicate_account(postgres_app):
    client, store = postgres_app
    suffix = uuid.uuid4().hex[:12]
    _, headers = _account(client, f"t05-link-{suffix}@example.test")
    payload = {"game_name": f"Repeat{suffix}", "tag_line": "T05", "region": "eu"}
    first = client.post("/auth/me/accounts", headers=headers, json=payload)
    second = client.post("/auth/me/accounts", headers=headers, json=payload)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert len(client.get("/auth/me/accounts", headers=headers).json()) == 1
    profile_key = request_key("profile", payload)
    profile = {**payload, "puuid": f"synthetic-{suffix}", "source": "synthetic"}
    store.put(profile_key, "profile", payload, profile, ["synthetic"])
    store.put(profile_key, "profile", payload, profile, ["synthetic"])
    assert store.get(profile_key) == profile
    assert store.update_account_sync_time(
        payload["game_name"], payload["tag_line"], first.json()["user_id"], "eu"
    )
    assert store.update_account_sync_time(
        payload["game_name"], payload["tag_line"], first.json()["user_id"], "eu"
    )
    with Session(store.engine) as session:
        assert session.get(PlayerSnapshot, profile_key) is not None
        assert (
            session.get(
                PlayerRecord,
                request_key(
                    "identity",
                    {
                        "game_name": payload["game_name"],
                        "tag_line": payload["tag_line"],
                    },
                ),
            )
            is not None
        )


def test_reports_and_progression_survive_backend_lifespan_restart(postgres_app):
    client, store = postgres_app
    suffix = uuid.uuid4().hex[:12]
    owner, headers = _account(client, f"t05-restart-{suffix}@example.test")
    name = f"Restart{suffix}"
    linked = client.post(
        "/auth/me/accounts",
        headers=headers,
        json={"game_name": name, "tag_line": "T05", "region": "eu"},
    )
    assert linked.status_code == 201
    player_id = request_key("identity", {"game_name": name, "tag_line": "T05"})
    report_ids = []
    metric = {
        "kind": "calculated_metric",
        "metric": "kd_ratio",
        "scope": "player_sample",
        "numerator": 4,
        "denominator": 5,
        "value": 0.8,
    }
    for version in (1, 2):
        report_id = str(uuid.uuid4())
        store.save_coaching_report(
            player_id,
            {
                "schema_version": version,
                "region": "eu",
                "grounded_priorities": [],
                "evidence": [metric] if version == 2 else [],
            },
            [metric] if version == 2 else [],
            report_id=report_id,
            identity={"game_name": name, "tag_line": "T05"},
            owner_user_id=owner,
        )
        report_ids.append(report_id)
    old_service = app.state.player_service
    with TestClient(app) as reopened:
        assert app.state.player_service is not old_service
        assert reopened.get("/auth/me", headers=headers).status_code == 200
        for report_id in report_ids:
            response = reopened.get(
                f"/players/{name}/T05/reports/{report_id}?region=eu",
                headers=headers,
            )
            assert response.status_code == 200, response.text
            if response.json()["schema_version"] == 2:
                assert response.json()["payload"]["evidence"] == [metric]
        history = reopened.get(
            f"/players/{name}/T05/reports?region=eu", headers=headers
        )
        assert history.status_code == 200
        assert {item["id"] for item in history.json()["reports"]} == set(report_ids)
        progression = reopened.get(
            f"/players/{name}/T05/progression?region=eu", headers=headers
        )
        # T04 fails closed when the selected region cannot be verified offline.
        assert progression.status_code == 503
        offline_progression = reopened.get(
            f"/players/{name}/T05/progression", headers=headers
        )
        assert offline_progression.status_code == 200, offline_progression.text
        assert offline_progression.json()["total_reports_generated"] == 2
