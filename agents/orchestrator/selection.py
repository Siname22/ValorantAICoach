"""Deterministic selection from summaries already supplied to the orchestrator."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from backend.app.content.catalog import get_agent_info

from agents.report_writer.schema import (
    ExcludedMatch,
    PriorityProvenance,
    ReportSampleMetadata,
)


def _date(value: object) -> datetime | None:
    try:
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            seconds = value / 1000 if value > 10**11 else value
            return datetime.fromtimestamp(seconds, tz=UTC)
        if isinstance(value, str):
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=UTC)
            return parsed.astimezone(UTC)
    except (ValueError, OverflowError, TypeError, OSError):
        return None
    return None


def _valid_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _reason(match: dict[str, Any]) -> str | None:
    if not match.get("match_id"):
        return "missing_match_id"
    if _date(match.get("timestamp")) is None:
        return "unknown_date"
    if str(match.get("mode", "")).casefold() not in {"competitive", "ranked"}:
        return "excluded_mode"
    if not all(_valid_count(match.get(key)) for key in ("kills", "deaths", "assists")):
        return "missing_or_invalid_statistics"
    if not any(match[key] for key in ("kills", "deaths", "assists")):
        return "empty_scoreline"
    if not match.get("agent_name") or str(match["agent_name"]).casefold() == "unknown":
        return "unknown_agent"
    if str(match.get("result", "")).casefold() in {"", "unknown", "incomplete"}:
        return "incomplete_match"
    round_score = match.get("round_score")
    if isinstance(round_score, str):
        parts = round_score.replace(" ", "").split("-")
        if (
            len(parts) == 2
            and all(part.isdigit() for part in parts)
            and sum(int(part) for part in parts) < 5
        ):
            return "identifiable_remake"
    return None


def select_matches(
    matches: list[dict[str, Any]], *, limit: int = 5
) -> tuple[list[dict[str, Any]], ReportSampleMetadata]:
    """Filter without looking at outcomes; then take the newest eligible window."""
    candidates: list[dict[str, Any]] = []
    excluded: list[ExcludedMatch] = []
    seen: set[str] = set()
    for match in matches:
        reason = _reason(match)
        match_id = str(match.get("match_id")) if match.get("match_id") else None
        if reason is None and match_id in seen:
            reason = "duplicate_match"
        if reason is not None:
            excluded.append(ExcludedMatch(match_id=match_id, reason=reason))
            continue
        seen.add(match_id or "")
        candidates.append(match)
    candidates.sort(
        key=lambda m: (_date(m["timestamp"]), str(m["match_id"])), reverse=True
    )
    selected = candidates[: max(0, min(limit, 5))]
    excluded.extend(
        ExcludedMatch(match_id=str(m["match_id"]), reason="outside_selected_window")
        for m in candidates[len(selected) :]
    )
    provenance = []
    for match in selected:
        agent = str(match["agent_name"])
        info = get_agent_info(agent)
        provenance.append(
            PriorityProvenance(
                match_id=str(match["match_id"]),
                agent_name=agent,
                mode=str(match["mode"]),
                timestamp=match["timestamp"],
                map_name=str(match.get("map_name") or "Unknown"),
                provider=match.get("provider"),
                role=info.role if info else None,
                kills=match["kills"],
                deaths=match["deaths"],
                assists=match["assists"],
            )
        )
    dates = [_date(m["timestamp"]) for m in selected]
    metadata = ReportSampleMetadata(
        fetched_matches=len(matches),
        eligible_matches=len(candidates),
        analyzed_matches=len(selected),
        excluded_matches=excluded,
        modes_included=sorted({str(m["mode"]) for m in selected}),
        window_start=min(dates).isoformat() if dates else None,
        window_end=max(dates).isoformat() if dates else None,
        matches=provenance,
        abstention_reason=(
            "no_matches_available"
            if not matches
            else "no_eligible_matches" if not selected else None
        ),
    )
    return selected, metadata
