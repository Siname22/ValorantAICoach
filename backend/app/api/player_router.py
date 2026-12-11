from typing import Annotated, Any, Literal

from backend.app.dependencies.auth_deps import get_current_user, is_admin_user
from backend.app.dependencies.provider_deps import get_player_service
from backend.app.schemas.player_schemas import (
    CoachingReportResponse,
    CoachingReportsListResponse,
    PlayerMatchesResponse,
    PlayerMatchResponse,
    PlayerProfileResponse,
    PlayerProgressionResponse,
    PlayerRankResponse,
    PlayerSyncResponse,
)
from backend.app.schemas.timeline_schemas import PlayerTimelineAnalyticsResponse
from backend.app.services.player_service import (
    CompletePlayerProfile,
    PlayerService,
    PlayerStatsOverview,
)
from fastapi import APIRouter, Depends, HTTPException, Path, Query

router = APIRouter(prefix="/players", tags=["players"])

GameName = Annotated[str, Path(min_length=1, max_length=64, pattern=r".*\S.*")]
TagLine = Annotated[str, Path(min_length=1, max_length=16, pattern=r".*\S.*")]
Region = Literal["eu", "na", "ap", "kr", "br", "latam"]
Service = Annotated[PlayerService, Depends(get_player_service)]
CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]
RegionQuery = Annotated[
    Region | None,
    Query(description="Henrik region override; otherwise resolved from the account"),
]
ERROR_RESPONSES = {
    404: {"description": "Resource not found by all applicable providers"},
    429: {"description": "Upstream provider rate limit exceeded"},
    502: {"description": "Player data could not be processed"},
    503: {"description": "No supported provider is configured or available"},
}


async def _require_active_link(
    service: PlayerService,
    user_id: str,
    game_name: str,
    tag_line: str,
    region: str | None,
) -> None:
    if not await service.has_active_link(user_id, game_name, tag_line, region):
        raise HTTPException(status_code=404, detail="Linked player account not found.")


@router.get(
    "/{game_name}/{tag_line}",
    response_model=PlayerProfileResponse,
    summary="Get complete player profile",
    responses=ERROR_RESPONSES,
)
async def get_player_profile(
    game_name: GameName,
    tag_line: TagLine,
    service: Service,
    user: CurrentUser,
    region: RegionQuery = None,
) -> PlayerProfileResponse:
    await _require_active_link(service, user["id"], game_name, tag_line, region)
    profile = await service.get_complete_player_profile(
        game_name, tag_line, region=region
    )
    return PlayerProfileResponse(**profile.model_dump())


@router.get(
    "/{game_name}/{tag_line}/rank",
    response_model=PlayerRankResponse,
    summary="Get player rank",
    description="Current rank from Tracker or Henrik; Riot does not expose player RR.",
    responses=ERROR_RESPONSES,
)
async def get_player_rank(
    game_name: GameName,
    tag_line: TagLine,
    service: Service,
    user: CurrentUser,
    region: RegionQuery = None,
) -> PlayerRankResponse:
    await _require_active_link(service, user["id"], game_name, tag_line, region)
    rank = await service.get_rank(game_name, tag_line, region=region)
    return PlayerRankResponse(**rank.model_dump())


@router.get(
    "/{game_name}/{tag_line}/matches",
    response_model=PlayerMatchesResponse,
    summary="Get recent matches",
    responses=ERROR_RESPONSES,
)
async def get_player_matches(
    game_name: GameName,
    tag_line: TagLine,
    service: Service,
    user: CurrentUser,
    region: RegionQuery = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> PlayerMatchesResponse:
    await _require_active_link(service, user["id"], game_name, tag_line, region)
    matches = await service.get_recent_matches(
        game_name, tag_line, region=region, limit=limit
    )
    return PlayerMatchesResponse(
        matches=[PlayerMatchResponse(**match.model_dump()) for match in matches],
        count=len(matches),
    )


@router.get(
    "/{game_name}/{tag_line}/stats",
    response_model=PlayerStatsOverview,
    responses=ERROR_RESPONSES,
)
async def get_player_stats(
    game_name: GameName,
    tag_line: TagLine,
    service: Service,
    user: CurrentUser,
) -> PlayerStatsOverview:
    await _require_active_link(service, user["id"], game_name, tag_line, None)
    return await service.get_stats_overview(game_name, tag_line)


@router.get(
    "/{game_name}/{tag_line}/overview",
    response_model=CompletePlayerProfile,
    responses=ERROR_RESPONSES,
)
async def get_player_overview(
    game_name: GameName,
    tag_line: TagLine,
    service: Service,
    user: CurrentUser,
    region: RegionQuery = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> CompletePlayerProfile:
    await _require_active_link(service, user["id"], game_name, tag_line, region)
    return await service.get_player_overview(
        game_name, tag_line, region=region, limit=limit
    )


@router.post(
    "/{game_name}/{tag_line}/reports",
    response_model=CoachingReportResponse,
    summary="Generate grounded coaching report",
    description=(
        "Analyzes up to five eligible recent match summaries with player-level "
        "provenance. Economy and role coaching require additional telemetry."
    ),
    responses=ERROR_RESPONSES,
)
async def generate_coaching_report(
    game_name: GameName,
    tag_line: TagLine,
    service: Service,
    _user: CurrentUser,
    region: RegionQuery = None,
    limit: Annotated[int, Query(ge=1, le=5)] = 5,
) -> CoachingReportResponse:
    await _require_active_link(service, _user["id"], game_name, tag_line, region)
    report = await service.generate_coaching_report(
        game_name, tag_line, region=region, limit=limit, user_id=_user["id"]
    )
    rep_id = report.get("id") or report.get("report_id") or "report-gen"
    payload = report.get("payload") or report
    evidence = report.get("evidence") or payload.get("evidence", [])
    created_at = report.get("created_at") or None
    return CoachingReportResponse(
        id=rep_id,
        player_id=report.get("player_id"),
        schema_version=report.get("schema_version", 1),
        provider=report.get("provider", "orchestrator"),
        payload=payload,
        evidence=evidence,
        created_at=created_at,
    )


@router.get(
    "/{game_name}/{tag_line}/reports",
    response_model=CoachingReportsListResponse,
    summary="List saved coaching reports",
    responses=ERROR_RESPONSES,
)
async def list_coaching_reports(
    game_name: GameName,
    tag_line: TagLine,
    service: Service,
    _user: CurrentUser,
    region: RegionQuery = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> CoachingReportsListResponse:
    reports = await service.list_coaching_reports(
        game_name, tag_line, region=region, limit=limit, user_id=_user["id"]
    )
    return CoachingReportsListResponse(
        reports=[CoachingReportResponse(**r) for r in reports],
        count=len(reports),
    )


@router.get(
    "/{game_name}/{tag_line}/reports/{report_id}",
    response_model=CoachingReportResponse,
    summary="Get specific coaching report",
    responses={**ERROR_RESPONSES, 404: {"description": "Report not found"}},
)
async def get_coaching_report(
    game_name: GameName,
    tag_line: TagLine,
    report_id: Annotated[str, Path(min_length=1, max_length=64)],
    service: Service,
    _user: CurrentUser,
    region: RegionQuery = None,
) -> CoachingReportResponse:
    report = await service.get_coaching_report(
        report_id,
        game_name=game_name,
        tag_line=tag_line,
        region=region,
        user_id=_user["id"],
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Coaching report not found.")
    return CoachingReportResponse(**report)


@router.delete(
    "/{game_name}/{tag_line}/cache",
    summary="Invalidate player cached data",
    description=(
        "Clears stored snapshots for the specified player, forcing subsequent "
        "queries to fetch fresh data."
    ),
    responses=ERROR_RESPONSES,
)
async def invalidate_player_cache(
    game_name: GameName,
    tag_line: TagLine,
    service: Service,
    _user: CurrentUser,
) -> dict[str, Any]:
    if not is_admin_user(_user):
        await _require_active_link(service, _user["id"], game_name, tag_line, None)
    count = await service.invalidate_player_cache(game_name, tag_line)
    return {"status": "ok", "invalidated_snapshots": count}


@router.get(
    "/{game_name}/{tag_line}/progression",
    response_model=PlayerProgressionResponse,
    summary="Get long-term player progression and trajectory",
    description=(
        "Analyzes rolling trends across match history, evaluates previous coaching "
        "reports to distinguish resolved weaknesses from current bottlenecks, and "
        "provides per-agent performance trajectories."
    ),
    responses=ERROR_RESPONSES,
)
async def get_player_progression(
    game_name: GameName,
    tag_line: TagLine,
    service: Service,
    _user: CurrentUser,
    region: RegionQuery = None,
) -> PlayerProgressionResponse:
    # Owned reports remain readable after unlinking; fresh match data does not.
    linked = await service.has_active_link(_user["id"], game_name, tag_line, region)
    progression = await service.get_player_progression(
        game_name,
        tag_line,
        region=region,
        user_id=_user["id"],
        include_recent_matches=linked,
    )
    return PlayerProgressionResponse(**progression)


@router.post(
    "/{game_name}/{tag_line}/sync",
    response_model=PlayerSyncResponse,
    summary="Synchronize latest matches and coaching reports",
    description=(
        "Forces a fresh fetch of matches for the player and automatically generates "
        "a new multi-agent coaching report if new matches were recorded."
    ),
    responses=ERROR_RESPONSES,
)
async def sync_player(
    game_name: GameName,
    tag_line: TagLine,
    service: Service,
    _user: CurrentUser,
    region: RegionQuery = None,
) -> PlayerSyncResponse:
    await _require_active_link(service, _user["id"], game_name, tag_line, region)
    sync_result = await service.sync_player_coaching(
        game_name, tag_line, region=region, user_id=_user["id"]
    )
    return PlayerSyncResponse(**sync_result)


@router.get(
    "/{game_name}/{tag_line}/timeline-analytics",
    response_model=PlayerTimelineAnalyticsResponse,
    summary="Get aggregated player tactical timeline analytics",
    description=(
        "Aggregates round replay metrics across recent matches: "
        "Attack vs Defense win rates, trade kill efficiency, clutch "
        "conversions, anti-eco loss frequency, and tactical leaks."
    ),
    responses=ERROR_RESPONSES,
)
async def get_player_timeline_analytics(
    game_name: GameName,
    tag_line: TagLine,
    service: Service,
    user: CurrentUser,
    region: RegionQuery = None,
    limit: Annotated[int, Query(ge=1, le=10)] = 5,
) -> PlayerTimelineAnalyticsResponse:
    await _require_active_link(service, user["id"], game_name, tag_line, region)
    return await service.get_player_timeline_analytics(
        game_name, tag_line, region=region, limit=limit
    )
