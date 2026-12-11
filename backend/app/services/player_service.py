import asyncio
import logging
import math
from datetime import UTC, datetime
from typing import Any, NoReturn

from backend.app.content.catalog import resolve_agent_name, resolve_map_name
from backend.app.domain.coaching_metrics import is_low_kd
from backend.app.domain.models import (
    CompletePlayerProfile,
    PlayerIdentity,
    PlayerMatch,
    PlayerNotFoundError,
    PlayerProfile,
    PlayerRank,
    PlayerServiceError,
    PlayerServiceRateLimitError,
    PlayerServiceUnavailableError,
    PlayerStatsOverview,
)
from backend.app.schemas.timeline_schemas import (
    MatchTimelineResponse,
    PlayerTimelineAnalyticsResponse,
)
from backend.app.services.timeline_service import TimelineService
from backend.providers.base.exceptions import (
    InvalidResponseError,
    NotFoundError,
    RateLimitError,
)
from backend.providers.base.models import ProviderStatus
from backend.providers.henrik.provider import HenrikProvider
from backend.providers.riot.provider import RiotProvider
from backend.providers.tracker.provider import TrackerProvider
from pydantic import ValidationError

logger = logging.getLogger(__name__)


class PlayerService:
    """Coordinate configured providers with Tracker -> Henrik -> Riot fallback."""

    def __init__(
        self,
        riot_provider: RiotProvider | None = None,
        henrik_provider: HenrikProvider | None = None,
        tracker_provider: TrackerProvider | None = None,
        *,
        disabled_providers: dict[str, str] | None = None,
    ) -> None:
        self.riot = riot_provider
        self.henrik = henrik_provider
        self.tracker = tracker_provider
        self._providers = [
            provider
            for provider in (self.tracker, self.henrik, self.riot)
            if provider is not None
        ]
        self._disabled_providers = {
            name: (disabled_providers or {}).get(name, "disabled")
            for name, provider in (
                ("riot", self.riot),
                ("henrik", self.henrik),
                ("tracker", self.tracker),
            )
            if provider is None
        }

    @staticmethod
    def _record_failure(name: str, error: Exception, errors: list[Exception]) -> None:
        errors.append(error)
        # Provider exceptions may contain response bodies or credentials.
        logger.warning("%s provider failed: %s", name, type(error).__name__)

    @staticmethod
    def _ceil_retry_after(value: float | None) -> int | None:
        if (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
            and value > 0
        ):
            return max(1, math.ceil(value))
        return None

    @staticmethod
    def _raise_failure(errors: list[Exception], resource: str) -> NoReturn:
        if errors and all(isinstance(error, NotFoundError) for error in errors):
            raise PlayerNotFoundError(f"{resource} not found.")
        rate_limits = [error for error in errors if isinstance(error, RateLimitError)]
        if rate_limits:
            retry_candidates = [
                PlayerService._ceil_retry_after(getattr(err, "retry_after", None))
                for err in rate_limits
            ]
            valid_retries = [val for val in retry_candidates if val is not None]
            raise PlayerServiceRateLimitError(
                f"{resource} rate limit exceeded. Retry later.",
                retry_after=max(valid_retries) if valid_retries else None,
            )
        if any(
            isinstance(error, (InvalidResponseError, ValidationError))
            for error in errors
        ):
            raise PlayerServiceError(f"{resource} data could not be processed.")
        raise PlayerServiceUnavailableError(
            f"{resource} is unavailable. Configure a supported data provider "
            "or retry when its API is available."
        )

    async def _verified_account_region(
        self, game_name: str, tag_line: str, region: str, puuid: str | None = None
    ):
        """Verify a player's region using Henrik account data.

        Tracker has no account region and Riot's account model contains the server's
        configured shard, not the player's confirmed region. Fail closed if the
        independent account lookup cannot establish the requested region.
        """
        if self.henrik is None:
            raise PlayerServiceUnavailableError(
                "Selected player region cannot be verified by the configured providers."
            )
        try:
            account = await self.henrik.get_account(game_name, tag_line)
        except NotFoundError as error:
            raise PlayerNotFoundError(
                "Player not found in the selected region."
            ) from error
        except RateLimitError as error:
            raise PlayerServiceRateLimitError(
                "Provider rate limit exceeded while verifying region.",
                retry_after=self._ceil_retry_after(getattr(error, "retry_after", None)),
            ) from None
        except Exception as error:
            logger.warning("Region verification failed: %s", type(error).__name__)
            raise PlayerServiceUnavailableError(
                "Selected player region could not be verified."
            ) from None
        if account.region.lower() != region.lower() or (
            puuid and account.puuid != puuid
        ):
            raise PlayerNotFoundError("Player not found in the selected region.")
        return account

    async def get_complete_player_profile(
        self, game_name: str, tag_line: str, *, region: str | None = None
    ) -> PlayerProfile:
        profile = await self.get_player(game_name, tag_line, region=region)
        effective_region = region or profile.region
        if not profile.rank_name:
            try:
                rank = await self.get_rank(
                    game_name, tag_line, puuid=profile.puuid, region=effective_region
                )
                profile.rank_name = rank.tier_name
                profile.rank_icon_url = rank.rank_icon_url
            except PlayerServiceRateLimitError:
                raise
            except PlayerServiceError:
                logger.debug("Rank enrichment unavailable")
        return profile

    async def get_player(
        self, game_name: str, tag_line: str, *, region: str | None = None
    ) -> PlayerProfile:
        verified_account = (
            await self._verified_account_region(game_name, tag_line, region)
            if region
            else None
        )
        errors: list[Exception] = []
        if self.tracker is not None and region is None:
            try:
                data = await self.tracker.get_player_profile(
                    "riot", f"{game_name}#{tag_line}"
                )
                rank_name, rank_icon = None, None
                try:
                    stats = await self.tracker.get_lifetime_stats(
                        "riot", f"{game_name}#{tag_line}"
                    )
                    if stats.rank:
                        rank_name, rank_icon = stats.rank.tier_name, stats.rank.icon_url
                except Exception as error:
                    logger.debug("Tracker enrichment failed: %s", type(error).__name__)
                return PlayerProfile(
                    game_name=game_name,
                    tag_line=tag_line,
                    region=region,
                    avatar_url=data.identity.avatar_url,
                    rank_name=rank_name,
                    rank_icon_url=rank_icon,
                    source="tracker",
                )
            except Exception as error:
                self._record_failure("tracker", error, errors)

        if self.henrik is not None:
            try:
                data = verified_account or await self.henrik.get_account(
                    game_name, tag_line
                )
                return PlayerProfile(
                    puuid=data.puuid,
                    game_name=data.name,
                    tag_line=data.tag,
                    region=region or data.region,
                    account_level=data.account_level,
                    source="henrik",
                )
            except Exception as error:
                self._record_failure("henrik", error, errors)

        if self.riot is not None:
            try:
                data = await self.riot.get_player_by_riot_id(game_name, tag_line)
                # Riot's model.region is its configured shard, not account evidence.
                return PlayerProfile(
                    puuid=data.puuid,
                    game_name=data.game_name,
                    tag_line=data.tag_line,
                    region=region or data.region,
                    account_level=data.account_level,
                    source="riot",
                )
            except Exception as error:
                self._record_failure("riot", error, errors)

        self._raise_failure(errors, "Player")

    async def get_player_identity(
        self, game_name: str, tag_line: str, *, region: str | None = None
    ) -> PlayerIdentity:
        profile = await self.get_player(game_name, tag_line, region=region)
        return PlayerIdentity.model_validate(profile.model_dump())

    async def get_stats_overview(
        self, game_name: str, tag_line: str
    ) -> PlayerStatsOverview:
        errors: list[Exception] = []
        if self.tracker is not None:
            try:
                stats = await self.tracker.get_lifetime_stats(
                    "riot", f"{game_name}#{tag_line}"
                )
                return PlayerStatsOverview(
                    kills=stats.kills.value,
                    deaths=stats.deaths.value,
                    assists=stats.assists.value,
                    kd_ratio=stats.kd_ratio.value,
                    win_pct=stats.win_pct.value,
                    headshot_pct=stats.headshot_pct.value,
                    matches_played=(
                        stats.matches_played.value
                        if stats.matches_played is not None
                        else None
                    ),
                    damage_per_round=(
                        stats.damage_per_round.value
                        if stats.damage_per_round is not None
                        else None
                    ),
                )
            except Exception as error:
                self._record_failure("tracker", error, errors)
        self._raise_failure(errors, "Lifetime statistics")

    async def get_player_overview(
        self,
        game_name: str,
        tag_line: str,
        *,
        region: str | None = None,
        limit: int = 10,
    ) -> CompletePlayerProfile:
        identity = await self.get_player_identity(game_name, tag_line, region=region)
        effective_region = region or identity.region
        results = await asyncio.gather(
            self.get_rank(game_name, tag_line, region=effective_region),
            self.get_stats_overview(game_name, tag_line),
            self.get_recent_matches(
                game_name,
                tag_line,
                puuid=identity.puuid,
                region=effective_region,
                limit=limit,
            ),
            return_exceptions=True,
        )
        sections = {}
        unavailable = []
        for name, result in zip(
            ("rank", "stats", "recent_matches"), results, strict=True
        ):
            if isinstance(result, PlayerServiceRateLimitError):
                raise result
            if isinstance(result, PlayerServiceError):
                unavailable.append(name)
            elif isinstance(result, BaseException):
                raise result
            else:
                sections[name] = result
        return CompletePlayerProfile(
            identity=identity, unavailable_sections=unavailable, **sections
        )

    async def _henrik_region(
        self, game_name: str, tag_line: str, region: str | None
    ) -> str:
        account = await self.henrik.get_account(game_name, tag_line)
        if region and region.lower() != account.region.lower():
            raise NotFoundError("Player not found in the selected region")
        return account.region

    async def get_rank(
        self,
        game_name: str,
        tag_line: str,
        puuid: str | None = None,
        *,
        region: str | None = None,
    ) -> PlayerRank:
        verified_account = (
            await self._verified_account_region(game_name, tag_line, region, puuid)
            if region
            else None
        )
        errors: list[Exception] = []
        if self.tracker is not None and region is None:
            try:
                stats = await self.tracker.get_lifetime_stats(
                    "riot", f"{game_name}#{tag_line}"
                )
                if stats.rank:
                    return PlayerRank(
                        tier_name=stats.rank.tier_name,
                        rank_icon_url=stats.rank.icon_url,
                        points=stats.rank.points,
                        source="tracker",
                    )
                errors.append(NotFoundError("Rank not present"))
            except Exception as error:
                self._record_failure("tracker", error, errors)

        # Riot's official API does not expose a player's current rank or RR.
        if self.henrik is not None:
            try:
                account_region = (
                    verified_account.region
                    if verified_account
                    else await self._henrik_region(game_name, tag_line, region)
                )
                rank = await self.henrik.get_rank(account_region, game_name, tag_line)
                return PlayerRank(
                    tier_name=rank.tier_name,
                    rank_name=rank.tier_name,
                    rank_icon_url=rank.rank_icon_url,
                    points=rank.points,
                    source="henrik",
                )
            except Exception as error:
                self._record_failure("henrik", error, errors)

        self._raise_failure(errors, "Rank")

    async def get_recent_matches(
        self,
        game_name: str,
        tag_line: str,
        puuid: str | None = None,
        *,
        region: str | None = None,
        limit: int = 10,
    ) -> list[PlayerMatch]:
        matches, _ = await self._get_recent_matches_with_source(
            game_name, tag_line, puuid=puuid, region=region, limit=limit
        )
        return matches

    async def _get_recent_matches_with_source(
        self,
        game_name: str,
        tag_line: str,
        puuid: str | None = None,
        *,
        region: str | None = None,
        limit: int = 10,
    ) -> tuple[list[PlayerMatch], str]:
        if not 1 <= limit <= 20:
            raise ValueError("Match limit must be between 1 and 20")
        verified_account = (
            await self._verified_account_region(game_name, tag_line, region, puuid)
            if region
            else None
        )
        errors: list[Exception] = []
        if self.tracker is not None and region is None:
            try:
                matches = await self.tracker.get_recent_matches(
                    "riot", f"{game_name}#{tag_line}"
                )
                return [
                    PlayerMatch(
                        match_id=m.match_id,
                        map_name=m.map_name,
                        mode=m.mode_name or "Unknown",
                        timestamp=m.timestamp,
                        result=m.result,
                        kills=m.kills,
                        deaths=m.deaths,
                        assists=m.assists,
                        score=m.score,
                        round_score=getattr(m, "round_score", None),
                        provider="tracker",
                        agent_name=m.agent_name,
                    )
                    for m in matches[:limit]
                ], "tracker"
            except Exception as error:
                self._record_failure("tracker", error, errors)

        if self.henrik is not None:
            try:
                account_region = (
                    verified_account.region
                    if verified_account is not None
                    else await self._henrik_region(game_name, tag_line, region)
                )
                matches = await self.henrik.get_matches(
                    account_region, game_name, tag_line
                )
                summaries = []
                for match in matches[:limit]:
                    result = "Unknown"
                    round_score = None
                    if match.stats.team.lower() in ("red", "blue"):
                        own, other = (
                            (match.teams.red, match.teams.blue)
                            if match.stats.team.lower() == "red"
                            else (match.teams.blue, match.teams.red)
                        )
                        if own is not None and other is not None:
                            result = (
                                "Victory"
                                if own > other
                                else "Defeat" if own < other else "Draw"
                            )
                            round_score = f"{own} - {other}"
                    summaries.append(
                        PlayerMatch(
                            match_id=match.metadata.id,
                            map_name=match.metadata.map.name,
                            mode=match.metadata.mode,
                            timestamp=match.metadata.time,
                            result=result,
                            kills=match.stats.kills,
                            deaths=match.stats.deaths,
                            assists=match.stats.assists,
                            score=None,
                            round_score=round_score,
                            provider="henrik",
                            provider_score=match.stats.score,
                            agent_name=match.stats.character.name,
                        )
                    )
                return summaries, "henrik"
            except Exception as error:
                self._record_failure("henrik", error, errors)

        if self.riot is not None and (
            region is None or getattr(self.riot.config, "region", None) == region
        ):
            try:
                if not puuid:
                    player = await self.riot.get_player_by_riot_id(game_name, tag_line)
                    puuid = player.puuid
                matches = await self.riot.get_player_match_history(puuid, limit=limit)
                return [
                    PlayerMatch(
                        match_id=m.match_id,
                        map_name=resolve_map_name(m.map_id),
                        mode=m.game_mode,
                        timestamp=m.game_start_time,
                        result=m.result,
                        kills=m.player_stats.kills,
                        deaths=m.player_stats.deaths,
                        assists=m.player_stats.assists,
                        score=m.player_stats.score,
                        round_score=getattr(m, "round_score", None),
                        provider="riot",
                        agent_name=resolve_agent_name(m.player_stats.agent_name),
                    )
                    for m in matches[:limit]
                ], "riot"
            except Exception as error:
                self._record_failure("riot", error, errors)

        self._raise_failure(errors, "Match history")

    async def get_match(self, match_id: str) -> dict[str, Any]:
        errors: list[Exception] = []
        if self.riot is not None:
            try:
                return await self.riot.get_match(match_id)
            except Exception as error:
                self._record_failure("riot", error, errors)
        self._raise_failure(errors, "Match details")

    async def health(self) -> dict[str, Any]:
        results = {
            name: {"status": reason, "message": "Provider is not configured"}
            for name, reason in self._disabled_providers.items()
        }
        checks = await asyncio.gather(
            *(provider.health_check() for provider in self._providers),
            return_exceptions=True,
        )
        statuses = []
        for provider, health in zip(self._providers, checks, strict=True):
            if isinstance(health, Exception):
                results[provider.name] = {
                    "status": ProviderStatus.UNHEALTHY,
                    "message": "Provider health check failed",
                }
            else:
                results[provider.name] = {
                    "status": health.status,
                    "message": health.message,
                    "latency_ms": health.latency_ms,
                }
            statuses.append(results[provider.name]["status"])
        overall = "degraded"
        if statuses:
            if all(status == ProviderStatus.HEALTHY for status in statuses):
                overall = "healthy"
            elif not any(
                status in (ProviderStatus.HEALTHY, ProviderStatus.DEGRADED)
                for status in statuses
            ):
                overall = "unhealthy"
        return {"status": overall, "providers": results}

    async def generate_coaching_report(
        self,
        game_name: str,
        tag_line: str,
        *,
        region: str | None = None,
        limit: int = 5,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        from agents.orchestrator.agent import OrchestratorAgent
        from agents.orchestrator.schema import OrchestratorInput
        from agents.shared.context import AgentContext

        matches = await self.get_recent_matches(
            game_name, tag_line, region=region, limit=min(limit, 5)
        )
        matches_data = [match.model_dump() for match in matches]
        orchestrator = OrchestratorAgent()
        output = await orchestrator.run(
            OrchestratorInput(
                game_name=game_name,
                tag_line=tag_line,
                matches=matches_data,
            ),
            AgentContext(),
        )
        report = output.report or {}
        if report and region:
            report["region"] = region.lower()
        if report and "created_at" not in report:
            report["created_at"] = datetime.now(UTC).isoformat()
        return report

    async def get_coaching_report(
        self,
        report_id: str,
        *,
        game_name: str | None = None,
        tag_line: str | None = None,
        user_id: str | None = None,
        region: str | None = None,
    ) -> dict[str, Any] | None:
        return None

    async def list_coaching_reports(
        self,
        game_name: str,
        tag_line: str,
        *,
        region: str | None = None,
        limit: int = 10,
        user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        return []

    async def ready(self) -> dict[str, Any]:
        configured = any(p is not None for p in self._providers)
        return {
            "status": "ready" if configured else "degraded",
            "database": "disabled",
            "providers_configured": len(self._providers),
        }

    async def prune_expired_cache(self) -> int:
        return 0

    async def invalidate_player_cache(self, game_name: str, tag_line: str) -> int:
        return 0

    async def create_user(
        self, email: str, password_hash: str, is_admin: bool = False
    ) -> dict[str, Any]:
        raise PlayerServiceUnavailableError(
            "User authentication requires persistent storage."
        )

    async def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        raise PlayerServiceUnavailableError(
            "User authentication requires persistent storage."
        )

    async def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        raise PlayerServiceUnavailableError(
            "User authentication requires persistent storage."
        )

    async def update_password_hash(self, user_id: str, password_hash: str) -> bool:
        raise PlayerServiceUnavailableError(
            "User authentication requires persistent storage."
        )

    async def link_player_account(
        self,
        user_id: str,
        game_name: str,
        tag_line: str,
        puuid: str | None = None,
        region: str | None = None,
        is_primary: bool = False,
    ) -> dict[str, Any]:
        raise PlayerServiceUnavailableError("User accounts require persistent storage.")

    async def list_linked_accounts(self, user_id: str) -> list[dict[str, Any]]:
        return []

    async def delete_linked_account(self, account_id: str, user_id: str) -> bool:
        return False

    async def delete_user(self, user_id: str) -> bool:
        raise PlayerServiceUnavailableError(
            "Account deletion requires persistent storage."
        )

    async def can_access_match(self, user_id: str, match_id: str) -> bool:
        return False

    async def has_active_link(
        self, user_id: str, game_name: str, tag_line: str, region: str | None
    ) -> bool:
        return False

    async def get_user_linked_identities(
        self, user_id: str
    ) -> tuple[set[str], set[tuple[str, str]]]:
        return set(), set()

    async def get_player_progression(
        self,
        game_name: str,
        tag_line: str,
        *,
        region: str | None = None,
        user_id: str | None = None,
        include_recent_matches: bool = True,
    ) -> dict[str, Any]:
        matches: list[Any] = []
        try:
            if include_recent_matches:
                matches = await self.get_recent_matches(
                    game_name, tag_line, region=region, limit=20
                )
        except PlayerServiceRateLimitError:
            raise
        except PlayerServiceError:
            if region:
                raise
            matches = []
        except Exception:
            if region:
                raise
            matches = []
        reports = await self.list_coaching_reports(
            game_name, tag_line, region=region, limit=10, user_id=user_id
        )

        def _extract_focus_areas(
            reps: list[dict[str, Any]],
        ) -> tuple[list[str], list[str], list[dict[str, str]]]:
            def _provenance_date(value: object) -> datetime | None:
                try:
                    if isinstance(value, bool):
                        return None
                    if isinstance(value, (int, float)):
                        seconds = value / 1000 if value > 10**11 else value
                        return datetime.fromtimestamp(seconds, tz=UTC)
                    if isinstance(value, str):
                        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                        return (
                            parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
                        ).astimezone(UTC)
                except (ValueError, OverflowError, TypeError, OSError):
                    pass
                return None

            def _comparable_kd(
                payload: dict[str, Any],
            ) -> tuple[int, int, set[str], datetime, datetime] | None:
                count = payload.get("sample_matches")
                if (
                    payload.get("schema_version") != 2
                    or not isinstance(count, int)
                    or isinstance(count, bool)
                    or count < 1
                ):
                    return None
                for evidence in payload.get("evidence") or []:
                    if not isinstance(evidence, dict):
                        continue
                    numerator = evidence.get("numerator")
                    denominator = evidence.get("denominator")
                    recorded_value = evidence.get("value")
                    provenance = evidence.get("provenance")
                    if (
                        evidence.get("kind") != "calculated_metric"
                        or evidence.get("metric") != "kd_ratio"
                        or evidence.get("scope") != "player_sample"
                        or not isinstance(numerator, int)
                        or isinstance(numerator, bool)
                        or numerator < 0
                        or not isinstance(denominator, int)
                        or isinstance(denominator, bool)
                        or denominator <= 0
                        or not isinstance(recorded_value, (int, float))
                        or isinstance(recorded_value, bool)
                        or not math.isfinite(recorded_value)
                        or not isinstance(provenance, list)
                        or len(provenance) != count
                    ):
                        continue
                    ids = [
                        item.get("match_id")
                        for item in provenance
                        if isinstance(item, dict)
                    ]
                    if (
                        len(ids) != count
                        or not all(isinstance(item, str) and item for item in ids)
                        or len(set(ids)) != count
                    ):
                        continue
                    if any(
                        not isinstance(item.get("kills"), int)
                        or isinstance(item.get("kills"), bool)
                        or item["kills"] < 0
                        or not isinstance(item.get("deaths"), int)
                        or isinstance(item.get("deaths"), bool)
                        or item["deaths"] < 0
                        for item in provenance
                    ):
                        continue
                    if (
                        sum(item["kills"] for item in provenance) != numerator
                        or sum(item["deaths"] for item in provenance) != denominator
                    ):
                        continue
                    dates = [
                        _provenance_date(item.get("timestamp")) for item in provenance
                    ]
                    modes = [item.get("mode") for item in provenance]
                    if any(date is None for date in dates) or any(
                        not isinstance(mode, str)
                        or mode.casefold() not in {"competitive", "ranked"}
                        for mode in modes
                    ):
                        continue
                    value = round(numerator / denominator, 2)
                    if math.isfinite(value) and abs(recorded_value - value) < 0.005:
                        return numerator, denominator, set(ids), min(dates), max(dates)
                return None

            def _valid_priority(payload: dict[str, Any], item: object) -> bool:
                if payload.get("schema_version") != 2 or not isinstance(item, dict):
                    return False
                if (
                    not isinstance(item.get("id"), str)
                    or not isinstance(item.get("conclusion"), str)
                    or not item.get("evidence")
                ):
                    return False
                if item["id"] != "combat.low_kd":
                    return True
                return (
                    _comparable_kd(
                        {
                            "schema_version": 2,
                            "sample_matches": payload.get("sample_matches"),
                            "evidence": item["evidence"],
                        }
                    )
                    is not None
                )

            if not reps:
                return [], [], []
            latest = reps[0].get("payload") or {}
            latest_priorities = latest.get("grounded_priorities") or []
            active: list[str] = []
            evaluations: list[dict[str, str]] = []
            active_ids: set[str] = set()
            for item in latest_priorities:
                if not _valid_priority(latest, item):
                    continue
                priority_id = item.get("id")
                conclusion = item.get("conclusion")
                if not isinstance(priority_id, str) or not isinstance(conclusion, str):
                    continue
                if priority_id in active_ids:
                    continue
                active_ids.add(priority_id)
                active.append(conclusion)
                evaluations.append(
                    {"id": priority_id, "status": "active", "conclusion": conclusion}
                )
            resolved: list[str] = []
            seen = set(active_ids)
            for rep in reps[1:]:
                payload = rep.get("payload") or {}
                for item in payload.get("grounded_priorities") or []:
                    if not _valid_priority(payload, item):
                        continue
                    priority_id = item.get("id")
                    conclusion = item.get("conclusion")
                    if (
                        not isinstance(priority_id, str)
                        or not isinstance(conclusion, str)
                        or priority_id in seen
                    ):
                        continue
                    seen.add(priority_id)
                    current_kd = _comparable_kd(latest)
                    previous_kd = _comparable_kd(
                        {
                            "schema_version": payload.get("schema_version"),
                            "sample_matches": payload.get("sample_matches"),
                            "evidence": item.get("evidence"),
                        }
                    )
                    comparable = (
                        priority_id == "combat.low_kd"
                        and current_kd is not None
                        and previous_kd is not None
                        and is_low_kd(*previous_kd[:2])
                        and previous_kd[2].isdisjoint(current_kd[2])
                        and previous_kd[4] < current_kd[3]
                    )
                    status = (
                        "resolved"
                        if comparable and not is_low_kd(*current_kd[:2])
                        else (
                            "outside_ranking"
                            if len(latest_priorities) >= 2
                            else "not_evaluable"
                        )
                    )
                    evaluations.append(
                        {"id": priority_id, "status": status, "conclusion": conclusion}
                    )
                    if status == "resolved":
                        resolved.append(conclusion)
            for rep in reps:
                payload = rep.get("payload") or {}
                invalid_priorities = any(
                    not _valid_priority(payload, item)
                    for item in payload.get("grounded_priorities") or []
                )
                if (
                    (
                        payload.get("schema_version") != 2
                        or "grounded_priorities" not in payload
                        or invalid_priorities
                    )
                    and (
                        payload.get("critical_flaws")
                        or payload.get("critical_weaknesses")
                        or payload.get("grounded_priorities")
                    )
                    and not any(
                        item["id"] == "legacy.unverified" for item in evaluations
                    )
                ):
                    evaluations.append(
                        {
                            "id": "legacy.unverified",
                            "status": "historical_unverifiable",
                            "conclusion": (
                                "Informe histórico sin procedencia verificable"
                            ),
                        }
                    )
            current_kd = _comparable_kd(latest)
            if (
                not active
                and current_kd is not None
                and not is_low_kd(*current_kd[:2])
                and "combat.low_kd" not in seen
            ):
                evaluations.append(
                    {
                        "id": "combat.low_kd",
                        "status": "evaluated",
                        "conclusion": "K/D evaluado sin prioridad activa",
                    }
                )
            return active, resolved, evaluations

        if not matches:
            latest_weaknesses, resolved_areas, focus_evaluations = _extract_focus_areas(
                reports
            )

            return {
                "game_name": game_name,
                "tag_line": tag_line,
                "total_matches_analyzed": 0,
                "total_reports_generated": len(reports),
                "kd_metric": {
                    "name": "K/D Ratio",
                    "current": None,
                    "historical_avg": None,
                    "trend": "insufficient_data",
                    "change_pct": None,
                    "data_points": [],
                },
                "headshot_metric": None,
                "win_rate_metric": {
                    "name": "Win Rate %",
                    "current": None,
                    "historical_avg": None,
                    "trend": "insufficient_data",
                    "change_pct": None,
                    "data_points": [],
                },
                "resolved_focus_areas": resolved_areas,
                "active_focus_areas": latest_weaknesses,
                "focus_evaluations": focus_evaluations,
                "agent_trends": {},
                "trajectory_narrative": (
                    "No hay partidas recientes registradas para "
                    f"{game_name}#{tag_line}. La progresión no es evaluable."
                ),
            }

        def _match_time(match: PlayerMatch) -> float:
            value = match.timestamp
            if isinstance(value, (int, float)):
                return float(value) / 1000 if value > 10**11 else float(value)
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=UTC)
                return parsed.timestamp()
            except (ValueError, TypeError):
                return 0.0

        sorted_matches = sorted(matches, key=_match_time)

        kd_points = []
        win_points = []
        for match in sorted_matches:
            kd = round(match.kills / match.deaths, 2) if match.deaths else None
            is_win = (
                100.0
                if "win" in match.result.lower() or "vic" in match.result.lower()
                else 0.0
            )
            kd_points.append({"timestamp": match.timestamp, "value": kd})
            win_points.append({"timestamp": match.timestamp, "value": is_win})

        split = len(sorted_matches) // 2
        baseline_matches = sorted_matches[:split]
        recent_matches = sorted_matches[split:]

        def _aggregate_kd(group: list[PlayerMatch]) -> float | None:
            deaths = sum(match.deaths for match in group)
            return (
                round(sum(match.kills for match in group) / deaths, 2)
                if deaths
                else None
            )

        avg_kd_all = _aggregate_kd(sorted_matches)
        avg_kd_recent = _aggregate_kd(recent_matches)
        avg_kd_base = _aggregate_kd(baseline_matches)
        kd_change = (
            round(((avg_kd_recent - avg_kd_base) / avg_kd_base) * 100, 1)
            if avg_kd_recent is not None and avg_kd_base is not None and avg_kd_base > 0
            else None
        )
        if len(sorted_matches) < 4:
            kd_trend = "insufficient_data"
            kd_change = None
        elif kd_change is not None and kd_change >= 5.0:
            kd_trend = "improving"
        elif kd_change is not None and kd_change <= -5.0:
            kd_trend = "declining"
        elif kd_change is None:
            kd_trend = "insufficient_data"
        else:
            kd_trend = "stable"

        all_wins = [p["value"] for p in win_points]
        recent_wins = all_wins[split:]
        base_wins = all_wins[:split]
        avg_win_all = round(sum(all_wins) / len(all_wins), 1)
        avg_win_recent = round(sum(recent_wins) / len(recent_wins), 1)
        avg_win_base = round(sum(base_wins) / len(base_wins), 1) if base_wins else None
        win_change = (
            round(avg_win_recent - avg_win_base, 1)
            if avg_win_base is not None
            else None
        )
        if len(sorted_matches) < 4:
            win_trend = "insufficient_data"
            win_change = None
        elif win_change is not None and win_change >= 5.0:
            win_trend = "improving"
        elif win_change is not None and win_change <= -5.0:
            win_trend = "declining"
        else:
            win_trend = "stable"

        hs_val = None
        if region is None:
            try:
                stats = await self.get_stats_overview(game_name, tag_line)
                hs_val = float(stats.headshot_pct)
            except Exception:
                pass

        agent_stats: dict[str, dict[str, Any]] = {}
        for match in sorted_matches:
            agent = match.agent_name or "Unknown"
            if agent not in agent_stats:
                agent_stats[agent] = {
                    "matches": 0,
                    "wins": 0,
                    "kills": 0,
                    "deaths": 0,
                }
            agent_stats[agent]["matches"] += 1
            if "win" in match.result.lower() or "vic" in match.result.lower():
                agent_stats[agent]["wins"] += 1
            agent_stats[agent]["kills"] += match.kills
            agent_stats[agent]["deaths"] += match.deaths

        agent_trends = {
            agent: {
                "matches_played": s["matches"],
                "win_pct": round((s["wins"] / s["matches"]) * 100, 1),
                "avg_kd": round(s["kills"] / s["deaths"], 2) if s["deaths"] else None,
            }
            for agent, s in agent_stats.items()
        }

        latest_weaknesses, resolved_areas, focus_evaluations = _extract_focus_areas(
            reports
        )

        trend_labels = {
            "stable": "estable",
            "improving": "ascendente",
            "declining": "descendente",
            "insufficient_data": "no evaluable",
        }
        if avg_kd_all is None:
            narrative = (
                f"K/D indefinido para {game_name}#{tag_line}: ninguna partida "
                "registra muertes. No se puede evaluar su tendencia. "
                f"Porcentaje de victorias reciente: {avg_win_recent}%."
            )
        elif len(sorted_matches) < 4:
            narrative = (
                "Muestra insuficiente para una tendencia consolidada de "
                f"{game_name}#{tag_line} ({len(sorted_matches)} partidas)."
            )
        elif kd_trend == "insufficient_data":
            narrative = (
                "No hay base comparable para la tendencia K/D de "
                f"{game_name}#{tag_line}. Porcentaje de victorias reciente: "
                f"{avg_win_recent}% (tendencia {trend_labels[win_trend]})."
            )
        else:
            narrative = (
                f"La muestra de {game_name}#{tag_line} presenta una tendencia K/D "
                f"{trend_labels[kd_trend]} ({avg_kd_recent} reciente frente a "
                f"{avg_kd_all} de media) y una tendencia {trend_labels[win_trend]} "
                f"del porcentaje de victorias ({avg_win_recent}%). "
                "Estas tendencias descriptivas no demuestran una mejora significativa."
            )

        return {
            "game_name": game_name,
            "tag_line": tag_line,
            "total_matches_analyzed": len(matches),
            "total_reports_generated": len(reports),
            "kd_metric": {
                "name": "K/D Ratio",
                "current": avg_kd_recent,
                "historical_avg": avg_kd_all,
                "trend": kd_trend,
                "change_pct": kd_change,
                "data_points": kd_points,
            },
            "headshot_metric": (
                {
                    "name": "Headshot %",
                    "current": hs_val,
                    "historical_avg": hs_val,
                    "trend": "stable",
                    "change_pct": 0.0,
                    "data_points": [],
                }
                if hs_val is not None
                else None
            ),
            "win_rate_metric": {
                "name": "Win Rate %",
                "current": avg_win_recent,
                "historical_avg": avg_win_all,
                "trend": win_trend,
                "change_pct": win_change,
                "data_points": win_points,
            },
            "resolved_focus_areas": resolved_areas,
            "active_focus_areas": latest_weaknesses,
            "focus_evaluations": focus_evaluations,
            "agent_trends": agent_trends,
            "trajectory_narrative": narrative,
        }

    async def sync_player_coaching(
        self,
        game_name: str,
        tag_line: str,
        *,
        region: str | None = None,
        user_id: str | None = None,
    ) -> dict[str, Any]:
        await self.invalidate_player_cache(game_name, tag_line)
        try:
            matches = await self.get_recent_matches(
                game_name, tag_line, region=region, limit=20
            )
        except PlayerServiceRateLimitError:
            raise
        except PlayerServiceError:
            if region:
                raise
            matches = []
        except Exception:
            if region:
                raise
            matches = []
        reports = await self.list_coaching_reports(
            game_name, tag_line, region=region, limit=1, user_id=user_id
        )
        new_report_needed = len(reports) == 0 or len(matches) > 0
        report_id = None
        if new_report_needed and matches:
            report = await self.generate_coaching_report(
                game_name, tag_line, region=region, limit=5, user_id=user_id
            )
            report_id = report.get("id")

        return {
            "synced": True,
            "game_name": game_name,
            "tag_line": tag_line,
            "new_report_generated": bool(report_id is not None),
            "report_id": report_id,
            "matches_synced": len(matches),
            "synced_at": datetime.now(UTC).isoformat(),
        }

    async def sync_all_tracked_accounts(self) -> dict[str, Any]:
        return {
            "synced_accounts_count": 0,
            "details": [],
        }

    async def ingest_vision_match(
        self,
        match: PlayerMatch,
        game_name: str,
        tag_line: str,
    ) -> bool:
        """Persist a vision-extracted match into history when persistence is active."""
        return False

    async def get_match_timeline(
        self,
        match_id: str,
        player_identifier: str | None = None,
    ) -> MatchTimelineResponse:
        match_detail = await self.get_match(match_id)
        return TimelineService.parse_match_timeline(
            match_detail, player_identifier=player_identifier
        )

    async def get_player_timeline_analytics(
        self,
        game_name: str,
        tag_line: str,
        *,
        region: str | None = None,
        limit: int = 5,
    ) -> PlayerTimelineAnalyticsResponse:
        try:
            profile = await self.get_player(game_name, tag_line)
            player_ident = profile.puuid or f"{game_name}#{tag_line}"
        except Exception:
            player_ident = f"{game_name}#{tag_line}"

        match_details: list[dict[str, Any]] = []
        try:
            recent_matches = await self.get_recent_matches(
                game_name, tag_line, region=region, limit=limit
            )
            for m in recent_matches:
                try:
                    detail = await self.get_match(m.match_id)
                    match_details.append(detail)
                except Exception:
                    continue
        except Exception:
            pass

        return TimelineService.aggregate_player_timeline_analytics(
            match_details,
            player_identifier=player_ident,
            game_name=game_name,
            tag_line=tag_line,
        )

    async def close(self) -> None:
        results = await asyncio.gather(
            *(provider.close() for provider in self._providers), return_exceptions=True
        )
        for result in results:
            if isinstance(result, Exception):
                logger.warning("Provider cleanup failed: %s", type(result).__name__)
