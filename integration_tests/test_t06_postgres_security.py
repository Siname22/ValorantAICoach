"""Two-user security & privacy checks against isolated PostgreSQL 16."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from alembic import command
from alembic.script import ScriptDirectory
from backend.app.api.vision_router import get_vision_service
from backend.app.schemas.vision_schemas import (
    ScoreboardAnalysisResponse,
    ScoreboardPlayerRow,
)
from backend.app.services.chat_service import ChatService, get_chat_service
from backend.app.services.player_service import PlayerProfile, PlayerRank
from backend.app.services.vision_service import ScoreboardVisionService
from backend.app.storage.models import (
    CoachingReportRecord,
    LinkedAccountRecord,
    MatchRecord,
    PlayerMatchHistory,
    PlayerRecord,
    PlayerSnapshot,
    UserRecord,
)
from backend.app.storage.repository import request_key
from backend.main import app
from fastapi.testclient import TestClient
from integration_tests.test_postgres_storage import (
    postgres_database,  # noqa: F401 - pytest fixture
)
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from tests.test_timeline_service import create_sample_match_detail


def _create_user_and_login(
    client: TestClient, email: str
) -> tuple[str, dict[str, str]]:
    password = "SyntheticPassword123!"
    reg = client.post("/auth/register", json={"email": email, "password": password})
    assert reg.status_code == 201, reg.text
    login = client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return reg.json()["id"], {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_t06_two_user_postgresql_isolation_minimization_unlink_and_delete(
    postgres_database,  # noqa: F811
):
    config, engine, _ = postgres_database
    command.upgrade(config, "head")
    command.upgrade(config, "head")
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == (
            ScriptDirectory.from_config(config).get_current_head()
        )

    try:
        with TestClient(app) as client:
            store = app.state.player_service.store
            service = app.state.player_service
            suffix = uuid.uuid4().hex[:10]

            user_a, headers_a = _create_user_and_login(
                client, f"t06-a-{suffix}@example.test"
            )
            user_b, headers_b = _create_user_and_login(
                client, f"t06-b-{suffix}@example.test"
            )

            shared = f"Shared{suffix}"
            only_a = f"OnlyA{suffix}"
            only_b = f"OnlyB{suffix}"

            link_a_shared = client.post(
                "/auth/me/accounts",
                headers=headers_a,
                json={"game_name": shared, "tag_line": "T06", "region": "eu"},
            )
            link_b_shared = client.post(
                "/auth/me/accounts",
                headers=headers_b,
                json={"game_name": shared, "tag_line": "T06", "region": "eu"},
            )
            link_a_only = client.post(
                "/auth/me/accounts",
                headers=headers_a,
                json={"game_name": only_a, "tag_line": "T06", "region": "eu"},
            )
            link_b_only = client.post(
                "/auth/me/accounts",
                headers=headers_b,
                json={"game_name": only_b, "tag_line": "T06", "region": "eu"},
            )
            for res in (link_a_shared, link_b_shared, link_a_only, link_b_only):
                assert res.status_code == 201, res.text

            shared_id = request_key(
                "identity", {"game_name": shared, "tag_line": "T06"}
            )
            only_a_id = request_key(
                "identity", {"game_name": only_a, "tag_line": "T06"}
            )
            only_b_id = request_key(
                "identity", {"game_name": only_b, "tag_line": "T06"}
            )

            shared_match_id = f"m-shared-{suffix}"
            only_a_match_id = f"m-onlya-{suffix}"
            only_b_match_id = f"m-onlyb-{suffix}"

            for player_name, match_id in (
                (shared, shared_match_id),
                (only_a, only_a_match_id),
                (only_b, only_b_match_id),
            ):
                store.put(
                    request_key(
                        "matches",
                        {"game_name": player_name, "tag_line": "T06", "region": "eu"},
                    ),
                    "matches",
                    {"game_name": player_name, "tag_line": "T06", "region": "eu"},
                    [
                        {
                            "provider": "riot",
                            "match_id": match_id,
                            "map_name": "Ascent",
                            "mode": "Competitive",
                            "timestamp": 1_765_000_000_000,
                            "result": "Victory",
                            "kills": 18,
                            "deaths": 11,
                            "assists": 6,
                            "agent_name": "Sova",
                        }
                    ],
                    ["synthetic"],
                )

            # Store shared match detail with third-party co-players
            raw_detail = create_sample_match_detail()
            raw_detail["matchInfo"]["matchId"] = shared_match_id
            raw_detail["players"][0]["gameName"] = shared
            raw_detail["players"][0]["tagLine"] = "T06"
            raw_detail["players"][1]["gameName"] = "StrangerThirdParty"
            raw_detail["players"][1]["tagLine"] = "999"
            raw_detail["players"][1]["partyId"] = "secret-party-uuid"
            store.put(
                request_key("match_detail", {"match_id": shared_match_id}),
                "match_detail",
                {"match_id": shared_match_id},
                raw_detail,
                ["synthetic"],
            )

            exclusive_detail = create_sample_match_detail()
            exclusive_detail["matchInfo"]["matchId"] = only_a_match_id
            exclusive_detail["players"][0]["gameName"] = only_a
            exclusive_detail["players"][0]["tagLine"] = "T06"
            store.put(
                request_key("match_detail", {"match_id": only_a_match_id}),
                "match_detail",
                {"match_id": only_a_match_id},
                exclusive_detail,
                ["synthetic"],
            )

            # Confirm PostgreSQL stored third-party co-players pseudonymized
            with Session(store.engine) as session:
                stored_shared = session.get(MatchRecord, ("riot", shared_match_id))
                assert stored_shared is not None and stored_shared.detail is not None
                stored_names = {p["gameName"] for p in stored_shared.detail["players"]}
                assert shared in stored_names
                assert "StrangerThirdParty" not in stored_names
                assert all("partyId" not in p for p in stored_shared.detail["players"])

            # Owned reports for A (on shared & exclusive) and B (on shared)
            rep_a_shared = str(uuid.uuid4())
            rep_a_only = str(uuid.uuid4())
            rep_b_shared = str(uuid.uuid4())
            rep_b_only = str(uuid.uuid4())
            for rep_id, pid, name, owner in (
                (rep_a_shared, shared_id, shared, user_a),
                (rep_a_only, only_a_id, only_a, user_a),
                (rep_b_shared, shared_id, shared, user_b),
                (rep_b_only, only_b_id, only_b, user_b),
            ):
                store.save_coaching_report(
                    pid,
                    {"schema_version": 2, "region": "eu", "grounded_priorities": []},
                    [],
                    report_id=rep_id,
                    identity={"game_name": name, "tag_line": "T06"},
                    owner_user_id=owner,
                )

            # 1. Cross-user BOLA checks: B cannot touch OnlyA routes
            unauth_404_paths = [
                f"/players/{only_a}/T06?region=eu",
                f"/players/{only_a}/T06/rank?region=eu",
                f"/players/{only_a}/T06/matches?region=eu",
                f"/players/{only_a}/T06/stats",
                f"/players/{only_a}/T06/overview?region=eu",
                f"/players/{only_a}/T06/reports/{rep_a_only}?region=eu",
                f"/players/{only_a}/T06/timeline-analytics?region=eu",
                f"/players/{only_a}/T06/counter-picks?map_name=Ascent",
                f"/matches/{only_a_match_id}",
                f"/matches/{only_a_match_id}/timeline",
            ]
            for path in unauth_404_paths:
                assert client.get(path).status_code == 401, path
                assert client.get(path, headers=headers_b).status_code == 404, path

            for sym_path in (
                f"/players/{only_b}/T06?region=eu",
                f"/players/{only_b}/T06/reports/{rep_b_only}?region=eu",
                f"/matches/{only_b_match_id}",
            ):
                assert (
                    client.get(sym_path, headers=headers_a).status_code == 404
                ), sym_path

            # Owner-scoped list and progression routes return 401 unauthenticated
            # and empty owner-only payloads for User B (zero A reports/matches).
            assert (
                client.get(f"/players/{only_a}/T06/reports?region=eu").status_code
                == 401
            )
            assert (
                client.get(f"/players/{only_a}/T06/progression?region=eu").status_code
                == 401
            )
            b_reports = client.get(
                f"/players/{only_a}/T06/reports?region=eu", headers=headers_b
            )
            assert b_reports.status_code == 200
            assert b_reports.json() == {"reports": [], "count": 0}
            assert rep_a_only not in b_reports.text

            b_prog = client.get(
                f"/players/{only_a}/T06/progression?region=eu", headers=headers_b
            )
            assert b_prog.status_code == 200
            assert b_prog.json()["total_matches_analyzed"] == 0
            assert b_prog.json()["total_reports_generated"] == 0
            assert rep_a_only not in b_prog.text
            assert only_a_match_id not in b_prog.text

            assert client.delete(f"/players/{only_a}/T06/cache").status_code == 401
            assert (
                client.delete(
                    f"/players/{only_a}/T06/cache", headers=headers_b
                ).status_code
                == 404
            )
            assert (
                client.post(f"/players/{only_a}/T06/reports?region=eu").status_code
                == 401
            )
            assert (
                client.post(
                    f"/players/{only_a}/T06/reports?region=eu", headers=headers_b
                ).status_code
                == 404
            )
            assert (
                client.post(f"/players/{only_a}/T06/sync?region=eu").status_code == 401
            )
            assert (
                client.post(
                    f"/players/{only_a}/T06/sync?region=eu", headers=headers_b
                ).status_code
                == 404
            )

            # Cross-user vision scoreboard ingest blocked
            mock_vision = MagicMock(spec=ScoreboardVisionService)
            mock_vision.extract_scoreboard = AsyncMock(
                return_value=ScoreboardAnalysisResponse(
                    match_id="vision-cross",
                    map_name="Ascent",
                    game_mode="Competitive",
                    result="Victory",
                    rounds_won=13,
                    rounds_lost=8,
                    extractor_engine="gemini-multimodal",
                    target_player_stats=ScoreboardPlayerRow(
                        player_name=only_a,
                        tag_line="T06",
                        agent="Sova",
                        team="friendly",
                        score=240,
                        kills=18,
                        deaths=10,
                        assists=5,
                    ),
                )
            )
            app.dependency_overrides[get_vision_service] = lambda: mock_vision
            try:
                assert (
                    client.post(
                        f"/players/{only_a}/T06/scoreboard",
                        headers=headers_b,
                        json={"image_base64": "dummy", "save_to_history": True},
                    ).status_code
                    == 404
                )
                mock_vision.extract_scoreboard.assert_not_awaited()
            finally:
                app.dependency_overrides.pop(get_vision_service, None)

            # Cross-user report on Shared profile blocked (ownership)
            assert (
                client.get(
                    f"/players/{shared}/T06/reports/{rep_a_shared}?region=eu",
                    headers=headers_b,
                ).status_code
                == 404
            )

            # 2. Authorized access + SEC-005 match detail & timeline + SEC-004 chat
            detail_resp = client.get(f"/matches/{shared_match_id}", headers=headers_a)
            assert detail_resp.status_code == 404
            assert "StrangerThirdParty" not in detail_resp.text
            assert shared not in detail_resp.text

            tl_resp = client.get(
                f"/matches/{shared_match_id}/timeline?player={shared}%23T06",
                headers=headers_a,
            )
            assert tl_resp.status_code == 404
            assert "StrangerThirdParty" not in tl_resp.text

            gateway = AsyncMock()
            gateway.generate.return_value = "Consejo sintético"
            app.dependency_overrides[get_chat_service] = lambda: ChatService(
                gateway, models=("primary",), sleep=AsyncMock()
            )
            try:
                with (
                    patch.object(
                        service,
                        "get_complete_player_profile",
                        new=AsyncMock(
                            return_value=PlayerProfile(
                                game_name=only_a,
                                tag_line="T06",
                                region="eu",
                                puuid="puuid-onlya",
                                rank_name="Gold 2",
                            )
                        ),
                    ),
                    patch.object(
                        service, "get_recent_matches", new=AsyncMock(return_value=[])
                    ),
                ):
                    chat_ok = client.post(
                        "/coach/chat",
                        headers=headers_a,
                        json={
                            "message": "¿Cómo mejoro?",
                            "player": {
                                "game_name": only_a,
                                "tag_line": "T06",
                                "region": "eu",
                            },
                        },
                    )
                    assert chat_ok.status_code == 200
                    sent_prompt = gateway.generate.await_args.kwargs["system_prompt"]
                    assert only_a not in sent_prompt
                    assert "puuid-onlya" not in sent_prompt
                    assert "Gold 2" in sent_prompt

                    assert (
                        client.post(
                            "/coach/chat",
                            headers=headers_b,
                            json={
                                "message": "Espiar",
                                "player": {
                                    "game_name": only_a,
                                    "tag_line": "T06",
                                    "region": "eu",
                                },
                            },
                        ).status_code
                        == 404
                    )
            finally:
                app.dependency_overrides.pop(get_chat_service, None)

            # 3. Unlinking A from Shared revokes data routes and chat,
            # while keeping A's own report readable and B's access intact.
            assert (
                client.delete(
                    f"/auth/me/accounts/{link_a_shared.json()['id']}",
                    headers=headers_a,
                ).status_code
                == 200
            )
            assert (
                client.get(
                    f"/players/{shared}/T06/reports/{rep_a_shared}?region=eu",
                    headers=headers_a,
                ).status_code
                == 200
            )
            with patch.object(
                service,
                "get_rank",
                new=AsyncMock(return_value=PlayerRank(tier_name="Gold 1", points=10)),
            ):
                assert (
                    client.get(
                        f"/players/{shared}/T06/rank?region=eu", headers=headers_a
                    ).status_code
                    == 404
                )
                assert (
                    client.get(
                        f"/players/{shared}/T06/rank?region=eu", headers=headers_b
                    ).status_code
                    == 200
                )
            assert (
                client.get(f"/matches/{shared_match_id}", headers=headers_a).status_code
                == 404
            )
            assert (
                client.get(f"/matches/{shared_match_id}", headers=headers_b).status_code
                == 404
            )

            # 4. Delete A account -> token invalidated (401), exclusive A data purged,
            # B account, links, reports, OnlyB, and Shared data preserved in PostgreSQL.
            assert client.delete("/auth/me", headers=headers_a).status_code == 200
            assert client.get("/auth/me", headers=headers_a).status_code == 401
            assert (
                client.get(f"/players/{only_a}/T06", headers=headers_a).status_code
                == 401
            )
            assert client.get("/auth/me", headers=headers_b).status_code == 200
            assert (
                client.get(
                    f"/players/{shared}/T06/reports/{rep_b_shared}?region=eu",
                    headers=headers_b,
                ).status_code
                == 200
            )

            with Session(store.engine) as session:
                assert session.get(UserRecord, user_a) is None
                assert session.get(UserRecord, user_b) is not None
                assert (
                    session.scalar(
                        select(LinkedAccountRecord).where(
                            LinkedAccountRecord.user_id == user_a
                        )
                    )
                    is None
                )
                assert (
                    len(
                        session.scalars(
                            select(LinkedAccountRecord).where(
                                LinkedAccountRecord.user_id == user_b
                            )
                        ).all()
                    )
                    == 2
                )
                assert session.get(CoachingReportRecord, rep_a_shared) is None
                assert session.get(CoachingReportRecord, rep_a_only) is None
                assert session.get(CoachingReportRecord, rep_b_shared) is not None
                assert session.get(CoachingReportRecord, rep_b_only) is not None
                assert session.get(PlayerRecord, only_a_id) is None
                assert session.get(PlayerRecord, only_b_id) is not None
                assert session.get(PlayerRecord, shared_id) is not None
                assert session.get(MatchRecord, ("riot", only_a_match_id)) is None
                assert session.get(MatchRecord, ("riot", only_b_match_id)) is not None
                assert session.get(MatchRecord, ("riot", shared_match_id)) is not None
                assert (
                    session.scalar(
                        select(PlayerMatchHistory).where(
                            PlayerMatchHistory.match_id == shared_match_id
                        )
                    )
                    is not None
                )
                assert (
                    session.scalar(
                        select(PlayerSnapshot).where(
                            PlayerSnapshot.player_id == only_a_id
                        )
                    )
                    is None
                )
    finally:
        app.dependency_overrides.clear()
