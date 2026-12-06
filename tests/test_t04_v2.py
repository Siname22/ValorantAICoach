"""T04 v2 contract checks through the production orchestration boundary."""

from unittest.mock import AsyncMock, patch

import pytest
from agents.orchestrator.agent import OrchestratorAgent
from agents.orchestrator.schema import OrchestratorInput
from agents.orchestrator.selection import _date, select_matches
from agents.report_writer.schema import V2ReportOutput
from agents.shared.context import AgentContext
from backend.app.services.player_service import PlayerService
from pydantic import ValidationError


def match(match_id, timestamp, agent, kills, deaths, *, mode="Competitive"):
    return {
        "match_id": match_id,
        "timestamp": timestamp,
        "mode": mode,
        "map_name": "Ascent",
        "provider": "henrik",
        "result": "Defeat",
        "agent_name": agent,
        "kills": kills,
        "deaths": deaths,
        "assists": 1,
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("matches", "reason", "summary"),
    [
        ([], "no_matches_available", "No hay partidas disponibles para analizar."),
        (
            [
                match(
                    f"noneligible-{i}",
                    f"2026-12-0{i}T10:00:00Z",
                    "Jett",
                    8,
                    10,
                    mode="Deathmatch",
                )
                for i in range(1, 6)
            ],
            "no_eligible_matches",
            "No hay partidas elegibles",
        ),
    ],
)
async def test_empty_and_ineligible_history_have_distinct_abstention(
    matches, reason, summary
):
    report = (
        await OrchestratorAgent().run(
            OrchestratorInput(game_name="Fixture", tag_line="T04", matches=matches),
            AgentContext(),
        )
    ).report
    assert report is not None
    assert report["sample_metadata"]["fetched_matches"] == len(matches)
    assert report["sample_metadata"]["abstention_reason"] == reason
    assert report["executive_summary"].startswith(summary)
    assert any(item.get("reason") == reason for item in report["evidence"])
    assert report["grounded_priorities"] == []
    assert report["training_plan"] == []


def test_extreme_or_platform_rejected_timestamps_are_unknown_dates():
    with patch("agents.orchestrator.selection.datetime") as mocked_datetime:
        mocked_datetime.fromtimestamp.side_effect = OSError("out of range")
        assert _date(10**12) is None
    assert _date(-(10**12)) is None
    assert _date(1e20) is None
    assert _date(float("inf")) is None
    assert _date("2026-12-01T10:00:00Z") is not None
    assert _date(1764583200) is not None
    selected, metadata = select_matches(
        [
            match("valid", "2026-12-01T10:00:00Z", "Jett", 4, 5),
            match("bad", -(10**12), "Jett", 4, 5),
        ]
    )
    assert [item["match_id"] for item in selected] == ["valid"]
    assert metadata.excluded_matches[0].reason == "unknown_date"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kills", "deaths", "expected_priority"),
    [(43, 48, True), (9, 10, False), (89, 100, True), (90, 100, False), (4, 0, False)],
)
async def test_kd_priority_uses_exact_counts_before_display_rounding(
    kills, deaths, expected_priority
):
    report = (
        await OrchestratorAgent().run(
            OrchestratorInput(
                game_name="Fixture",
                tag_line="T04",
                matches=[
                    match("boundary", "2026-12-01T10:00:00Z", "Jett", kills, deaths)
                ],
            ),
            AgentContext(),
        )
    ).report
    assert report is not None
    assert bool(report["grounded_priorities"]) is expected_priority
    assert report["aggregate_metrics"]["kd_ratio"] == (
        round(kills / deaths, 2) if deaths else None
    )
    if kills == 43:
        assert "0.8958" in report["grounded_priorities"][0]["conclusion"]


@pytest.mark.asyncio
async def test_five_mixed_agent_matches_keep_aggregate_and_provenance():
    """Catches analyzing only the first match or assigning its agent to all five."""
    matches = [
        match("m1", "2026-12-01T10:00:00Z", "Jett", 4, 5),
        match("m2", "2026-12-02T10:00:00Z", "Sova", 2, 1),
        match("m3", "2026-12-03T10:00:00Z", "Jett", 0, 1),
        match("m4", "2026-12-04T10:00:00Z", "Sova", 1, 2),
        match("m5", "2026-12-05T10:00:00Z", "Jett", 1, 1),
    ]
    output = await OrchestratorAgent().run(
        OrchestratorInput(game_name="Fixture", tag_line="T04", matches=matches),
        AgentContext(),
    )

    report = output.report
    assert report is not None
    assert report["sample_matches"] == 5
    assert report["sample_metadata"]["analyzed_matches"] == 5
    assert report["aggregate_metrics"]["kd_ratio"] == 0.8
    priority = report["grounded_priorities"][0]
    assert priority["id"] == "combat.low_kd"
    evidence = priority["evidence"][0]
    assert (evidence["numerator"], evidence["denominator"]) == (8, 10)
    assert {item["match_id"] for item in evidence["provenance"]} == {
        "m1",
        "m2",
        "m3",
        "m4",
        "m5",
    }
    assert {item["agent_name"] for item in evidence["provenance"]} == {"Jett", "Sova"}
    assert {item["role"] for item in evidence["provenance"]} == {
        "Duelist",
        "Initiator",
    }
    assert all(item["area"] != "role" for item in report["grounded_priorities"])
    assert all(
        item["match_id"] in {"m1", "m2", "m3", "m4", "m5"}
        for item in evidence["provenance"]
    )


@pytest.mark.asyncio
async def test_selection_rejects_invalid_summaries_and_keeps_zero_death_undefined():
    """Catches invented ratios, remakes and missing dates entering the sample."""
    good = match("zero-deaths", "2026-12-05T10:00:00Z", "Jett", 4, 0)
    candidates = [
        good,
        match("zero-score", "2026-12-04T10:00:00Z", "Jett", 0, 0) | {"assists": 0},
        match("other-mode", "2026-12-03T10:00:00Z", "Sova", 4, 1, mode="Deathmatch"),
        match("no-date", "unknown", "Sova", 4, 1),
        match("remake", "2026-12-02T10:00:00Z", "Sova", 4, 1)
        | {"round_score": "2 - 1"},
        match("missing", "2026-12-01T10:00:00Z", "Sova", 4, 1) | {"kills": None},
    ]
    report = (
        await OrchestratorAgent().run(
            OrchestratorInput(game_name="Fixture", tag_line="T04", matches=candidates),
            AgentContext(),
        )
    ).report
    assert report is not None
    assert report["sample_matches"] == 1
    assert report["aggregate_metrics"]["kd_ratio"] is None
    assert report["grounded_priorities"] == []
    assert report["sample_metadata"]["abstention_reason"] == "aggregate_kd_undefined"
    assert report["sample_metadata"]["matches"][0]["match_id"] == "zero-deaths"
    assert {
        item["reason"] for item in report["sample_metadata"]["excluded_matches"]
    } == {
        "empty_scoreline",
        "excluded_mode",
        "unknown_date",
        "identifiable_remake",
        "missing_or_invalid_statistics",
    }


@pytest.mark.asyncio
async def test_five_summaries_without_rounds_abstain_from_economy():
    """Catches force-buy conclusions inferred from match scorelines."""
    matches = [
        match(f"m{i}", f"2026-12-0{i}T10:00:00Z", "Jett", 8, 10) for i in range(1, 6)
    ]
    report = (
        await OrchestratorAgent().run(
            OrchestratorInput(game_name="Fixture", tag_line="T04", matches=matches),
            AgentContext(),
        )
    ).report
    assert report is not None
    assert report["economy_status"] == "insufficient_data"
    assert all(item["area"] != "economy" for item in report["grounded_priorities"])
    assert any(
        item.get("area") == "economy" and item.get("status") == "insufficient_data"
        for item in report["evidence"]
    )


@pytest.mark.asyncio
async def test_report_uses_one_history_fetch_and_no_match_detail_call():
    """Catches provider-cost growth while expanding analysis to five summaries."""
    service = PlayerService()
    service.get_recent_matches = AsyncMock(return_value=[])
    service.get_rank = AsyncMock(side_effect=Exception("unavailable"))
    service.get_stats_overview = AsyncMock(
        return_value=type(
            "Stats", (), {"model_dump": lambda self: {"kills": 80, "deaths": 100}}
        )()
    )
    service.get_match = AsyncMock(side_effect=AssertionError("detail call forbidden"))
    report = await service.generate_coaching_report("Fixture", "T04", limit=5)
    assert report["sample_matches"] == 0
    assert report["grounded_priorities"] == []
    service.get_recent_matches.assert_awaited_once_with(
        "Fixture", "T04", region=None, limit=5
    )
    service.get_match.assert_not_awaited()
    service.get_rank.assert_not_awaited()
    service.get_stats_overview.assert_not_awaited()


@pytest.mark.asyncio
async def test_service_caps_internal_report_history_request_at_five():
    """Catches direct service callers increasing history retrieval beyond T04."""
    service = PlayerService()
    service.get_recent_matches = AsyncMock(return_value=[])
    await service.generate_coaching_report("Fixture", "T04", limit=20)
    service.get_recent_matches.assert_awaited_once_with(
        "Fixture", "T04", region=None, limit=5
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("count", [1, 2, 3, 4, 5])
async def test_reports_count_only_eligible_matches(count):
    matches = [
        match(f"m{i}", f"2026-12-0{i}T10:00:00Z", "Jett", 12, 10)
        for i in range(1, count + 1)
    ]
    report = (
        await OrchestratorAgent().run(
            OrchestratorInput(game_name="Fixture", tag_line="T04", matches=matches),
            AgentContext(),
        )
    ).report
    assert report is not None
    assert report["sample_matches"] == count
    assert report["sample_metadata"]["fetched_matches"] == count
    assert report["sample_metadata"]["eligible_matches"] == count
    assert report["sample_metadata"]["matches"][0]["match_id"] == f"m{count}"


@pytest.mark.asyncio
async def test_selection_does_not_choose_an_older_bad_match():
    matches = [
        match(f"m{i}", f"2026-12-0{i}T10:00:00Z", "Jett", 12, 10) for i in range(2, 7)
    ]
    matches.append(match("old-bad", "2026-12-01T10:00:00Z", "Jett", 1, 10))
    report = (
        await OrchestratorAgent().run(
            OrchestratorInput(game_name="Fixture", tag_line="T04", matches=matches),
            AgentContext(),
        )
    ).report
    assert report is not None
    assert report["sample_matches"] == 5
    assert report["aggregate_metrics"]["kd_ratio"] == 1.2
    assert report["grounded_priorities"] == []
    assert report["sample_metadata"]["abstention_reason"] == "no_priority_threshold_met"
    assert {item["match_id"] for item in report["sample_metadata"]["matches"]} == {
        "m2",
        "m3",
        "m4",
        "m5",
        "m6",
    }
    assert {
        item["reason"] for item in report["sample_metadata"]["excluded_matches"]
    } == {"outside_selected_window"}


@pytest.mark.asyncio
async def test_orchestrator_does_not_invent_player_identity():
    report = await OrchestratorAgent().run(
        OrchestratorInput(matches=[match("m1", "2026-12-01T10:00:00Z", "Jett", 8, 10)]),
        AgentContext(),
    )
    assert report.report is None


@pytest.mark.asyncio
async def test_naive_provider_timestamp_is_normalized_deterministically():
    report = (
        await OrchestratorAgent().run(
            OrchestratorInput(
                game_name="Fixture",
                tag_line="T04",
                matches=[match("m1", "2026-12-01T10:00:00", "Jett", 8, 10)],
            ),
            AgentContext(),
        )
    ).report
    assert report is not None
    assert report["sample_metadata"]["window_start"] == "2026-12-01T10:00:00+00:00"


@pytest.mark.asyncio
async def test_v2_contract_limits_priorities_to_two():
    report = (
        await OrchestratorAgent().run(
            OrchestratorInput(
                game_name="Fixture",
                tag_line="T04",
                matches=[match("m1", "2026-12-01T10:00:00Z", "Jett", 8, 10)],
            ),
            AgentContext(),
        )
    ).report
    assert report is not None
    assert len(report["grounded_priorities"]) == 1
    report["grounded_priorities"] *= 3
    with pytest.raises(ValidationError):
        V2ReportOutput.model_validate(report)
