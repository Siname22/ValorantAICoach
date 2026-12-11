from typing import Annotated, Any

from backend.app.dependencies.auth_deps import get_current_user
from backend.app.dependencies.provider_deps import get_player_service
from backend.app.schemas.timeline_schemas import MatchTimelineResponse
from backend.app.services.player_service import PlayerService
from backend.app.services.timeline_service import TimelineService
from backend.app.storage.player_service import PersistentPlayerService
from backend.app.storage.repository import sanitize_match_detail
from fastapi import APIRouter, Depends, HTTPException, Path, Query

router = APIRouter(prefix="/matches", tags=["matches"])

CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]


async def _require_match_access(
    service: PlayerService, user_id: str, match_id: str
) -> None:
    if not await service.can_access_match(user_id, match_id):
        raise HTTPException(status_code=404, detail="Match not found.")


async def _user_identities(
    service: PlayerService, user_id: str
) -> tuple[set[str], set[tuple[str, str]]]:
    if not isinstance(service, PersistentPlayerService):
        return set(), set()
    identities = await service.get_user_linked_identities(user_id)
    if isinstance(identities, tuple) and len(identities) == 2:
        return identities
    return set(), set()


@router.get(
    "/{match_id}",
    summary="Get Riot match details",
    description="Returns the full Riot match payload, using the configured Riot shard.",
    responses={
        404: {"description": "Match not found"},
        503: {"description": "Riot provider is not configured or available"},
    },
)
async def get_match_details(
    match_id: Annotated[str, Path(min_length=1, max_length=128, pattern=r".*\S.*")],
    service: Annotated[PlayerService, Depends(get_player_service)],
    user: CurrentUser,
) -> dict[str, Any]:
    await _require_match_access(service, user["id"], match_id)
    detail = await service.get_match(match_id)
    if isinstance(detail, dict) and any(
        key in detail for key in ("players", "coaches", "roundResults")
    ):
        puuids, riot_ids = await _user_identities(service, user["id"])
        return sanitize_match_detail(
            detail,
            consented_puuids=puuids,
            consented_riot_ids=riot_ids,
            match_id=match_id,
        )
    return detail


@router.get(
    "/{match_id}/timeline",
    response_model=MatchTimelineResponse,
    summary="Get match round-by-round replay timeline",
    description=(
        "Analyzes the match round-by-round: kill events, trade kills, "
        "Spike plants/defuses, economies, clutches, anti-eco throws, "
        "and tactical takeaways."
    ),
    responses={
        404: {"description": "Match not found"},
        503: {"description": "Riot provider or storage is not configured or available"},
    },
)
async def get_match_timeline(
    match_id: Annotated[str, Path(min_length=1, max_length=128, pattern=r".*\S.*")],
    service: Annotated[PlayerService, Depends(get_player_service)],
    user: CurrentUser,
    player: Annotated[
        str | None,
        Query(description="Player PUUID or name to orient friendly team analysis"),
    ] = None,
) -> MatchTimelineResponse:
    await _require_match_access(service, user["id"], match_id)
    if isinstance(service, PersistentPlayerService):
        detail = await service.get_match(match_id)
        puuids, riot_ids = await _user_identities(service, user["id"])
        minimized = sanitize_match_detail(
            detail,
            consented_puuids=puuids,
            consented_riot_ids=riot_ids,
            match_id=match_id,
        )
        return TimelineService.parse_match_timeline(minimized, player_identifier=player)
    return await service.get_match_timeline(match_id, player_identifier=player)
