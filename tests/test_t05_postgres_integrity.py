"""T05 account-deletion contract against the isolated PostgreSQL test database."""

import asyncio
import os
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from backend.app.core.config import get_settings
from backend.app.services.player_service import PlayerService
from backend.app.storage.models import (
    CoachingReportRecord,
    MatchRecord,
    PlayerMatchHistory,
    PlayerRecord,
    PlayerSnapshot,
    UserRecord,
)
from backend.app.storage.player_service import PersistentPlayerService
from backend.app.storage.repository import request_key
from backend.main import app
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session


@pytest.fixture
def postgres_app(monkeypatch, request):
    url = os.environ.get("T05_TEST_DATABASE_URL")
    if not url:
        pytest.skip("T05_TEST_DATABASE_URL is required for isolated PostgreSQL")
    from alembic import command
    from alembic.config import Config
    from tests.isolated_postgres import isolated_url

    url = isolated_url(url, "t05", request)
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("DATABASE_ENABLED", "true")
    monkeypatch.setenv("APP_ENV", "test")
    for provider in ("RIOT", "HENRIK", "TRACKER"):
        monkeypatch.setenv(f"{provider}_ENABLED", "false")
        monkeypatch.setenv(f"{provider}_API_KEY", "")
    get_settings.cache_clear()
    try:
        command.upgrade(Config("alembic.ini"), "head")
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
                "result": "Victory",
                "kills": 10,
                "deaths": 8,
                "assists": 3,
                "agent_name": "Sage",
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


def test_historical_reports_fail_closed_and_owned_v1_survives_unlink(postgres_app):
    client, store = postgres_app
    suffix = uuid.uuid4().hex[:12]
    owner_a, headers_a = _account(client, f"t05-privacy-a-{suffix}@example.test")
    owner_b, headers_b = _account(client, f"t05-privacy-b-{suffix}@example.test")
    name = f"History{suffix}"
    link = client.post(
        "/auth/me/accounts",
        headers=headers_a,
        json={"game_name": name, "tag_line": "T05", "region": "eu"},
    )
    assert link.status_code == 201
    player_id = request_key("identity", {"game_name": name, "tag_line": "T05"})
    report_ids = {}
    for label, version, owner in (
        ("owned-v1", 1, owner_a),
        ("owned-v2", 2, owner_a),
        ("other-v2", 2, owner_b),
        ("historical", 1, None),
    ):
        report_id = str(uuid.uuid4())
        store.save_coaching_report(
            player_id,
            {"schema_version": version, "region": "eu"},
            [],
            report_id=report_id,
            identity={"game_name": name, "tag_line": "T05"},
            owner_user_id=owner,
        )
        report_ids[label] = report_id
    assert (
        client.get(
            f"/players/{name}/T05/reports/{report_ids['historical']}?region=eu",
            headers=headers_a,
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/players/{name}/T05/reports/{report_ids['other-v2']}?region=eu",
            headers=headers_a,
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/players/{name}/T05/reports/{report_ids['historical']}?region=eu",
            headers=headers_b,
        ).status_code
        == 404
    )
    listed = client.get(f"/players/{name}/T05/reports?region=eu", headers=headers_a)
    assert {item["id"] for item in listed.json()["reports"]} == {
        report_ids["owned-v1"],
        report_ids["owned-v2"],
    }
    progression = client.get(f"/players/{name}/T05/progression", headers=headers_a)
    assert progression.status_code == 200
    assert progression.json()["total_reports_generated"] == 2
    assert (
        client.delete(
            f"/auth/me/accounts/{link.json()['id']}", headers=headers_a
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/players/{name}/T05/reports/{report_ids['owned-v1']}?region=eu",
            headers=headers_a,
        ).status_code
        == 200
    )


def test_match_detail_requires_active_link_and_known_history(postgres_app):
    client, store = postgres_app
    suffix = uuid.uuid4().hex[:12]
    _, headers_a = _account(client, f"t05-detail-a-{suffix}@example.test")
    _, headers_b = _account(client, f"t05-detail-b-{suffix}@example.test")
    name = f"Details{suffix}"
    link = client.post(
        "/auth/me/accounts",
        headers=headers_a,
        json={"game_name": name, "tag_line": "T05", "region": "eu"},
    )
    assert link.status_code == 201
    match_id = f"t05-detail-{suffix}"
    store.put(
        request_key(
            "matches",
            {
                "game_name": name,
                "tag_line": "T05",
                "region": "eu",
                "region_validation_version": 2,
                "limit": 10,
                "puuid": None,
            },
        ),
        "matches",
        {"game_name": name, "tag_line": "T05", "region": "eu"},
        [
            {
                "provider": "riot",
                "match_id": match_id,
                "map_name": "Ascent",
                "mode": "Competitive",
                "timestamp": 1_700_000_000_000,
                "result": "Victory",
                "kills": 10,
                "deaths": 8,
                "assists": 3,
                "agent_name": "Sage",
            }
        ],
        ["synthetic"],
    )
    store.put(
        request_key("match_detail", {"match_id": match_id}),
        "match_detail",
        {"match_id": match_id},
        {"matchInfo": {"matchId": match_id}},
        ["synthetic"],
    )
    assert client.get(f"/players/{name}/T05/matches?region=eu").status_code == 401
    assert client.get(f"/matches/{match_id}").status_code == 401
    assert client.get(f"/matches/{match_id}", headers=headers_b).status_code == 404
    assert client.get(f"/matches/{match_id}", headers=headers_a).status_code == 404
    b_link = client.post(
        "/auth/me/accounts",
        headers=headers_b,
        json={"game_name": name, "tag_line": "T05", "region": "eu"},
    )
    assert b_link.status_code == 201
    assert client.get(f"/matches/{match_id}", headers=headers_b).status_code == 404
    assert (
        client.delete(
            f"/auth/me/accounts/{link.json()['id']}", headers=headers_a
        ).status_code
        == 200
    )
    assert client.get(f"/matches/{match_id}", headers=headers_a).status_code == 404
    assert (
        client.get(
            f"/players/{name}/T05/matches?region=eu", headers=headers_a
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/players/{name}/T05/matches?region=eu", headers=headers_b
        ).status_code
        == 503
    )
    assert (
        client.get(f"/matches/{match_id}/timeline", headers=headers_a).status_code
        == 404
    )
    assert client.get(f"/matches/{match_id}", headers=headers_b).status_code == 404
    with patch.object(
        app.state.player_service, "get_recent_matches", new_callable=AsyncMock
    ) as fetch:
        fetch.return_value = []
        assert (
            client.post(f"/players/{name}/T05/sync", headers=headers_a).status_code
            == 404
        )
        fetch.assert_not_awaited()
    assert (
        client.post(
            f"/players/{name}/T05/reports?region=eu", headers=headers_a
        ).status_code
        == 404
    )
    orphan_id = f"t05-orphan-{suffix}"
    store.put(
        request_key("match_detail", {"match_id": orphan_id}),
        "match_detail",
        {"match_id": orphan_id},
        {"matchInfo": {"matchId": orphan_id}},
        ["synthetic"],
    )
    assert client.get(f"/matches/{orphan_id}", headers=headers_b).status_code == 404


def test_persistent_report_generation_rejects_missing_owner(postgres_app):
    client, store = postgres_app

    service = PersistentPlayerService(store=store)
    with pytest.raises(ValueError, match="owner"):
        asyncio.run(service.generate_coaching_report("Synthetic", "T05"))
    suffix = uuid.uuid4().hex[:12]
    owner, headers = _account(client, f"t05-new-report-{suffix}@example.test")
    name = f"Owned{suffix}"
    assert (
        client.post(
            "/auth/me/accounts",
            headers=headers,
            json={"game_name": name, "tag_line": "T05", "region": "eu"},
        ).status_code
        == 201
    )
    with patch.object(
        PlayerService,
        "generate_coaching_report",
        new=AsyncMock(
            return_value={
                "schema_version": 2,
                "region": "eu",
                "grounded_priorities": [],
            }
        ),
    ):
        generated = client.post(
            f"/players/{name}/T05/reports?region=eu", headers=headers
        )
    assert generated.status_code == 200, generated.text
    with Session(store.engine) as session:
        record = session.get(CoachingReportRecord, generated.json()["id"])
        assert record is not None
        assert record.owner_user_id == owner


def test_player_data_surfaces_require_active_link(postgres_app):
    """VAC-ANTIGRAVITY-CONTINUITY-001: match-derived routes need an active link."""
    from backend.app.services.player_service import PlayerServiceUnavailableError

    client, _store = postgres_app
    suffix = uuid.uuid4().hex[:12]
    _, headers_a = _account(client, f"t05-surface-a-{suffix}@example.test")
    _, headers_b = _account(client, f"t05-surface-b-{suffix}@example.test")
    name = f"Surface{suffix}"
    link = client.post(
        "/auth/me/accounts",
        headers=headers_a,
        json={"game_name": name, "tag_line": "T05", "region": "eu"},
    )
    assert link.status_code == 201
    service = app.state.player_service
    routes = {
        "get_stats_overview": f"/players/{name}/T05/stats",
        "get_player_overview": f"/players/{name}/T05/overview?region=eu",
        "get_player_timeline_analytics": (
            f"/players/{name}/T05/timeline-analytics?region=eu"
        ),
    }
    offline = PlayerServiceUnavailableError("synthetic offline provider")
    for method, url in routes.items():
        with patch.object(service, method, new=AsyncMock(side_effect=offline)) as fetch:
            assert client.get(url).status_code == 401, url
            assert client.get(url, headers=headers_b).status_code == 404, url
            fetch.assert_not_awaited()
            assert client.get(url, headers=headers_a).status_code == 503, url
            fetch.assert_awaited_once()

    chat_body = {
        "message": "Synthetic question",
        "player": {"game_name": name, "tag_line": "T05", "region": "eu"},
    }
    with (
        patch.object(
            service, "get_complete_player_profile", new=AsyncMock(side_effect=offline)
        ) as profile,
        patch.object(service, "get_recent_matches", new=AsyncMock()) as recent,
    ):
        assert (
            client.post("/coach/chat", headers=headers_b, json=chat_body).status_code
            == 404
        )
        profile.assert_not_awaited()
        recent.assert_not_awaited()
        assert (
            client.post("/coach/chat", headers=headers_a, json=chat_body).status_code
            == 503
        )
        profile.assert_awaited_once()

    with patch.object(
        service, "get_recent_matches", new=AsyncMock(return_value=[])
    ) as recent:
        linked = client.get(f"/players/{name}/T05/progression", headers=headers_a)
        assert linked.status_code == 200, linked.text
        recent.assert_awaited_once()
        recent.reset_mock()
        assert (
            client.delete(
                f"/auth/me/accounts/{link.json()['id']}", headers=headers_a
            ).status_code
            == 200
        )
        unlinked = client.get(
            f"/players/{name}/T05/progression?region=eu", headers=headers_a
        )
        assert unlinked.status_code == 200, unlinked.text
        recent.assert_not_awaited()
        for url in routes.values():
            assert client.get(url, headers=headers_a).status_code == 404, url
