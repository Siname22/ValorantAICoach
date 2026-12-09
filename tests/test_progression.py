from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, call

import pytest
from alembic import command
from alembic.config import Config
from backend.app.core.config import get_settings
from backend.app.dependencies.provider_deps import get_player_service
from backend.app.services.player_service import (
    PlayerMatch,
    PlayerNotFoundError,
    PlayerService,
    PlayerServiceUnavailableError,
    PlayerStatsOverview,
)
from backend.app.storage.models import LinkedAccountRecord
from backend.app.storage.player_service import PersistentPlayerService
from backend.app.storage.repository import SQLPlayerStore
from backend.main import app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session


@pytest.fixture
def storage_database(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.chdir(tmp_path)
    url = f"sqlite+pysqlite:///{(tmp_path / 'coach.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("DATABASE_ENABLED", "true")
    monkeypatch.setenv("APP_ENV", "test")
    get_settings.cache_clear()
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "database/migrations"))
    engine = create_engine(url)
    try:
        yield config, engine, url
    finally:
        engine.dispose()
        get_settings.cache_clear()


def _sample_matches(trend: str = "improving") -> list[PlayerMatch]:
    if trend == "improving":
        return [
            PlayerMatch(
                match_id="m1",
                map_name="Ascent",
                mode="Competitive",
                timestamp=1000,
                result="Defeat",
                kills=5,
                deaths=15,
                assists=2,
                agent_name="Jett",
            ),
            PlayerMatch(
                match_id="m2",
                map_name="Bind",
                mode="Competitive",
                timestamp=2000,
                result="Defeat",
                kills=6,
                deaths=14,
                assists=3,
                agent_name="Jett",
            ),
            PlayerMatch(
                match_id="m3",
                map_name="Haven",
                mode="Competitive",
                timestamp=3000,
                result="Victory",
                kills=22,
                deaths=8,
                assists=5,
                agent_name="Omen",
            ),
            PlayerMatch(
                match_id="m4",
                map_name="Sunset",
                mode="Competitive",
                timestamp=4000,
                result="Victory",
                kills=20,
                deaths=5,
                assists=4,
                agent_name="Omen",
            ),
        ]
    return [
        PlayerMatch(
            match_id="m1",
            map_name="Haven",
            mode="Competitive",
            timestamp=1000,
            result="Victory",
            kills=25,
            deaths=5,
            assists=4,
            agent_name="Reyna",
        ),
        PlayerMatch(
            match_id="m2",
            map_name="Ascent",
            mode="Competitive",
            timestamp=2000,
            result="Victory",
            kills=20,
            deaths=6,
            assists=3,
            agent_name="Reyna",
        ),
        PlayerMatch(
            match_id="m3",
            map_name="Bind",
            mode="Competitive",
            timestamp=3000,
            result="Defeat",
            kills=4,
            deaths=18,
            assists=1,
            agent_name="Reyna",
        ),
        PlayerMatch(
            match_id="m4",
            map_name="Sunset",
            mode="Competitive",
            timestamp=4000,
            result="Defeat",
            kills=5,
            deaths=17,
            assists=2,
            agent_name="Reyna",
        ),
    ]


@pytest.fixture
def mock_isolated_service():
    service = PlayerService(AsyncMock(), AsyncMock(), AsyncMock())
    return service


@pytest.mark.asyncio
async def test_get_player_progression_empty_matches(mock_isolated_service):
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=[])
    mock_isolated_service.list_coaching_reports = AsyncMock(return_value=[])

    res = await mock_isolated_service.get_player_progression("TenZ", "SEN")
    assert res["game_name"] == "TenZ"
    assert res["tag_line"] == "SEN"
    assert res["total_matches_analyzed"] == 0
    assert res["total_reports_generated"] == 0
    assert res["kd_metric"]["trend"] == "insufficient_data"
    assert res["win_rate_metric"]["trend"] == "insufficient_data"
    assert "No hay partidas recientes" in res["trajectory_narrative"]
    assert res["active_focus_areas"] == []
    assert res["resolved_focus_areas"] == []
    assert res["kd_metric"]["current"] is None
    assert res["win_rate_metric"]["current"] is None


@pytest.mark.asyncio
async def test_progression_uses_v2_priority_and_does_not_resolve_on_absence(
    mock_isolated_service,
):
    """Catches textual flaw filtering and treating omission as proven improvement."""
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=[])
    mock_isolated_service.list_coaching_reports = AsyncMock(
        return_value=[
            {
                "payload": {
                    "schema_version": 2,
                    "sample_matches": 1,
                    "grounded_priorities": [
                        {
                            "id": "combat.low_kd",
                            "area": "combat",
                            "conclusion": "K/D agregado 0.8",
                            "evidence": [
                                {
                                    "metric": "kd_ratio",
                                    "value": 0.8,
                                    "numerator": 8,
                                    "denominator": 10,
                                    "kind": "calculated_metric",
                                    "scope": "player_sample",
                                    "provenance": [
                                        {
                                            "match_id": "active",
                                            "kills": 8,
                                            "deaths": 10,
                                            "timestamp": "2026-01-03T10:00:00Z",
                                            "mode": "Competitive",
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                    "critical_flaws": [],
                }
            },
            {
                "payload": {
                    "schema_version": 2,
                    "grounded_priorities": [
                        {
                            "id": "economy.force_buy",
                            "area": "economy",
                            "conclusion": "Compra forzada",
                            "evidence": [{"metric": "force_buy_risk", "value": 1}],
                        }
                    ],
                }
            },
        ]
    )

    result = await mock_isolated_service.get_player_progression("Fixture", "T04")
    assert result["active_focus_areas"] == ["K/D agregado 0.8"]
    assert result["resolved_focus_areas"] == []
    assert any(
        item["status"] == "not_evaluable" for item in result["focus_evaluations"]
    )


@pytest.mark.asyncio
async def test_progression_aggregates_kills_and_deaths_instead_of_ratios(
    mock_isolated_service,
):
    """Catches a simple average of per-match K/D ratios."""
    mock_isolated_service.get_recent_matches = AsyncMock(
        return_value=[
            PlayerMatch(
                match_id="a",
                map_name="Ascent",
                mode="Competitive",
                timestamp=1,
                result="Victory",
                kills=2,
                deaths=1,
                assists=0,
                agent_name="Jett",
            ),
            PlayerMatch(
                match_id="b",
                map_name="Bind",
                mode="Competitive",
                timestamp=2,
                result="Defeat",
                kills=20,
                deaths=20,
                assists=0,
                agent_name="Jett",
            ),
        ]
    )
    mock_isolated_service.list_coaching_reports = AsyncMock(return_value=[])
    result = await mock_isolated_service.get_player_progression(
        "Fixture", "T04", region="eu"
    )
    assert result["kd_metric"]["historical_avg"] == 1.05
    assert result["agent_trends"]["Jett"]["avg_kd"] == 1.05


@pytest.mark.asyncio
async def test_progression_zero_deaths_has_undefined_kd(mock_isolated_service):
    """Catches substituting one death when the actual denominator is zero."""
    mock_isolated_service.get_recent_matches = AsyncMock(
        return_value=[
            PlayerMatch(
                match_id="a",
                map_name="Ascent",
                mode="Competitive",
                timestamp=1,
                result="Victory",
                kills=5,
                deaths=0,
                assists=1,
                agent_name="Jett",
            ),
        ]
    )
    mock_isolated_service.list_coaching_reports = AsyncMock(return_value=[])
    result = await mock_isolated_service.get_player_progression(
        "Fixture", "T04", region="eu"
    )
    assert result["kd_metric"]["current"] is None
    assert result["kd_metric"]["data_points"][0]["value"] is None
    assert result["agent_trends"]["Jett"]["avg_kd"] is None
    assert "K/D indefinido" in result["trajectory_narrative"]


@pytest.mark.asyncio
async def test_two_matches_do_not_claim_a_consolidated_trend(mock_isolated_service):
    mock_isolated_service.get_recent_matches = AsyncMock(
        return_value=[
            PlayerMatch(
                match_id="a",
                map_name="Ascent",
                mode="Competitive",
                timestamp=1,
                result="Defeat",
                kills=5,
                deaths=10,
                assists=0,
                agent_name="Jett",
            ),
            PlayerMatch(
                match_id="b",
                map_name="Bind",
                mode="Competitive",
                timestamp=2,
                result="Victory",
                kills=15,
                deaths=10,
                assists=0,
                agent_name="Jett",
            ),
        ]
    )
    mock_isolated_service.list_coaching_reports = AsyncMock(return_value=[])
    result = await mock_isolated_service.get_player_progression(
        "Fixture", "T04", region="eu"
    )
    assert result["kd_metric"]["trend"] == "insufficient_data"
    assert result["win_rate_metric"]["trend"] == "insufficient_data"
    assert "muestra insuficiente" in result["trajectory_narrative"].lower()


@pytest.mark.asyncio
async def test_four_matches_with_zero_death_baseline_do_not_claim_stable_kd(
    mock_isolated_service,
):
    matches = _sample_matches("improving")
    matches[0].deaths = 0
    matches[1].deaths = 0
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=matches)
    mock_isolated_service.list_coaching_reports = AsyncMock(return_value=[])
    result = await mock_isolated_service.get_player_progression(
        "Fixture", "T04", region="eu"
    )
    assert result["kd_metric"]["trend"] == "insufficient_data"
    assert result["kd_metric"]["change_pct"] is None
    assert "base comparable" in result["trajectory_narrative"]


@pytest.mark.asyncio
async def test_progression_resolves_only_with_a_comparable_later_metric(
    mock_isolated_service,
):
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=[])
    mock_isolated_service.list_coaching_reports = AsyncMock(
        return_value=[
            {
                "payload": {
                    "schema_version": 2,
                    "sample_matches": 1,
                    "aggregate_metrics": {"kd_ratio": 1.1},
                    "evidence": [
                        {
                            "metric": "kd_ratio",
                            "kind": "calculated_metric",
                            "scope": "player_sample",
                            "value": 1.1,
                            "numerator": 11,
                            "denominator": 10,
                            "provenance": [
                                {
                                    "match_id": "new",
                                    "kills": 11,
                                    "deaths": 10,
                                    "timestamp": "2026-01-02T10:00:00Z",
                                    "mode": "Competitive",
                                }
                            ],
                        }
                    ],
                    "grounded_priorities": [],
                }
            },
            {
                "payload": {
                    "schema_version": 2,
                    "sample_matches": 1,
                    "grounded_priorities": [
                        {
                            "id": "combat.low_kd",
                            "area": "combat",
                            "conclusion": "K/D agregado 0.8",
                            "evidence": [
                                {
                                    "metric": "kd_ratio",
                                    "kind": "calculated_metric",
                                    "scope": "player_sample",
                                    "value": 0.8,
                                    "numerator": 8,
                                    "denominator": 10,
                                    "provenance": [
                                        {
                                            "match_id": "old",
                                            "kills": 8,
                                            "deaths": 10,
                                            "timestamp": "2026-01-01T10:00:00Z",
                                            "mode": "Competitive",
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                }
            },
        ]
    )
    result = await mock_isolated_service.get_player_progression("Fixture", "T04")
    assert result["resolved_focus_areas"] == ["K/D agregado 0.8"]
    assert any(item["status"] == "resolved" for item in result["focus_evaluations"])
    mock_isolated_service.list_coaching_reports.return_value[0]["payload"][
        "evidence"
    ] = []
    result_without_source = await mock_isolated_service.get_player_progression(
        "Fixture", "T04"
    )
    assert result_without_source["resolved_focus_areas"] == []
    mock_isolated_service.list_coaching_reports.return_value[0]["payload"][
        "evidence"
    ] = [
        {
            "metric": "kd_ratio",
            "kind": "calculated_metric",
            "scope": "player_sample",
            "value": 1.1,
            "numerator": 11,
            "denominator": 10,
            "provenance": [{"match_id": "new", "kills": 10, "deaths": 10}],
        }
    ]
    result_with_mismatched_counts = await mock_isolated_service.get_player_progression(
        "Fixture", "T04"
    )
    assert result_with_mismatched_counts["resolved_focus_areas"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("old_kills", "old_deaths", "new_kills", "new_deaths", "resolved"),
    [(43, 48, 9, 10, True), (89, 100, 90, 100, True), (89, 100, 43, 48, False)],
)
async def test_focus_resolution_uses_exact_kd_threshold(
    mock_isolated_service, old_kills, old_deaths, new_kills, new_deaths, resolved
):
    def evidence(match_id, kills, deaths):
        return {
            "metric": "kd_ratio",
            "kind": "calculated_metric",
            "scope": "player_sample",
            "value": round(kills / deaths, 2),
            "numerator": kills,
            "denominator": deaths,
            "provenance": [
                {
                    "match_id": match_id,
                    "kills": kills,
                    "deaths": deaths,
                    "timestamp": (
                        "2026-01-02T10:00:00Z"
                        if match_id == "new"
                        else "2026-01-01T10:00:00Z"
                    ),
                    "mode": "Competitive",
                }
            ],
        }

    mock_isolated_service.get_recent_matches = AsyncMock(return_value=[])
    mock_isolated_service.list_coaching_reports = AsyncMock(
        return_value=[
            {
                "payload": {
                    "schema_version": 2,
                    "sample_matches": 1,
                    "evidence": [evidence("new", new_kills, new_deaths)],
                    "grounded_priorities": [],
                }
            },
            {
                "payload": {
                    "schema_version": 2,
                    "sample_matches": 1,
                    "grounded_priorities": [
                        {
                            "id": "combat.low_kd",
                            "conclusion": "Prioridad anterior",
                            "evidence": [evidence("old", old_kills, old_deaths)],
                        }
                    ],
                }
            },
        ]
    )
    result = await mock_isolated_service.get_player_progression("Fixture", "T04")
    assert bool(result["resolved_focus_areas"]) is resolved
    assert (
        len(
            [
                item
                for item in result["focus_evaluations"]
                if item["id"] == "combat.low_kd"
            ]
        )
        == 1
    )
    if not resolved:
        assert result["focus_evaluations"][0]["status"] == "not_evaluable"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "new_timestamp,new_id,new_mode,expected",
    [
        ("2026-01-02T10:00:00Z", "new", "Competitive", "resolved"),
        ("2026-01-01T10:00:00Z", "new", "Competitive", "not_evaluable"),
        ("2025-12-31T10:00:00Z", "new", "Competitive", "not_evaluable"),
        ("2026-01-02T10:00:00Z", "old", "Competitive", "not_evaluable"),
        (None, "new", "Competitive", "not_evaluable"),
        ("not-a-date", "new", "Competitive", "not_evaluable"),
        ("2026-01-02T10:00:00Z", "new", "Unrated", "not_evaluable"),
    ],
)
async def test_focus_resolution_requires_later_disjoint_compatible_sample(
    mock_isolated_service, new_timestamp, new_id, new_mode, expected
):
    def metric(match_id, timestamp, mode, kills, deaths):
        return {
            "kind": "calculated_metric",
            "metric": "kd_ratio",
            "scope": "player_sample",
            "value": round(kills / deaths, 2),
            "numerator": kills,
            "denominator": deaths,
            "provenance": [
                {
                    "match_id": match_id,
                    "timestamp": timestamp,
                    "mode": mode,
                    "kills": kills,
                    "deaths": deaths,
                }
            ],
        }

    mock_isolated_service.get_recent_matches = AsyncMock(return_value=[])
    mock_isolated_service.list_coaching_reports = AsyncMock(
        return_value=[
            {
                "payload": {
                    "schema_version": 2,
                    "sample_matches": 1,
                    "evidence": [metric(new_id, new_timestamp, new_mode, 9, 10)],
                    "grounded_priorities": [],
                }
            },
            {
                "payload": {
                    "schema_version": 2,
                    "sample_matches": 1,
                    "grounded_priorities": [
                        {
                            "id": "combat.low_kd",
                            "conclusion": "Prioridad",
                            "evidence": [
                                metric(
                                    "old", "2026-01-01T10:00:00Z", "Competitive", 8, 10
                                )
                            ],
                        }
                    ],
                }
            },
        ]
    )
    result = await mock_isolated_service.get_player_progression("Fixture", "T04")
    assert result["focus_evaluations"][0]["status"] == expected
    assert (
        len(
            [
                item
                for item in result["focus_evaluations"]
                if item["id"] == "combat.low_kd"
            ]
        )
        == 1
    )


@pytest.mark.asyncio
async def test_partially_overlapping_windows_do_not_resolve(mock_isolated_service):
    def metric(ids, timestamps, kills):
        return {
            "kind": "calculated_metric",
            "metric": "kd_ratio",
            "scope": "player_sample",
            "value": round(sum(kills) / 20, 2),
            "numerator": sum(kills),
            "denominator": 20,
            "provenance": [
                {
                    "match_id": match_id,
                    "timestamp": timestamp,
                    "mode": "Competitive",
                    "kills": count,
                    "deaths": 10,
                }
                for match_id, timestamp, count in zip(
                    ids, timestamps, kills, strict=True
                )
            ],
        }

    old = metric(["a", "b"], ["2026-01-01T10:00:00Z", "2026-01-02T10:00:00Z"], [8, 8])
    new = metric(["b", "c"], ["2026-01-02T10:00:00Z", "2026-01-03T10:00:00Z"], [8, 12])
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=[])
    mock_isolated_service.list_coaching_reports = AsyncMock(
        return_value=[
            {
                "payload": {
                    "schema_version": 2,
                    "sample_matches": 2,
                    "evidence": [new],
                    "grounded_priorities": [],
                }
            },
            {
                "payload": {
                    "schema_version": 2,
                    "sample_matches": 2,
                    "grounded_priorities": [
                        {
                            "id": "combat.low_kd",
                            "conclusion": "Prioridad",
                            "evidence": [old],
                        }
                    ],
                }
            },
        ]
    )
    result = await mock_isolated_service.get_player_progression("Fixture", "T04")
    assert result["resolved_focus_areas"] == []
    assert result["focus_evaluations"][0]["status"] == "not_evaluable"


@pytest.mark.asyncio
async def test_historical_priorities_without_modern_evidence_are_unverifiable(
    mock_isolated_service,
):
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=[])
    mock_isolated_service.list_coaching_reports = AsyncMock(
        return_value=[
            {
                "payload": {
                    "schema_version": 1,
                    "critical_flaws": ["Texto histórico"],
                    "grounded_priorities": [
                        {
                            "area": "combat",
                            "conclusion": "Texto histórico",
                            "evidence": [{"metric": "kd_ratio", "value": 0.8}],
                        }
                    ],
                }
            }
        ]
    )
    result = await mock_isolated_service.get_player_progression("Fixture", "T04")
    assert result["active_focus_areas"] == []
    assert result["resolved_focus_areas"] == []
    assert [item["status"] for item in result["focus_evaluations"]] == [
        "historical_unverifiable"
    ]


@pytest.mark.asyncio
async def test_incomplete_v2_priority_is_not_a_modern_active_focus(
    mock_isolated_service,
):
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=[])
    mock_isolated_service.list_coaching_reports = AsyncMock(
        return_value=[
            {
                "payload": {
                    "schema_version": 2,
                    "sample_matches": 1,
                    "grounded_priorities": [
                        {
                            "id": "combat.low_kd",
                            "area": "combat",
                            "conclusion": "Unverified",
                            "evidence": [
                                {
                                    "metric": "kd_ratio",
                                    "value": 0.8,
                                    "numerator": 8,
                                    "denominator": 10,
                                }
                            ],
                        }
                    ],
                }
            }
        ]
    )
    result = await mock_isolated_service.get_player_progression("Fixture", "T04")
    assert result["active_focus_areas"] == []
    assert result["resolved_focus_areas"] == []
    assert [item["status"] for item in result["focus_evaluations"]] == [
        "historical_unverifiable"
    ]


@pytest.mark.asyncio
async def test_progression_does_not_call_missing_metric_evaluated(
    mock_isolated_service,
):
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=[])
    mock_isolated_service.list_coaching_reports = AsyncMock(
        return_value=[
            {
                "payload": {
                    "schema_version": 2,
                    "sample_matches": 5,
                    "aggregate_metrics": {"kd_ratio": None},
                    "grounded_priorities": [],
                }
            },
        ]
    )
    result = await mock_isolated_service.get_player_progression("Fixture", "T04")
    assert not any(
        item["status"] == "evaluated" for item in result["focus_evaluations"]
    )


@pytest.mark.asyncio
async def test_regional_progression_omits_unscoped_headshot_stats(
    mock_isolated_service,
):
    mock_isolated_service.get_recent_matches = AsyncMock(
        return_value=_sample_matches("improving")
    )
    mock_isolated_service.list_coaching_reports = AsyncMock(return_value=[])
    mock_isolated_service.get_stats_overview = AsyncMock(
        return_value=PlayerStatsOverview(
            kills=10, deaths=5, assists=2, kd_ratio=2.0, win_pct=50.0, headshot_pct=77.0
        )
    )
    result = await mock_isolated_service.get_player_progression(
        "Alpha", "TEST", region="eu"
    )
    assert result["headshot_metric"] is None
    mock_isolated_service.get_stats_overview.assert_not_awaited()


@pytest.mark.asyncio
async def test_regional_progression_and_sync_propagate_wrong_region(
    mock_isolated_service,
):
    mock_isolated_service.get_recent_matches = AsyncMock(
        side_effect=PlayerNotFoundError("Wrong region")
    )
    mock_isolated_service.list_coaching_reports = AsyncMock(return_value=[])
    with pytest.raises(PlayerNotFoundError):
        await mock_isolated_service.get_player_progression("Alpha", "TEST", region="na")
    with pytest.raises(PlayerNotFoundError):
        await mock_isolated_service.sync_player_coaching("Alpha", "TEST", region="na")


@pytest.mark.asyncio
async def test_regional_progression_does_not_hide_unexpected_history_failure(
    mock_isolated_service,
):
    mock_isolated_service.get_recent_matches = AsyncMock(
        side_effect=RuntimeError("history failure")
    )
    with pytest.raises(RuntimeError, match="history failure"):
        await mock_isolated_service.get_player_progression(
            "Fixture", "T04", region="eu"
        )


@pytest.mark.asyncio
async def test_regional_sync_does_not_hide_unexpected_history_failure(
    mock_isolated_service,
):
    mock_isolated_service.get_recent_matches = AsyncMock(
        side_effect=RuntimeError("history failure")
    )
    with pytest.raises(RuntimeError, match="history failure"):
        await mock_isolated_service.sync_player_coaching("Fixture", "T04", region="eu")


@pytest.mark.asyncio
async def test_get_player_progression_improving_trend(mock_isolated_service):
    matches = _sample_matches("improving")
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=matches)
    mock_isolated_service.list_coaching_reports = AsyncMock(return_value=[])
    mock_isolated_service.get_stats_overview = AsyncMock(
        return_value=PlayerStatsOverview(
            kills=53,
            deaths=42,
            assists=14,
            kd_ratio=1.26,
            win_pct=50.0,
            headshot_pct=26.5,
        )
    )

    res = await mock_isolated_service.get_player_progression("TenZ", "SEN")
    assert res["total_matches_analyzed"] == 4
    assert res["kd_metric"]["trend"] == "improving"
    assert res["kd_metric"]["change_pct"] > 0
    assert res["win_rate_metric"]["trend"] == "improving"
    assert res["headshot_metric"]["current"] == 26.5
    assert "Omen" in res["agent_trends"]
    assert res["agent_trends"]["Omen"]["win_pct"] == 100.0
    assert "ascendente" in res["trajectory_narrative"]
    assert "porcentaje de victorias" in res["trajectory_narrative"]


@pytest.mark.asyncio
async def test_get_player_progression_declining_trend(mock_isolated_service):
    matches = _sample_matches("declining")
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=matches)
    mock_isolated_service.list_coaching_reports = AsyncMock(return_value=[])
    mock_isolated_service.get_stats_overview = AsyncMock(
        return_value=PlayerStatsOverview(
            kills=54,
            deaths=46,
            assists=10,
            kd_ratio=1.17,
            win_pct=50.0,
            headshot_pct=18.0,
        )
    )

    res = await mock_isolated_service.get_player_progression("Chronicle", "FNC")
    assert res["kd_metric"]["trend"] == "declining"
    assert res["win_rate_metric"]["trend"] == "declining"
    assert res["kd_metric"]["change_pct"] < 0
    assert "descendente" in res["trajectory_narrative"]


@pytest.mark.asyncio
async def test_progression_stable_narrative_is_spanish(mock_isolated_service):
    matches = _sample_matches("improving")
    for match in matches:
        match.kills = 10
        match.deaths = 10
        match.result = "Victory"
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=matches)
    mock_isolated_service.list_coaching_reports = AsyncMock(return_value=[])
    result = await mock_isolated_service.get_player_progression(
        "Fixture", "T04", region="eu"
    )
    assert result["kd_metric"]["trend"] == "stable"
    assert result["win_rate_metric"]["trend"] == "stable"
    assert "estable" in result["trajectory_narrative"]
    assert "100.0%" in result["trajectory_narrative"]


@pytest.mark.asyncio
async def test_get_player_progression_does_not_promote_legacy_weaknesses(
    mock_isolated_service,
):
    matches = _sample_matches("improving")
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=matches)
    mock_isolated_service.get_stats_overview = AsyncMock(
        return_value=PlayerStatsOverview(
            kills=53,
            deaths=42,
            assists=14,
            kd_ratio=1.26,
            win_pct=50.0,
            headshot_pct=25.0,
        )
    )
    mock_isolated_service.list_coaching_reports = AsyncMock(
        return_value=[
            {
                "id": "rep-latest",
                "payload": {
                    "critical_weaknesses": ["Crosshair Placement"],
                },
            },
            {
                "id": "rep-older",
                "payload": {
                    "critical_weaknesses": [
                        "Crosshair Placement",
                        "Ultimate Economy",
                    ],
                },
            },
        ]
    )

    res = await mock_isolated_service.get_player_progression("Boaster", "FNC")
    assert res["active_focus_areas"] == []
    assert res["resolved_focus_areas"] == []
    assert any(
        item["status"] == "historical_unverifiable" for item in res["focus_evaluations"]
    )


@pytest.mark.asyncio
async def test_progression_does_not_promote_legacy_critical_flaws(
    mock_isolated_service,
):
    """Verify that progression correctly extracts critical_flaws as
    generated by ReportWriter.
    """
    matches = _sample_matches("improving")
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=matches)
    mock_isolated_service.list_coaching_reports = AsyncMock(
        return_value=[
            {
                "id": "rep-latest",
                "payload": {
                    "critical_flaws": ["Combate: Tomar duelos aislados"],
                },
            },
            {
                "id": "rep-older",
                "payload": {
                    "critical_flaws": [
                        "Combate: Tomar duelos aislados",
                        "Economía: Forzar compra en ronda 3",
                    ],
                },
            },
        ]
    )

    res = await mock_isolated_service.get_player_progression("Boaster", "FNC")
    assert res["active_focus_areas"] == []
    assert res["resolved_focus_areas"] == []
    assert "First Duel Conversion" not in res["active_focus_areas"]


@pytest.mark.asyncio
async def test_progression_keeps_legacy_flaws_unverified_without_recent_matches(
    mock_isolated_service,
):
    """Verify that progression extracts flaws from reports even when
    matches is empty.
    """
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=[])
    mock_isolated_service.list_coaching_reports = AsyncMock(
        return_value=[
            {
                "id": "rep-latest",
                "payload": {
                    "critical_flaws": ["Combate: Tomar duelos aislados"],
                },
            },
            {
                "id": "rep-older",
                "payload": {
                    "critical_flaws": [
                        "Combate: Tomar duelos aislados",
                        "Economía: Forzar compra en ronda 3",
                    ],
                },
            },
        ]
    )

    res = await mock_isolated_service.get_player_progression("Boaster", "FNC")
    assert res["total_matches_analyzed"] == 0
    assert res["total_reports_generated"] == 2
    assert res["active_focus_areas"] == []
    assert res["resolved_focus_areas"] == []


@pytest.mark.asyncio
async def test_progression_empty_when_reports_have_no_flaws_or_disclaimers(
    mock_isolated_service,
):
    """When coaching reports contain empty critical flaws or disclaimer text,
    active_focus_areas and resolved_focus_areas must remain empty lists.
    """
    matches = _sample_matches("improving")
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=matches)
    mock_isolated_service.list_coaching_reports = AsyncMock(
        return_value=[
            {
                "id": "rep-clean-1",
                "payload": {
                    "critical_flaws": [],
                },
            },
            {
                "id": "rep-clean-2",
                "payload": {
                    "critical_flaws": [
                        "No se detectaron fallos críticos con la información "
                        "disponible."
                    ],
                },
            },
        ]
    )

    res = await mock_isolated_service.get_player_progression("Boaster", "FNC")
    assert res["active_focus_areas"] == []
    assert res["resolved_focus_areas"] == []


@pytest.mark.asyncio
async def test_progression_without_recent_matches_filters_disclaimers(
    mock_isolated_service,
):
    """When a player has no recent matches, disclaimers like 'No se detectaron
    fallos críticos...' must be filtered out so active_focus_areas is empty.
    """
    mock_isolated_service.get_recent_matches = AsyncMock(return_value=[])
    mock_isolated_service.list_coaching_reports = AsyncMock(
        return_value=[
            {
                "id": "rep-clean-1",
                "payload": {
                    "critical_flaws": [
                        "No se detectaron fallos críticos con la información "
                        "disponible."
                    ],
                },
            },
        ]
    )

    res = await mock_isolated_service.get_player_progression("Boaster", "FNC")
    assert res["total_matches_analyzed"] == 0
    assert res["active_focus_areas"] == []
    assert res["resolved_focus_areas"] == []


def test_get_player_progression_api_endpoint():
    from backend.app.dependencies.auth_deps import get_current_user

    mock_svc = AsyncMock()
    mock_svc.get_player_progression.return_value = {
        "game_name": "Derke",
        "tag_line": "VITALITY",
        "total_matches_analyzed": 5,
        "total_reports_generated": 2,
        "kd_metric": {
            "name": "K/D Ratio",
            "current": 1.45,
            "historical_avg": 1.20,
            "trend": "improving",
            "change_pct": 20.8,
            "data_points": [{"timestamp": 12345, "value": 1.45}],
        },
        "headshot_metric": {
            "name": "Headshot %",
            "current": 32.0,
            "historical_avg": 32.0,
            "trend": "stable",
            "change_pct": 0.0,
            "data_points": [{"timestamp": 12345, "value": 32.0}],
        },
        "win_rate_metric": {
            "name": "Win Rate %",
            "current": 60.0,
            "historical_avg": 50.0,
            "trend": "improving",
            "change_pct": 10.0,
            "data_points": [{"timestamp": 12345, "value": 100.0}],
        },
        "resolved_focus_areas": ["First Bullet Accuracy"],
        "active_focus_areas": ["Post-Plant Positioning"],
        "agent_trends": {
            "Jett": {"matches_played": 5, "win_pct": 60.0, "avg_kd": 1.45}
        },
        "trajectory_narrative": "Derke is trending positively.",
    }

    mock_svc.has_active_link.return_value = True
    app.dependency_overrides[get_player_service] = lambda: mock_svc
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "synthetic-user",
        "email": "test@example.invalid",
        "is_active": True,
    }
    try:
        with TestClient(app) as client:
            res = client.get("/players/Derke/VITALITY/progression?region=na")
            assert res.status_code == 200
            data = res.json()
            assert data["game_name"] == "Derke"
            assert data["kd_metric"]["trend"] == "improving"
            assert data["resolved_focus_areas"] == ["First Bullet Accuracy"]
            mock_svc.get_player_progression.assert_awaited_once_with(
                "Derke",
                "VITALITY",
                region="na",
                user_id="synthetic-user",
                include_recent_matches=True,
            )
    finally:
        app.dependency_overrides.clear()


def test_get_player_progression_api_error_mappings():
    from backend.app.dependencies.auth_deps import get_current_user

    mock_svc = AsyncMock()
    mock_svc.get_player_progression.side_effect = PlayerNotFoundError(
        "Player not found"
    )
    app.dependency_overrides[get_player_service] = lambda: mock_svc
    app.dependency_overrides[get_current_user] = lambda: {
        "id": "synthetic-user",
        "email": "test@example.invalid",
        "is_active": True,
    }
    try:
        with TestClient(app) as client:
            res = client.get("/players/Unknown/000/progression")
            assert res.status_code == 404

        mock_svc.get_player_progression.side_effect = PlayerServiceUnavailableError(
            "Service down"
        )
        with TestClient(app) as client:
            res = client.get("/players/Unknown/000/progression")
            assert res.status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_sync_player_api_endpoint():
    mock_svc = AsyncMock()
    mock_svc.sync_player_coaching.return_value = {
        "synced": True,
        "game_name": "TenZ",
        "tag_line": "SEN",
        "new_report_generated": True,
        "report_id": "rep-xyz",
        "matches_synced": 5,
        "synced_at": "2026-10-08T10:00:00Z",
    }
    from backend.app.dependencies.auth_deps import get_current_user

    app.dependency_overrides[get_player_service] = lambda: mock_svc
    try:
        with TestClient(app) as client:
            # 1. Unauthenticated -> 401
            assert client.post("/players/TenZ/SEN/sync?region=na").status_code == 401

            # 2. Authenticated -> 200
            app.dependency_overrides[get_current_user] = lambda: {
                "id": "u-sync",
                "email": "sync@test.com",
                "is_active": True,
                "is_admin": False,
            }
            res = client.post("/players/TenZ/SEN/sync?region=na")
            assert res.status_code == 200
            data = res.json()
            assert data["synced"] is True
            assert data["new_report_generated"] is True
            assert data["report_id"] == "rep-xyz"
            mock_svc.sync_player_coaching.assert_awaited_once_with(
                "TenZ", "SEN", region="na", user_id="u-sync"
            )
    finally:
        app.dependency_overrides.clear()


def test_system_sync_tracked_accounts_endpoint():
    from backend.app.dependencies.auth_deps import get_current_user

    mock_svc = AsyncMock()
    mock_svc.sync_all_tracked_accounts.return_value = {
        "synced_accounts_count": 2,
        "details": [{"game_name": "A", "tag_line": "1", "synced": True}],
    }
    app.dependency_overrides[get_player_service] = lambda: mock_svc
    try:
        with TestClient(app) as client:
            # 1. Unauthenticated -> 401
            assert client.post("/system/coaching/sync-tracked").status_code == 401

            # 2. Non-admin -> 403
            app.dependency_overrides[get_current_user] = lambda: {
                "id": "u-regular",
                "email": "regular@test.com",
                "is_active": True,
                "is_admin": False,
            }
            assert client.post("/system/coaching/sync-tracked").status_code == 403

            # 3. Admin -> 200
            app.dependency_overrides[get_current_user] = lambda: {
                "id": "u-admin",
                "email": "admin@test.com",
                "is_active": True,
                "is_admin": True,
            }
            res = client.post("/system/coaching/sync-tracked")
            assert res.status_code == 200
            data = res.json()
            assert data["synced_accounts_count"] == 2
            assert len(data["details"]) == 1
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_persistent_sync_tracked_accounts_flow(storage_database):
    config, engine, url = storage_database
    command.upgrade(config, "head")

    store = SQLPlayerStore(url, ttl_seconds=300, test_mode=True)
    try:
        # Create users and link accounts
        user1 = store.create_user("test1@example.com", "hashed_pwd1")
        user2 = store.create_user("test2@example.com", "hashed_pwd2")
        acc1 = store.link_player_account(
            user1["id"], "PlayerOne", "EU1", region="eu", is_primary=True
        )
        store.link_player_account(
            user2["id"], "PlayerTwo", "NA1", region="na", is_primary=True
        )

        assert acc1["last_synced_at"] is None

        # Verify get_tracked_accounts
        tracked = store.get_tracked_accounts()
        assert len(tracked) == 2
        names = {t["game_name"] for t in tracked}
        assert names == {"PlayerOne", "PlayerTwo"}

        # Update sync time
        updated = store.update_account_sync_time("PlayerOne", "EU1")
        assert updated is True

        # Check DB that last_synced_at is recorded
        with Session(engine) as session:
            record = session.scalar(
                select(LinkedAccountRecord).where(
                    LinkedAccountRecord.game_name == "PlayerOne"
                )
            )
            assert record is not None
            assert record.last_synced_at is not None

        # Test PersistentPlayerService.sync_all_tracked_accounts
        service = PersistentPlayerService(
            store=store,
            riot_provider=AsyncMock(),
            henrik_provider=AsyncMock(),
            tracker_provider=AsyncMock(),
        )
        service.get_recent_matches = AsyncMock(return_value=[])
        service.list_coaching_reports = AsyncMock(return_value=[])

        sync_summary = await service.sync_all_tracked_accounts()
        assert sync_summary["synced_accounts_count"] == 2
        assert len(sync_summary["details"]) == 2
    finally:
        store.close()


@pytest.mark.asyncio
async def test_batch_sync_preserves_each_owner_and_region():
    store = MagicMock()
    store.get_tracked_accounts.return_value = [
        {
            "user_id": "owner-a",
            "game_name": "Fixture",
            "tag_line": "T04",
            "region": "eu",
        },
        {
            "user_id": "owner-b",
            "game_name": "Fixture",
            "tag_line": "T04",
            "region": "na",
        },
    ]
    service = PersistentPlayerService(store=store)
    service.sync_player_coaching = AsyncMock(return_value={"synced": True})
    result = await service.sync_all_tracked_accounts()
    assert result["synced_accounts_count"] == 2
    assert service.sync_player_coaching.await_args_list == [
        call("Fixture", "T04", region="eu", user_id="owner-a"),
        call("Fixture", "T04", region="na", user_id="owner-b"),
    ]


@pytest.mark.asyncio
async def test_batch_sync_rejects_missing_owner():
    store = MagicMock()
    store.get_tracked_accounts.return_value = [
        {"game_name": "Fixture", "tag_line": "T04", "region": "eu"}
    ]
    service = PersistentPlayerService(store=store)
    service.sync_player_coaching = AsyncMock()
    result = await service.sync_all_tracked_accounts()
    assert result["details"][0]["synced"] is False
    service.sync_player_coaching.assert_not_awaited()


def test_sync_timestamp_is_scoped_to_owner_and_region(storage_database):
    config, _, url = storage_database
    command.upgrade(config, "head")
    store = SQLPlayerStore(url, ttl_seconds=300, test_mode=True)
    try:
        owner_a = store.create_user("owner-a@example.invalid", "hash-a")
        owner_b = store.create_user("owner-b@example.invalid", "hash-b")
        store.link_player_account(
            owner_a["id"], "Fixture", "T04", region="eu", is_primary=True
        )
        store.link_player_account(
            owner_b["id"], "Fixture", "T04", region="na", is_primary=True
        )
        assert store.update_account_sync_time("Fixture", "T04", owner_a["id"], "eu")
        accounts = {item["user_id"]: item for item in store.get_tracked_accounts()}
        assert accounts[owner_a["id"]]["last_synced_at"] is not None
        assert accounts[owner_b["id"]]["last_synced_at"] is None
    finally:
        store.close()


@pytest.mark.asyncio
async def test_batch_sync_persists_reports_for_each_owner_without_cross_read(
    storage_database,
):
    config, _, url = storage_database
    command.upgrade(config, "head")
    store = SQLPlayerStore(url, ttl_seconds=300, test_mode=True)
    try:
        owner_a = store.create_user("sync-a@example.invalid", "hash-a")
        owner_b = store.create_user("sync-b@example.invalid", "hash-b")
        for owner, region in ((owner_a, "eu"), (owner_b, "na")):
            store.link_player_account(
                owner["id"], "Fixture", "T04", region=region, is_primary=True
            )
        service = PersistentPlayerService(store=store)
        service.get_recent_matches = AsyncMock(
            return_value=[
                PlayerMatch(
                    match_id="synthetic",
                    map_name="Ascent",
                    mode="Competitive",
                    timestamp="2026-12-01T10:00:00Z",
                    result="Defeat",
                    kills=8,
                    deaths=10,
                    assists=2,
                    agent_name="Jett",
                    provider="henrik",
                )
            ]
        )
        result = await service.sync_all_tracked_accounts()
        assert result["synced_accounts_count"] == 2
        assert all(item["new_report_generated"] for item in result["details"])
        reports_a = await service.list_coaching_reports(
            "Fixture", "T04", region="eu", user_id=owner_a["id"]
        )
        reports_b = await service.list_coaching_reports(
            "Fixture", "T04", region="na", user_id=owner_b["id"]
        )
        assert len(reports_a) == len(reports_b) == 1
        assert reports_a[0]["id"] != reports_b[0]["id"]
        assert (
            await service.get_coaching_report(
                reports_a[0]["id"],
                game_name="Fixture",
                tag_line="T04",
                region="eu",
                user_id=owner_b["id"],
            )
            is None
        )
        assert (
            await service.get_coaching_report(
                reports_b[0]["id"],
                game_name="Fixture",
                tag_line="T04",
                region="eu",
                user_id=owner_a["id"],
            )
            is None
        )
    finally:
        store.close()
