"""Incremental, consent-scoped official Riot acquisition. No provider fallback."""

import asyncio
import logging
import uuid
from weakref import WeakValueDictionary

from backend.app.content.catalog import resolve_agent_name, resolve_map_name
from backend.app.domain.models import (
    PlayerMatch,
    PlayerNotFoundError,
    PlayerServiceError,
    PlayerServiceRateLimitError,
    PlayerServiceUnavailableError,
)
from backend.app.storage.riot_sync import (
    CONTRACT_VERSION,
    DETAIL_ATTEMPTS,
    RiotSyncStore,
)
from backend.providers.base.exceptions import RateLimitError
from backend.providers.base.exceptions import TimeoutError as ProviderTimeoutError
from backend.providers.riot.exceptions import RiotError, RiotResponseError
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)


def _missing_summary_inputs(detail, puuid):
    """Only back off on completed details without usable player inputs."""
    players = detail.get("players")
    if not isinstance(players, list):
        return False
    if not players:
        return True
    for player in players:
        if isinstance(player, dict) and player.get("puuid") == puuid:
            stats = player.get("stats")
            return (
                not player.get("characterId")
                or not stats
                or (
                    isinstance(stats, dict)
                    and not stats.get("roundsPlayed")
                    and not {"kills", "deaths", "assists", "score"}.issubset(stats)
                )
            )
    return False


class RiotSyncResult(BaseModel):
    contract_version: int = CONTRACT_VERSION
    provider: str = "riot"
    status: str
    matches: list[PlayerMatch] = Field(default_factory=list)
    downloaded: int = 0
    reused: int = 0
    incomplete: int = 0
    last_synced_at: str | None = None


class RiotDataEngine:
    def __init__(self, store: RiotSyncStore, provider):
        self.store = store
        self.provider = provider
        self._locks = WeakValueDictionary()

    async def _db(self, operation, *args, **kwargs):
        task = asyncio.create_task(asyncio.to_thread(operation, *args, **kwargs))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            # Threads cannot be cancelled. Drain SQL before releasing its lease.
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    continue
                except Exception:
                    break
            if not task.cancelled():
                task.exception()
            raise
        except SQLAlchemyError:
            raise PlayerServiceUnavailableError(
                "Riot storage is unavailable."
            ) from None

    async def revoke(self, user_id, account_id):
        await self._db(self.store.revoke, user_id, account_id)

    async def stored(self, user_id, account_id, *, limit=20):
        grant = await self._db(self.store.grant, user_id, account_id)
        batch = await self._db(self.store.list_matches, grant, limit)
        result = RiotSyncResult(
            status="stored",
            matches=list(batch.matches.values()),
            reused=len(batch.matches),
        )
        await self._db(self.store.check, grant, valid_until=batch.expires_at)
        return result

    async def sync(self, user_id, account_id, *, limit=20):
        if not 1 <= limit <= 20:
            raise ValueError("Match limit must be between 1 and 20")
        try:
            async with asyncio.timeout(30):
                lock = self._locks.setdefault(account_id, asyncio.Lock())
                async with lock:
                    return await self._sync(user_id, account_id, limit)
        except RateLimitError as error:
            from backend.app.services.player_service import PlayerService

            raise PlayerServiceRateLimitError(
                "Riot quota is unavailable.",
                retry_after=PlayerService._ceil_retry_after(error.retry_after),
            ) from None
        except RiotResponseError:
            raise PlayerServiceError(
                "Riot returned invalid acquisition data."
            ) from None
        except (RiotError, TimeoutError, ProviderTimeoutError):
            raise PlayerServiceUnavailableError(
                "Riot acquisition is unavailable."
            ) from None

    async def _sync(self, user_id, account_id, limit):
        grant = await self._db(self.store.grant, user_id, account_id)
        # A cached result never substitutes for current consent or provider activation.
        if self.provider is None:
            raise PlayerServiceUnavailableError("Riot activation is pending.")
        cached = await self._db(self.store.read_cached, grant, limit)
        if cached is not None:
            result = RiotSyncResult(
                status="partial" if cached.failures else "cached",
                incomplete=len(cached.failures),
                matches=list(cached.matches.values()),
                reused=len(cached.matches),
                last_synced_at=None if cached.failures else cached.synced_at,
            )
            await self._db(self.store.check, grant, valid_until=cached.expires_at)
            return result
        # Know the token before SQL; cancellation cannot lose its identity.
        token = str(uuid.uuid4())
        failed = True
        try:
            await self._db(self.store.claim, grant, token)
            shard = await self.provider.get_active_shard(grant.puuid)
            if shard != grant.region or shard != self.provider.config.region:
                raise PlayerNotFoundError(
                    "Riot shard does not match the authorized link."
                )
            await self._db(self.store.check, grant, token)
            ids = await self.provider.get_match_ids(grant.puuid, limit=limit)
            try:
                ids = self.store.identifiers(ids)
            except ValueError:
                raise RiotResponseError("Invalid match identifiers") from None
            if len(ids) > limit:
                raise RiotResponseError("Unexpected history length")
            batch = await self._db(self.store.read_many, grant, ids, token)
            matches, downloaded, reused, incomplete = [], 0, 0, 0
            deferred = 0
            for mid in ids:
                if mid in batch.matches:
                    matches.append(batch.matches[mid])
                    reused += 1
                    continue
                attempts = batch.failures.get(mid, 0)
                if attempts == DETAIL_ATTEMPTS:
                    incomplete += 1
                    deferred += 1
                    continue
                await self._db(self.store.check, grant, token)
                detail = await self.provider.get_match(mid)
                downloaded += 1
                info = detail.get("matchInfo", {})
                if info.get("matchId") != mid or info.get("region") != grant.region:
                    raise RiotResponseError("Match identity or shard mismatch")
                if info.get("isCompleted") is not True:
                    incomplete += 1
                    continue
                summary = self.provider._summarize_match(detail, grant.puuid)
                if summary is None:
                    incomplete += 1
                    if _missing_summary_inputs(detail, grant.puuid):
                        await self._db(
                            self.store.put,
                            grant,
                            token,
                            mid,
                            {"unavailable": attempts + 1},
                        )
                        if attempts + 1 == DETAIL_ATTEMPTS:
                            deferred += 1
                    continue
                stats = summary.player_stats
                if (
                    type(info.get("gameStartMillis")) is not int
                    or not 0 <= info["gameStartMillis"] <= 253402300799999
                    or min(stats.kills, stats.deaths, stats.assists, stats.score) < 0
                ):
                    raise RiotResponseError("Invalid match statistics")
                match = PlayerMatch(
                    match_id=mid,
                    map_name=resolve_map_name(summary.map_id),
                    mode=summary.game_mode,
                    timestamp=summary.game_start_time,
                    result=summary.result,
                    kills=stats.kills,
                    deaths=stats.deaths,
                    assists=stats.assists,
                    score=stats.score,
                    provider_score=stats.score,
                    round_score=summary.round_score,
                    agent_name=resolve_agent_name(stats.agent_name),
                    provider="riot",
                )
                # Only this player's summary survives; raw rosters/events never persist.
                await self._db(
                    self.store.put,
                    grant,
                    token,
                    mid,
                    {"match": match.model_dump(mode="json")},
                )
                matches.append(match)
            at = self.store.clock().isoformat()
            if incomplete == deferred:
                manifest = {"ids": ids, "limit": limit, "at": at}
                if deferred:
                    manifest["partial"] = True
                await self._db(
                    self.store.put,
                    grant,
                    token,
                    "manifest",
                    manifest,
                    manifest=True,
                )
            await self._db(self.store.check, grant, token)
            failed = False
            result = RiotSyncResult(
                status="partial" if incomplete else "synced",
                matches=matches,
                downloaded=downloaded,
                reused=reused,
                incomplete=incomplete,
                last_synced_at=None if incomplete else at,
            )
        finally:
            try:
                await self._db(self.store.release, grant, token)
            except PlayerServiceUnavailableError:
                if not failed:
                    raise
                logger.warning("Riot lease cleanup unavailable; lease will expire")
        # Release is SQL too: revocation may commit while it is in flight.
        await self._db(self.store.check, grant, valid_until=batch.expires_at)
        return result
