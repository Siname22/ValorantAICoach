from typing import Annotated, Any

from backend.app.dependencies.auth_deps import get_current_user
from backend.app.dependencies.provider_deps import get_player_service
from backend.app.domain.models import PlayerServiceUnavailableError
from backend.app.services.player_service import PlayerService
from backend.app.services.riot_data_engine import RiotSyncResult
from fastapi import APIRouter, Depends, Path, Query, Response

router = APIRouter(prefix="/data-engine/accounts", tags=["data-engine"])
Service = Annotated[PlayerService, Depends(get_player_service)]
User = Annotated[dict[str, Any], Depends(get_current_user)]
AccountId = Annotated[str, Path(min_length=1, max_length=36)]
Limit = Annotated[int, Query(ge=1, le=20)]


def _engine(service):
    engine = getattr(service, "riot_engine", None)
    if engine is None:
        raise PlayerServiceUnavailableError("Data Engine requires persistent storage.")
    return engine


@router.post("/{account_id}/sync", response_model=RiotSyncResult)
async def sync(account_id: AccountId, user: User, service: Service, limit: Limit = 20):
    return await _engine(service).sync(user["id"], account_id, limit=limit)


@router.get("/{account_id}/matches", response_model=RiotSyncResult)
async def matches(
    account_id: AccountId, user: User, service: Service, limit: Limit = 20
):
    return await _engine(service).stored(user["id"], account_id, limit=limit)


@router.delete("/{account_id}/consent", status_code=204)
async def revoke(account_id: AccountId, user: User, service: Service):
    await _engine(service).revoke(user["id"], account_id)
    return Response(status_code=204)
