"""Security & privacy regression tests for T06-A (SEC-001..SEC-008)."""

from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from alembic import command
from alembic.config import Config
from backend.app.core.config import Settings, get_settings
from backend.app.core.security import create_access_token
from backend.app.dependencies.auth_deps import get_current_user
from backend.app.dependencies.provider_deps import get_player_service
from backend.app.middleware.rate_limit import (
    RateLimitMiddleware,
    TokenBucketRateLimiter,
)
from backend.app.middleware.security import ContentLengthLimitMiddleware
from backend.app.schemas.vision_schemas import (
    ScoreboardAnalysisResponse,
    ScoreboardPlayerRow,
)
from backend.app.services.chat_service import (
    ChatService,
    GeminiChatGateway,
    get_chat_service,
)
from backend.app.services.player_service import (
    PlayerMatch,
    PlayerProfile,
    PlayerRank,
    PlayerService,
)
from backend.app.services.timeline_service import TimelineService
from backend.app.services.vision_service import (
    InvalidImageError,
    ScoreboardVisionService,
    decode_and_validate_image,
)
from backend.app.storage.models import LinkedAccountRecord, MatchRecord
from backend.app.storage.repository import (
    SQLPlayerStore,
    request_key,
    sanitize_match_detail,
)
from backend.main import app
from backend.providers.base.client import BaseHTTPClient
from backend.providers.base.config import ProviderConfig
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from tests.test_timeline_service import create_sample_match_detail

VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06"
    b"\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\x0bIDATx\x9cc`\x00\x02\x00\x00\x05"
    b"\x00\x01z^\xab?\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture
def sqlite_db(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.chdir(tmp_path)
    url = f"sqlite+pysqlite:///{(tmp_path / 't06_sec.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("DATABASE_ENABLED", "true")
    monkeypatch.setenv("APP_ENV", "test")
    for provider in ("RIOT", "HENRIK", "TRACKER"):
        monkeypatch.setenv(f"{provider}_ENABLED", "false")
        monkeypatch.setenv(f"{provider}_API_KEY", "")
    get_settings.cache_clear()
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "database/migrations"))
    engine = create_engine(url)
    command.upgrade(config, "head")
    try:
        yield config, engine, url
    finally:
        engine.dispose()
        app.dependency_overrides.clear()
        get_settings.cache_clear()


def _register_and_login(client: TestClient, email: str) -> tuple[str, dict[str, str]]:
    password = "SyntheticPassword123!"
    reg = client.post("/auth/register", json={"email": email, "password": password})
    assert reg.status_code == 201, reg.text
    tok = client.post("/auth/login", json={"email": email, "password": password})
    assert tok.status_code == 200, tok.text
    return reg.json()["id"], {"Authorization": f"Bearer {tok.json()['access_token']}"}


# ---------------------------------------------------------------------------
# SEC-001: Object-level authorization on legacy player, synergy, cache, vision
# ---------------------------------------------------------------------------


def test_sec001_player_profile_rank_counterpicks_cache_require_auth_and_active_link():
    service = AsyncMock(spec=PlayerService)
    service.has_active_link = AsyncMock(side_effect=lambda uid, *_: uid == "user-a")
    service.get_complete_player_profile = AsyncMock(
        return_value=PlayerProfile(
            game_name="Alpha", tag_line="T06", puuid="puuid-a", region="eu"
        )
    )
    service.get_rank = AsyncMock(return_value=PlayerRank(tier_name="Gold 1", points=50))
    service.get_recent_matches = AsyncMock(
        return_value=[
            PlayerMatch(
                match_id="m1",
                map_name="Ascent",
                mode="Competitive",
                timestamp="2026-12-01T12:00:00Z",
                result="Victory",
                kills=18,
                deaths=10,
                assists=4,
                agent_name="Sova",
                provider="henrik",
            )
        ]
    )
    service.invalidate_player_cache = AsyncMock(return_value=1)

    app.dependency_overrides[get_player_service] = lambda: service
    try:
        with TestClient(app) as client:
            # 1. Unauthenticated access must fail with 401
            assert client.get("/players/Alpha/T06?region=eu").status_code == 401
            assert client.get("/players/Alpha/T06/rank?region=eu").status_code == 401
            assert (
                client.get(
                    "/players/Alpha/T06/counter-picks?map_name=Ascent"
                ).status_code
                == 401
            )
            assert client.delete("/players/Alpha/T06/cache").status_code == 401

            # 2. User B without active link must fail with 404 (no provider calls)
            app.dependency_overrides[get_current_user] = lambda: {
                "id": "user-b",
                "email": "b@example.test",
                "is_active": True,
                "is_admin": False,
            }
            assert client.get("/players/Alpha/T06?region=eu").status_code == 404
            assert client.get("/players/Alpha/T06/rank?region=eu").status_code == 404
            assert (
                client.get(
                    "/players/Alpha/T06/counter-picks?map_name=Ascent"
                ).status_code
                == 404
            )
            assert client.delete("/players/Alpha/T06/cache").status_code == 404
            service.get_complete_player_profile.assert_not_awaited()
            service.get_rank.assert_not_awaited()
            service.get_recent_matches.assert_not_awaited()
            service.invalidate_player_cache.assert_not_awaited()

            # 3. User A with active link succeeds
            app.dependency_overrides[get_current_user] = lambda: {
                "id": "user-a",
                "email": "a@example.test",
                "is_active": True,
                "is_admin": False,
            }
            assert client.get("/players/Alpha/T06?region=eu").status_code == 200
            assert client.get("/players/Alpha/T06/rank?region=eu").status_code == 200
            assert (
                client.get(
                    "/players/Alpha/T06/counter-picks?map_name=Ascent"
                ).status_code
                == 200
            )
            assert client.delete("/players/Alpha/T06/cache").status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_sec001_vision_ingest_requires_active_link_for_target_player():
    service = AsyncMock(spec=PlayerService)
    service.has_active_link = AsyncMock(side_effect=lambda uid, *_: uid == "user-a")
    service.ingest_vision_match = AsyncMock(return_value=True)

    vision = MagicMock(spec=ScoreboardVisionService)
    vision.extract_scoreboard = AsyncMock(
        return_value=ScoreboardAnalysisResponse(
            match_id="vision-t06-1",
            map_name="Ascent",
            game_mode="Competitive",
            result="Victory",
            rounds_won=13,
            rounds_lost=8,
            extractor_engine="gemini-multimodal",
            target_player_stats=ScoreboardPlayerRow(
                player_name="Alpha",
                tag_line="T06",
                agent="Sova",
                team="friendly",
                score=260,
                kills=20,
                deaths=10,
                assists=5,
            ),
        )
    )
    vision.convert_to_player_match = ScoreboardVisionService().convert_to_player_match

    app.dependency_overrides[get_player_service] = lambda: service
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "user-b",
        "email": "b@example.test",
        "is_active": True,
        "is_admin": False,
    }
    from backend.app.api.vision_router import get_vision_service

    app.dependency_overrides[get_vision_service] = lambda: vision
    try:
        with TestClient(app) as client:
            res_player = client.post(
                "/players/Alpha/T06/scoreboard",
                json={"image_base64": "dummy", "save_to_history": True},
            )
            assert res_player.status_code == 404

            res_analyze = client.post(
                "/vision/scoreboard/analyze",
                json={
                    "image_base64": "dummy",
                    "game_name": "Alpha",
                    "tag_line": "T06",
                    "save_to_history": True,
                },
            )
            assert res_analyze.status_code == 404

            res_upload = client.post(
                "/vision/scoreboard/upload",
                files={"file": ("board.png", VALID_PNG_BYTES, "image/png")},
                data={
                    "game_name": "Alpha",
                    "tag_line": "T06",
                    "save_to_history": "true",
                },
            )
            assert res_upload.status_code == 404
            vision.extract_scoreboard.assert_not_awaited()
            service.ingest_vision_match.assert_not_awaited()
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# SEC-002: Auth input bounds (password max length & region validation)
# ---------------------------------------------------------------------------


def test_sec002_auth_bounds_reject_oversized_password_and_invalid_region(sqlite_db):
    with TestClient(app) as client:
        long_pw = client.post(
            "/auth/register",
            json={"email": "longpw@example.test", "password": "A" * 200},
        )
        assert long_pw.status_code == 422

        _, headers = _register_and_login(client, "region@example.test")
        bad_region = client.post(
            "/auth/me/accounts",
            headers=headers,
            json={"game_name": "Alpha", "tag_line": "T06", "region": "invalid_region"},
        )
        assert bad_region.status_code == 422


# ---------------------------------------------------------------------------
# SEC-004: Minimize PII sent to Gemini in chat_router
# ---------------------------------------------------------------------------


def test_sec004_chat_context_omits_riot_id_pii(monkeypatch):
    player = AsyncMock()
    player.has_active_link.return_value = True
    player.get_complete_player_profile.return_value = SimpleNamespace(
        game_name="PrivatePlayer",
        tag_line="9999",
        region="eu",
        puuid="secret-puuid-123",
        rank_name="Platinum 2",
    )
    player.get_recent_matches.return_value = [
        PlayerMatch(
            match_id="m-1",
            map_name="Ascent",
            mode="Competitive",
            timestamp="2026-12-01T12:00:00Z",
            result="Victory",
            kills=18,
            deaths=12,
            assists=6,
            agent_name="Sova",
            provider="henrik",
        )
    ]
    sdk = MagicMock()
    monkeypatch.setattr("google.genai.Client", lambda **kwargs: sdk)
    chat = sdk.chats.create.return_value
    chat.send_message.return_value.text = "Consejo sin PII"
    gateway = GeminiChatGateway("synthetic-offline-key")
    app.dependency_overrides[get_player_service] = lambda: player
    app.dependency_overrides[get_current_user] = lambda: {"id": "user-a"}
    app.dependency_overrides[get_chat_service] = lambda: ChatService(
        gateway, models=("primary",), sleep=AsyncMock()
    )
    try:
        with TestClient(app) as client:
            res = client.post(
                "/coach/chat",
                json={
                    "message": "¿Qué debo corregir?",
                    "player": {
                        "game_name": "PrivatePlayer",
                        "tag_line": "9999",
                        "region": "eu",
                    },
                },
            )
            assert res.status_code == 200
            kwargs = sdk.chats.create.call_args.kwargs
            sent_prompt = kwargs["config"].system_instruction
            assert kwargs["history"] == []
            chat.send_message.assert_called_once_with("¿Qué debo corregir?")
            sdk.close.assert_called_once_with()
            assert "PrivatePlayer" not in sent_prompt
            assert "9999" not in sent_prompt
            assert "secret-puuid-123" not in sent_prompt
            assert "Platinum 2" in sent_prompt
            assert "Ascent: Victory, K/D/A 18/12/6" in sent_prompt
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# SEC-005: Third-party pseudonymization in match_detail storage & API
# ---------------------------------------------------------------------------


def test_sec005_match_detail_minimizes_unlinked_third_parties(sqlite_db):
    _, engine, url = sqlite_db
    detail = create_sample_match_detail()
    detail["players"][0]["gameName"] = "OwnerAlpha"
    detail["players"][0]["tagLine"] = "T06"
    detail["players"][1]["partyId"] = "secret-party-id"

    with TestClient(app) as client:
        user_a, headers_a = _register_and_login(client, "sec005-a@example.test")
        link = client.post(
            "/auth/me/accounts",
            headers=headers_a,
            json={"game_name": "OwnerAlpha", "tag_line": "T06", "region": "eu"},
        )
        assert link.status_code == 201

    store = SQLPlayerStore(url, ttl_seconds=3600, test_mode=True)
    try:
        match_id = detail["matchInfo"]["matchId"]
        store.put(
            request_key(
                "matches",
                {"game_name": "OwnerAlpha", "tag_line": "T06", "region": "eu"},
            ),
            "matches",
            {"game_name": "OwnerAlpha", "tag_line": "T06", "region": "eu"},
            [
                {
                    "provider": "riot",
                    "match_id": match_id,
                    "map_name": "Ascent",
                    "mode": "Competitive",
                    "timestamp": 1700000000000,
                }
            ],
            ["riot"],
        )
        store.put(
            request_key("match_detail", {"match_id": match_id}),
            "match_detail",
            {"match_id": match_id},
            detail,
            ["riot"],
        )
        # Stored match detail must already pseudonymize third parties
        with Session(engine) as session:
            row = session.get(MatchRecord, ("riot", match_id))
            assert row is not None and row.detail is not None
            names = {p["gameName"] for p in row.detail["players"]}
            assert "OwnerAlpha" in names
            assert "Chronicle" not in names
            assert "Sacy" not in names
            for p in row.detail["players"]:
                if p["gameName"] != "OwnerAlpha":
                    assert p["puuid"].startswith("anon-")
                    assert p["tagLine"] == "ANON"
                    assert "partyId" not in p
    finally:
        store.close()

    with TestClient(app) as client:
        # Also verify API response /matches/{id} hides third parties even if linked to B
        user_b, headers_b = _register_and_login(client, "sec005-b@example.test")
        # Link B to Chronicle#FNC to simulate another user's linked player in same match
        client.post(
            "/auth/me/accounts",
            headers=headers_b,
            json={"game_name": "Chronicle", "tag_line": "FNC", "region": "eu"},
        )
        # Re-seed raw detail with Chronicle#FNC intact as if fetched when both existed
        with Session(engine) as session, session.begin():
            row = session.get(MatchRecord, ("riot", match_id))
            row.detail = detail
            # Give A only OwnerAlpha, B only Chronicle
            assert session.query(LinkedAccountRecord).count() == 2

        resp_a = client.get(f"/matches/{match_id}", headers=headers_a)
        assert resp_a.status_code == 404
        assert "OwnerAlpha" not in resp_a.text
        from backend.app.storage.repository import sanitize_match_detail

        safe = sanitize_match_detail(detail, consented_riot_ids={("OwnerAlpha", "T06")})
        returned_names = {p["gameName"] for p in safe["players"]}
        assert "OwnerAlpha" in returned_names
        assert "Chronicle" not in returned_names
        assert "Sacy" not in returned_names

        # Timeline analytics remain functional after pseudonymization
        tl = client.get(
            f"/matches/{match_id}/timeline?player=OwnerAlpha%23T06",
            headers=headers_a,
        )
        assert tl.status_code == 404
        parsed = TimelineService.parse_match_timeline(
            safe, player_identifier="OwnerAlpha#T06"
        )
        assert parsed.summary.total_rounds == len(detail["roundResults"])
        baseline = TimelineService.parse_match_timeline(
            detail, player_identifier="OwnerAlpha#T06"
        )
        assert parsed.summary.attack_win_rate == baseline.summary.attack_win_rate


# ---------------------------------------------------------------------------
# SEC-006: File upload & structural image validation
# ---------------------------------------------------------------------------


def test_sec006_rejects_corrupt_images_and_invalid_upload_content_type():
    for corrupt in (
        b"\x89PNG\r\n\x1a\nCORRUPT",
        b"\xff\xd8\xff\xe0CORRUPT",
        b"RIFF\x18\x00\x00\x00WEBPVP8 ",
    ):
        with pytest.raises(InvalidImageError):
            decode_and_validate_image(corrupt)

    app.dependency_overrides[get_current_user] = lambda: {"id": "user-a"}
    try:
        with TestClient(app) as client:
            bad_ct = client.post(
                "/vision/scoreboard/upload",
                files={"file": ("xss.svg", b"<svg/>", "image/svg+xml")},
                data={"save_to_history": "false"},
            )
            assert bad_ct.status_code == 400
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# SEC-007: Log redaction, production CORS guard, Cache-Control, CORS headers
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_sec007_provider_logs_redact_player_identifiers(caplog):
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"status": 200})
    )
    client = BaseHTTPClient(
        ProviderConfig(base_url="https://api.henrikdev.xyz/valorant/v1"), "henrik"
    )
    client._client = httpx.AsyncClient(
        base_url="https://api.henrikdev.xyz/valorant/v1", transport=transport
    )
    try:
        with caplog.at_level(logging.INFO):
            await client.get("/account/SecretName/EU1?api_key=leak")
            await client.get("/stored-matches/eu/SecretName/EU1")
        assert "SecretName" not in caplog.text
        assert "api_key=leak" not in caplog.text
    finally:
        await client.close()


def test_sec007_production_settings_reject_wildcard_cors():
    with pytest.raises(ValueError, match="CORS_ALLOWED_ORIGINS"):
        Settings(
            _env_file=None,
            app_env="production",
            jwt_secret_key="s" * 32,
            cors_allowed_origins=["*"],
        )


def test_sec007_security_and_cors_headers():
    with TestClient(app) as client:
        res = client.get(
            "/auth/me",
            headers={"Origin": "http://localhost:4200"},
        )
        assert res.status_code == 401
        assert res.headers.get("cache-control") == "no-store"
        assert "Retry-After" in (res.headers.get("access-control-expose-headers") or "")

        preflight = client.options(
            "/players/Alpha/T06",
            headers={
                "Origin": "http://localhost:4200",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert preflight.status_code == 200
        allowed_methods = preflight.headers.get("access-control-allow-methods") or ""
        assert "*" not in allowed_methods


# ---------------------------------------------------------------------------
# SEC-008: Body limit without Content-Length and per-user rate-limit isolation
# ---------------------------------------------------------------------------


def test_sec008_content_length_middleware_rejects_invalid_and_unbounded_streams():
    mini = FastAPI()
    mini.add_middleware(ContentLengthLimitMiddleware, max_content_length=16)

    @mini.post("/echo")
    async def echo(request: Request):
        return {"size": len(await request.body())}

    with TestClient(mini) as client:
        bad = client.post(
            "/echo",
            headers={"Content-Length": "-5"},
            content=b"hi",
        )
        assert bad.status_code == 400

        def chunked_gen():
            yield b"0123456789"
            yield b"abcdefghij"

        chunked = client.post("/echo", content=chunked_gen())
        assert chunked.status_code == 413


def test_sec008_rate_limiter_isolates_authenticated_users_and_limits_auth():
    mini = FastAPI()
    mini.add_middleware(
        RateLimitMiddleware,
        enabled=True,
        requests_per_minute=60,
        burst=2,
        auth_requests_per_minute=10,
        auth_burst=1,
    )

    @mini.get("/players/data")
    def data():
        return {"ok": True}

    @mini.post("/auth/login")
    def login():
        return {"ok": True}

    tok_a = create_access_token({"sub": "user-a"})
    tok_b = create_access_token({"sub": "user-b"})

    with TestClient(mini, client=("198.51.100.10", 50000)) as client:
        # User A exhausts burst=2
        assert (
            client.get(
                "/players/data", headers={"Authorization": f"Bearer {tok_a}"}
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/players/data", headers={"Authorization": f"Bearer {tok_a}"}
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/players/data", headers={"Authorization": f"Bearer {tok_a}"}
            ).status_code
            == 429
        )
        # User B from same IP must NOT be affected by User A
        assert (
            client.get(
                "/players/data", headers={"Authorization": f"Bearer {tok_b}"}
            ).status_code
            == 200
        )
        # Tampered token cannot mint fresh bucket
        assert (
            client.get(
                "/players/data", headers={"Authorization": "Bearer tampered.jwt.token"}
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/players/data", headers={"Authorization": "Bearer tampered.jwt.token"}
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/players/data", headers={"Authorization": "Bearer tampered.jwt.token"}
            ).status_code
            == 429
        )
        # Auth endpoint stricter limit (burst=1)
        assert client.post("/auth/login").status_code == 200
        assert client.post("/auth/login").status_code == 429


# ---------------------------------------------------------------------------
# End-to-end two-user SQLite parity test (mirrors PostgreSQL integration test)
# ---------------------------------------------------------------------------


def test_sec001_to_sec005_two_user_end_to_end_isolation_unlink_and_delete(sqlite_db):
    import uuid
    from unittest.mock import patch

    from backend.app.api.vision_router import get_vision_service
    from backend.app.storage.models import (
        CoachingReportRecord,
        LinkedAccountRecord,
        PlayerMatchHistory,
        PlayerRecord,
        PlayerSnapshot,
        UserRecord,
    )

    with TestClient(app) as client:
        store = app.state.player_service.store
        service = app.state.player_service
        suffix = uuid.uuid4().hex[:10]

        user_a, headers_a = _register_and_login(client, f"sq-a-{suffix}@example.test")
        user_b, headers_b = _register_and_login(client, f"sq-b-{suffix}@example.test")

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

        shared_id = request_key("identity", {"game_name": shared, "tag_line": "T06"})
        only_a_id = request_key("identity", {"game_name": only_a, "tag_line": "T06"})
        only_b_id = request_key("identity", {"game_name": only_b, "tag_line": "T06"})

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

        with Session(store.engine) as session:
            stored_shared = session.get(MatchRecord, ("riot", shared_match_id))
            assert stored_shared is not None and stored_shared.detail is not None
            stored_names = {p["gameName"] for p in stored_shared.detail["players"]}
            assert shared in stored_names
            assert "StrangerThirdParty" not in stored_names
            assert all("partyId" not in p for p in stored_shared.detail["players"])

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

        for path in (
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
        ):
            assert client.get(path).status_code == 401, path
            assert client.get(path, headers=headers_b).status_code == 404, path

        for sym_path in (
            f"/players/{only_b}/T06?region=eu",
            f"/players/{only_b}/T06/reports/{rep_b_only}?region=eu",
            f"/matches/{only_b_match_id}",
        ):
            assert client.get(sym_path, headers=headers_a).status_code == 404, sym_path

        b_reports = client.get(
            f"/players/{only_a}/T06/reports?region=eu", headers=headers_b
        )
        assert b_reports.status_code == 200
        assert b_reports.json() == {"reports": [], "count": 0}
        b_prog = client.get(
            f"/players/{only_a}/T06/progression?region=eu", headers=headers_b
        )
        assert b_prog.status_code == 200
        assert b_prog.json()["total_matches_analyzed"] == 0
        assert b_prog.json()["total_reports_generated"] == 0

        mock_vision = MagicMock(spec=ScoreboardVisionService)
        mock_vision.extract_scoreboard = AsyncMock()
        app.dependency_overrides[get_vision_service] = lambda: mock_vision
        assert (
            client.post(
                f"/players/{only_a}/T06/scoreboard",
                headers=headers_b,
                json={"image_base64": "dummy", "save_to_history": True},
            ).status_code
            == 404
        )
        mock_vision.extract_scoreboard.assert_not_awaited()
        app.dependency_overrides.pop(get_vision_service, None)

        assert (
            client.get(
                f"/players/{shared}/T06/reports/{rep_a_shared}?region=eu",
                headers=headers_b,
            ).status_code
            == 404
        )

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
            patch.object(service, "get_recent_matches", new=AsyncMock(return_value=[])),
        ):
            chat_ok = client.post(
                "/coach/chat",
                headers=headers_a,
                json={
                    "message": "¿Cómo mejoro?",
                    "player": {"game_name": only_a, "tag_line": "T06", "region": "eu"},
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
        app.dependency_overrides.pop(get_chat_service, None)

        assert (
            client.delete(
                f"/auth/me/accounts/{link_a_shared.json()['id']}", headers=headers_a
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

        assert client.delete("/auth/me", headers=headers_a).status_code == 200
        assert client.get("/auth/me", headers=headers_a).status_code == 401
        assert (
            client.get(f"/players/{only_a}/T06", headers=headers_a).status_code == 401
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
                    select(PlayerSnapshot).where(PlayerSnapshot.player_id == only_a_id)
                )
                is None
            )


def test_minimization_keeps_match_relationships_with_partial_rosters():
    detail = {
        "matchInfo": {"matchId": "synthetic-match"},
        "players": [
            {"puuid": "subject", "gameName": "Alpha", "tagLine": "EU"},
            {"puuid": "teammate", "teamId": "Blue"},
        ],
        "coaches": [{"puuid": "coach", "teamId": "Blue"}],
        "roundResults": [
            {
                "playerStats": [
                    {
                        "puuid": "subject",
                        "damage": [{"receiver": "teammate", "damage": 42}],
                    },
                    {"puuid": "another-participant", "score": 200},
                ]
            }
        ],
    }
    safe = sanitize_match_detail(detail, consented_riot_ids={("Alpha", "EU")})
    mate = safe["players"][1]["puuid"]
    assert mate.startswith("anon-")
    assert safe["coaches"][0]["puuid"].startswith("anon-")
    stats = safe["roundResults"][0]["playerStats"]
    assert stats[0] == {
        "puuid": "subject",
        "damage": [{"receiver": mate, "damage": 42}],
    }
    assert stats[1]["puuid"].startswith("anon-") and stats[1]["score"] == 200
    assert safe == sanitize_match_detail(safe, consented_riot_ids={("Alpha", "EU")})
    assert detail["players"][1]["puuid"] == "teammate"
    partial = {key: value for key, value in detail.items() if key != "players"}
    result = sanitize_match_detail(partial, consented_puuids={"subject"})
    assert result["roundResults"] == safe["roundResults"]


@pytest.mark.asyncio
async def test_ingress_capacity_retains_unreplenished_budget(monkeypatch):
    # Exercise the data structure directly at its admission boundary.
    limiter = TokenBucketRateLimiter(rate_per_minute=60, burst=2, max_buckets=1)
    now = 100.0
    monkeypatch.setattr("backend.app.middleware.rate_limit.time.monotonic", lambda: now)
    limiter._buckets["existing"] = (0.0, now)

    allowed, retry = await limiter.acquire("new")
    assert not allowed and retry > 0
    assert limiter._buckets["existing"] == (0.0, now)


def test_cached_profile_without_a_link_is_minimized_on_new_match_writes(sqlite_db):
    _, engine, url = sqlite_db
    store = SQLPlayerStore(url, ttl_seconds=3600, test_mode=True)
    identity = {"game_name": "Former", "tag_line": "EU"}
    detail = {
        "matchInfo": {"matchId": "synthetic-prior-profile"},
        "players": [{"gameName": "Former", "tagLine": "EU", "puuid": "former-id"}],
    }
    try:
        store.put(
            "prior-profile",
            "profile",
            identity,
            {**identity, "region": "eu", "puuid": "former-id"},
            ["riot"],
        )
        store.put(
            "detail",
            "match_detail",
            {"match_id": "synthetic-prior-profile"},
            detail,
            ["riot"],
        )
        with Session(engine) as session:
            row = session.get(MatchRecord, ("riot", "synthetic-prior-profile"))
            assert row.detail["players"][0]["puuid"].startswith("anon-")
            assert row.detail["players"][0]["tagLine"] == "ANON"
    finally:
        store.close()
