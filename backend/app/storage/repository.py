import copy
import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import create_engine, delete, event, func, select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .models import (
    Base,
    CoachingReportRecord,
    LinkedAccountRecord,
    MatchRecord,
    PlayerMatchHistory,
    PlayerRecord,
    PlayerSnapshot,
    UserRecord,
)


def request_key(operation: str, parameters: dict[str, Any]) -> str:
    encoded = json.dumps([operation, parameters], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def provider_datetime(value: int | str | None) -> datetime | None:
    try:
        if isinstance(value, int) and not isinstance(value, bool):
            return datetime.fromtimestamp(value / 1000, UTC)
        if isinstance(value, str):
            parsed = datetime.fromisoformat(value)
            return parsed.astimezone(UTC) if parsed.tzinfo is not None else None
    except (ValueError, OverflowError, OSError):
        pass
    return None


def _pseudonym_digest(raw_identifier: str, match_id: str | None = None) -> str:
    scope = f"{match_id}:{raw_identifier}" if match_id else raw_identifier
    return hashlib.sha256(f"valorant-ai-coach:gdpr:{scope}".encode()).hexdigest()[:12]


def sanitize_match_detail(
    detail: dict[str, Any],
    *,
    consented_puuids: set[str] | None = None,
    consented_riot_ids: set[tuple[str, str]] | None = None,
    match_id: str | None = None,
) -> dict[str, Any]:
    """Pseudonymize third-party player identifiers in a match detail payload.

    Preserves full tactical telemetry (roundResults, weapons, economies, teams,
    characters, timestamps) and retains identifiers for consented/linked players
    while replacing third-party Riot IDs and PUUIDs with deterministic per-match
    pseudonyms so timeline cross-references remain intact.
    Note: This is data minimization / pseudonymization, not legal anonymization.
    """
    if not isinstance(detail, dict):
        return detail
    players = detail.get("players")
    if not isinstance(players, list) or not players:
        return detail

    effective_match_id = match_id
    if not effective_match_id:
        info = detail.get("matchInfo")
        if isinstance(info, dict) and isinstance(info.get("matchId"), str):
            effective_match_id = info["matchId"]

    norm_puuids = {
        p.strip().lower() for p in (consented_puuids or set()) if p and p.strip()
    }
    norm_riot_ids = {
        (g.strip().lower(), t.strip().lower())
        for g, t in (consented_riot_ids or set())
        if g and t
    }

    needs_sanitization = False
    for p in players:
        if not isinstance(p, dict):
            continue
        gname = str(p.get("gameName") or "").strip()
        tag = str(p.get("tagLine") or "").strip()
        puuid = str(p.get("puuid") or "").strip()
        if not gname and not tag:
            continue
        if puuid.startswith("anon-") and tag == "ANON" and "partyId" not in p:
            continue
        if (puuid and puuid.lower() in norm_puuids) or (
            gname and tag and (gname.lower(), tag.lower()) in norm_riot_ids
        ):
            continue
        needs_sanitization = True
        break

    if not needs_sanitization:
        return detail

    sanitized = copy.deepcopy(detail)
    puuid_map: dict[str, str] = {}

    for p in sanitized.get("players", []):
        if not isinstance(p, dict):
            continue
        gname = str(p.get("gameName") or "").strip()
        tag = str(p.get("tagLine") or "").strip()
        puuid = str(p.get("puuid") or "").strip()
        if not gname and not tag:
            continue
        if puuid.startswith("anon-") and tag == "ANON":
            p.pop("partyId", None)
            continue
        if (puuid and puuid.lower() in norm_puuids) or (
            gname and tag and (gname.lower(), tag.lower()) in norm_riot_ids
        ):
            continue

        seed = puuid or f"{gname}#{tag}"
        digest = _pseudonym_digest(seed, effective_match_id)
        anon_puuid = f"anon-{digest}"
        if puuid:
            puuid_map[puuid] = anon_puuid
            p["puuid"] = anon_puuid
        p["gameName"] = f"Player-{digest[:6]}"
        p["tagLine"] = "ANON"
        p.pop("partyId", None)

    if puuid_map:
        for r in sanitized.get("roundResults", []):
            if not isinstance(r, dict):
                continue
            for key in ("bombPlanter", "bombDefuser"):
                val = r.get(key)
                if isinstance(val, str) and val in puuid_map:
                    r[key] = puuid_map[val]
            for loc_key in ("plantPlayerLocations", "defusePlayerLocations"):
                for loc in r.get(loc_key) or []:
                    if isinstance(loc, dict):
                        lp = loc.get("puuid")
                        if isinstance(lp, str) and lp in puuid_map:
                            loc["puuid"] = puuid_map[lp]
            for ps in r.get("playerStats") or []:
                if not isinstance(ps, dict):
                    continue
                ps_puuid = ps.get("puuid")
                if isinstance(ps_puuid, str) and ps_puuid in puuid_map:
                    ps["puuid"] = puuid_map[ps_puuid]
                for k in ps.get("kills") or []:
                    if not isinstance(k, dict):
                        continue
                    for k_field in ("killer", "victim"):
                        kv = k.get(k_field)
                        if isinstance(kv, str) and kv in puuid_map:
                            k[k_field] = puuid_map[kv]
                    assistants = k.get("assistants")
                    if isinstance(assistants, list):
                        k["assistants"] = [
                            puuid_map.get(a, a) if isinstance(a, str) else a
                            for a in assistants
                        ]
                    for loc in k.get("playerLocations") or []:
                        if isinstance(loc, dict):
                            lp = loc.get("puuid")
                            if isinstance(lp, str) and lp in puuid_map:
                                loc["puuid"] = puuid_map[lp]
                for dmg in ps.get("damage") or []:
                    if isinstance(dmg, dict):
                        rec = dmg.get("receiver")
                        if isinstance(rec, str) and rec in puuid_map:
                            dmg["receiver"] = puuid_map[rec]

        for coach in sanitized.get("coaches") or []:
            if isinstance(coach, dict):
                cp = coach.get("puuid")
                if isinstance(cp, str) and cp in puuid_map:
                    coach["puuid"] = puuid_map[cp]

    return sanitized


class SQLPlayerStore:
    def __init__(self, url: str, *, ttl_seconds: int, test_mode: bool = False) -> None:
        parsed = make_url(url)
        if parsed.drivername in ("sqlite", "sqlite+pysqlite") and test_mode:
            options = {"connect_args": {"check_same_thread": False}}
            self._insert = sqlite_insert
        elif parsed.drivername == "postgresql+psycopg":
            options = {"connect_args": {"connect_timeout": 10}}
            self._insert = postgres_insert
        else:
            raise RuntimeError(
                "Player storage requires PostgreSQL (SQLite is test-only)."
            )
        self.engine = create_engine(parsed, pool_pre_ping=True, **options)
        self.ttl_seconds = ttl_seconds
        if parsed.drivername in ("sqlite", "sqlite+pysqlite"):
            event.listen(self.engine, "connect", self._enable_sqlite_foreign_keys)
        try:
            with Session(self.engine) as session:
                for table in Base.metadata.sorted_tables:
                    session.execute(select(table).limit(0))
        except SQLAlchemyError:
            self.close()
            raise RuntimeError(
                "Player storage is unavailable. Run the explicit Alembic migration "
                "and verify database access."
            ) from None

    @staticmethod
    def _enable_sqlite_foreign_keys(connection, connection_record) -> None:
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()

    def _upsert(self, session: Session, model, values: dict[str, Any]) -> None:
        keys = [column.name for column in model.__table__.primary_key]
        statement = self._insert(model).values(**values)
        session.execute(
            statement.on_conflict_do_update(
                index_elements=keys,
                set_={key: value for key, value in values.items() if key not in keys},
            )
        )

    def get(self, key: str) -> Any | None:
        with Session(self.engine) as session:
            snapshot = session.get(PlayerSnapshot, key)
            if snapshot is None or snapshot.expires_at <= datetime.now(UTC):
                return None
            return snapshot.payload

    def put(
        self,
        key: str,
        operation: str,
        parameters: dict[str, Any],
        payload: Any,
        providers: list[str],
    ) -> None:
        json.dumps(payload, allow_nan=False)
        now = datetime.now(UTC)
        identity = {
            name: parameters[name]
            for name in ("game_name", "tag_line")
            if name in parameters
        }
        player_id = request_key("identity", identity) if len(identity) == 2 else None
        with Session(self.engine) as session, session.begin():
            if player_id is not None:
                player_values = {
                    "id": player_id,
                    **identity,
                    "observed_at": now,
                }
                if operation == "profile":
                    player_values.update(
                        {
                            name: payload.get(name)
                            for name in (
                                "game_name",
                                "tag_line",
                                "puuid",
                                "region",
                                "source",
                            )
                        }
                    )
                    self._upsert(session, PlayerRecord, player_values)
                else:
                    session.execute(
                        self._insert(PlayerRecord)
                        .values(**player_values)
                        .on_conflict_do_nothing(index_elements=["id"])
                    )
            if operation == "matches":
                # Shared match rows must acquire locks in the same order across players.
                for match in sorted(
                    payload, key=lambda item: (item["provider"], item["match_id"])
                ):
                    provider = match["provider"]
                    self._upsert(
                        session,
                        MatchRecord,
                        {
                            "provider": provider,
                            "match_id": match["match_id"],
                            "map_name": match["map_name"],
                            "mode": match["mode"],
                            "provider_timestamp": match["timestamp"],
                            "started_at": provider_datetime(match["timestamp"]),
                            "observed_at": now,
                        },
                    )
                    self._upsert(
                        session,
                        PlayerMatchHistory,
                        {
                            "player_id": player_id,
                            "provider": provider,
                            "match_id": match["match_id"],
                            "payload": match,
                            "observed_at": now,
                        },
                    )
            elif operation == "match_detail":
                payload = self._sanitize_match_detail_in_session(session, payload)
                info = payload["matchInfo"]
                values = {
                    "provider": "riot",
                    "match_id": info["matchId"],
                    "detail": payload,
                    "observed_at": now,
                }
                if "gameStartMillis" in info:
                    values.update(
                        {
                            "provider_timestamp": info["gameStartMillis"],
                            "started_at": provider_datetime(info["gameStartMillis"]),
                        }
                    )
                if "mapId" in info:
                    values["map_name"] = info["mapId"]
                self._upsert(session, MatchRecord, values)
            self._upsert(
                session,
                PlayerSnapshot,
                {
                    "key": key,
                    "operation": operation,
                    "player_id": player_id,
                    "payload": payload,
                    "providers": providers,
                    "observed_at": now,
                    "expires_at": now + timedelta(seconds=self.ttl_seconds),
                },
            )

    def _consented_identities(
        self, session: Session, user_id: str | None = None
    ) -> tuple[set[str], set[tuple[str, str]]]:
        consented_puuids: set[str] = set()
        consented_riot_ids: set[tuple[str, str]] = set()
        if user_id is None:
            for gname, tag, puuid in session.execute(
                select(
                    PlayerRecord.game_name,
                    PlayerRecord.tag_line,
                    PlayerRecord.puuid,
                )
            ).all():
                if gname and tag:
                    consented_riot_ids.add((gname, tag))
                if puuid:
                    consented_puuids.add(puuid)
        statement = select(
            LinkedAccountRecord.game_name,
            LinkedAccountRecord.tag_line,
            LinkedAccountRecord.puuid,
        )
        if user_id is not None:
            statement = statement.where(LinkedAccountRecord.user_id == user_id)
        for gname, tag, puuid in session.execute(statement).all():
            if gname and tag:
                consented_riot_ids.add((gname, tag))
            if puuid:
                consented_puuids.add(puuid)
        return consented_puuids, consented_riot_ids

    def _sanitize_match_detail_in_session(
        self, session: Session, payload: dict[str, Any]
    ) -> dict[str, Any]:
        consented_puuids, consented_riot_ids = self._consented_identities(session)
        return sanitize_match_detail(
            payload,
            consented_puuids=consented_puuids,
            consented_riot_ids=consented_riot_ids,
        )

    def get_user_linked_identities(
        self, user_id: str
    ) -> tuple[set[str], set[tuple[str, str]]]:
        with Session(self.engine) as session:
            return self._consented_identities(session, user_id=user_id)

    def save_coaching_report(
        self,
        player_id: str,
        payload: dict[str, Any],
        evidence: list[dict[str, Any]],
        provider: str = "orchestrator",
        report_id: str | None = None,
        identity: dict[str, str] | None = None,
        owner_user_id: str | None = None,
    ) -> str:
        rep_id = report_id or str(uuid.uuid4())
        json.dumps(payload, allow_nan=False)
        json.dumps(evidence, allow_nan=False)
        now = datetime.now(UTC)
        if "created_at" in payload:
            raw_ts = payload["created_at"]
            if isinstance(raw_ts, str):
                try:
                    candidate = raw_ts.strip()
                    if candidate.endswith("Z") or candidate.endswith("z"):
                        candidate = candidate[:-1] + "+00:00"
                    parsed = datetime.fromisoformat(candidate)
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=UTC)
                    now = parsed.astimezone(UTC)
                except (ValueError, TypeError):
                    pass
            elif isinstance(raw_ts, datetime):
                if raw_ts.tzinfo is None:
                    raw_ts = raw_ts.replace(tzinfo=UTC)
                now = raw_ts.astimezone(UTC)
        payload["created_at"] = now.isoformat()
        with Session(self.engine) as session, session.begin():
            if identity:
                session.execute(
                    self._insert(PlayerRecord)
                    .values(
                        id=player_id,
                        game_name=identity.get("game_name", "Player"),
                        tag_line=identity.get("tag_line", "000"),
                        observed_at=now,
                    )
                    .on_conflict_do_nothing(index_elements=["id"])
                )
            self._upsert(
                session,
                CoachingReportRecord,
                {
                    "id": rep_id,
                    "player_id": player_id,
                    "owner_user_id": owner_user_id,
                    "schema_version": payload.get("schema_version", 1),
                    "provider": provider,
                    "payload": payload,
                    "evidence": evidence,
                    "created_at": now,
                },
            )
        return rep_id

    def get_coaching_report(self, report_id: str) -> dict[str, Any] | None:
        with Session(self.engine) as session:
            record = session.get(CoachingReportRecord, report_id)
            if record is None:
                return None
            player = (
                session.get(PlayerRecord, record.player_id)
                if record.player_id
                else None
            )
            return {
                "id": record.id,
                "player_id": record.player_id,
                "owner_user_id": record.owner_user_id,
                "player_name": player.game_name if player else None,
                "player_tag": player.tag_line if player else None,
                "schema_version": record.schema_version,
                "provider": record.provider,
                "payload": record.payload,
                "evidence": record.evidence,
                "created_at": record.created_at.isoformat(),
            }

    def get_match_record(
        self, match_id: str, provider: str = "riot"
    ) -> dict[str, Any] | None:
        with Session(self.engine) as session:
            record = session.get(MatchRecord, (provider, match_id))
            if record is None or record.detail is None:
                return None
            return record.detail

    def user_has_match_history(self, user_id: str, match_id: str) -> bool:
        """Authorize stored match detail through an active linked history."""
        with Session(self.engine) as session:
            statement = (
                select(PlayerMatchHistory.player_id)
                .join(PlayerRecord, PlayerRecord.id == PlayerMatchHistory.player_id)
                .join(
                    LinkedAccountRecord,
                    (
                        func.lower(LinkedAccountRecord.game_name)
                        == func.lower(PlayerRecord.game_name)
                    )
                    & (
                        func.lower(LinkedAccountRecord.tag_line)
                        == func.lower(PlayerRecord.tag_line)
                    ),
                )
                .where(
                    LinkedAccountRecord.user_id == user_id,
                    PlayerMatchHistory.provider == "riot",
                    PlayerMatchHistory.match_id == match_id,
                )
                .limit(1)
            )
            return session.scalar(statement) is not None

    def get_player_puuid(self, player_id: str) -> str | None:
        with Session(self.engine) as session:
            record = session.get(PlayerRecord, player_id)
            if record and record.puuid:
                return record.puuid
            return None

    def update_player_puuid(self, player_id: str, puuid: str) -> None:
        with Session(self.engine) as session, session.begin():
            record = session.get(PlayerRecord, player_id)
            if record:
                record.puuid = puuid

    def get_player_match_summaries(
        self, player_id: str, limit: int = 10
    ) -> dict[str, dict[str, Any]]:
        with Session(self.engine) as session:
            statement = (
                select(PlayerMatchHistory)
                .where(PlayerMatchHistory.player_id == player_id)
                .order_by(PlayerMatchHistory.observed_at.desc())
                .limit(limit)
            )
            histories = session.execute(statement).scalars().all()
            return {
                h.match_id: h.payload for h in histories if isinstance(h.payload, dict)
            }

    def list_player_match_details(
        self, player_id: str, limit: int = 10
    ) -> list[dict[str, Any]]:
        with Session(self.engine) as session:
            statement = (
                select(MatchRecord)
                .join(
                    PlayerMatchHistory,
                    (PlayerMatchHistory.provider == MatchRecord.provider)
                    & (PlayerMatchHistory.match_id == MatchRecord.match_id),
                )
                .where(
                    PlayerMatchHistory.player_id == player_id,
                    MatchRecord.detail.isnot(None),
                )
                .order_by(PlayerMatchHistory.observed_at.desc())
                .limit(limit)
            )
            records = session.execute(statement).scalars().all()
            return [r.detail for r in records if r.detail is not None]

    def list_coaching_reports(
        self,
        player_id: str,
        limit: int = 10,
        game_name: str | None = None,
        tag_line: str | None = None,
        region: str | None = None,
        owner_user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        with Session(self.engine) as session:
            target_ids = {player_id}
            if game_name and tag_line:
                alt_ids = session.scalars(
                    select(PlayerRecord.id).where(
                        func.lower(PlayerRecord.game_name) == game_name.lower(),
                        func.lower(PlayerRecord.tag_line) == tag_line.lower(),
                    )
                ).all()
                target_ids.update(alt_ids)
            statement = (
                select(CoachingReportRecord)
                .where(CoachingReportRecord.player_id.in_(target_ids))
                .order_by(CoachingReportRecord.created_at.desc())
                .limit(limit)
            )
            if region:
                statement = statement.where(
                    func.lower(CoachingReportRecord.payload["region"].as_string())
                    == region.lower()
                )
            if owner_user_id is not None:
                statement = statement.where(
                    CoachingReportRecord.owner_user_id == owner_user_id
                )
            records = session.execute(statement).scalars().all()
            return [
                {
                    "id": record.id,
                    "player_id": record.player_id,
                    "schema_version": record.schema_version,
                    "provider": record.provider,
                    "payload": record.payload,
                    "evidence": record.evidence,
                    "created_at": record.created_at.isoformat(),
                }
                for record in records
            ]

    def ping(self) -> bool:
        try:
            with Session(self.engine) as session:
                session.execute(select(1))
            return True
        except Exception:
            return False

    def prune_expired_snapshots(self) -> int:
        now = datetime.now(UTC)
        with Session(self.engine) as session, session.begin():
            statement = delete(PlayerSnapshot).where(PlayerSnapshot.expires_at <= now)
            result = session.execute(statement)
            return int(result.rowcount or 0)

    def invalidate_player_cache(self, player_id: str) -> int:
        with Session(self.engine) as session, session.begin():
            statement = delete(PlayerSnapshot).where(
                PlayerSnapshot.player_id == player_id
            )
            result = session.execute(statement)
            return int(result.rowcount or 0)

    def create_user(
        self, email: str, hashed_password: str, is_admin: bool = False
    ) -> dict[str, Any]:
        normalized_email = email.strip().lower()
        now = datetime.now(UTC)
        user_id = str(uuid.uuid4())
        with Session(self.engine) as session, session.begin():
            existing = session.execute(
                select(UserRecord).where(UserRecord.email == normalized_email)
            ).scalar_one_or_none()
            if existing is not None:
                raise ValueError("User with this email already exists")
            user = UserRecord(
                id=user_id,
                email=normalized_email,
                hashed_password=hashed_password,
                is_active=True,
                is_admin=is_admin,
                created_at=now,
            )
            session.add(user)
        return {
            "id": user_id,
            "email": normalized_email,
            "is_active": True,
            "is_admin": is_admin,
            "created_at": now.isoformat(),
        }

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        normalized_email = email.strip().lower()
        with Session(self.engine) as session:
            user = session.execute(
                select(UserRecord).where(UserRecord.email == normalized_email)
            ).scalar_one_or_none()
            if user is None:
                return None
            return {
                "id": user.id,
                "email": user.email,
                "hashed_password": user.hashed_password,
                "is_active": user.is_active,
                "is_admin": user.is_admin,
                "created_at": user.created_at.isoformat(),
            }

    def get_user_by_id(self, user_id: str) -> dict[str, Any] | None:
        with Session(self.engine) as session:
            user = session.get(UserRecord, user_id)
            if user is None:
                return None
            return {
                "id": user.id,
                "email": user.email,
                "is_active": user.is_active,
                "is_admin": user.is_admin,
                "created_at": user.created_at.isoformat(),
            }

    def update_password_hash(self, user_id: str, hashed_password: str) -> bool:
        with Session(self.engine) as session, session.begin():
            user = session.get(UserRecord, user_id)
            if user is None:
                return False
            user.hashed_password = hashed_password
            return True

    def link_player_account(
        self,
        user_id: str,
        game_name: str,
        tag_line: str,
        puuid: str | None = None,
        region: str | None = None,
        is_primary: bool = False,
    ) -> dict[str, Any]:
        link_id = str(uuid.uuid4())
        now = datetime.now(UTC)
        with Session(self.engine) as session, session.begin():
            # Serialize links for one user, including concurrent retries.
            session.execute(
                select(UserRecord.id).where(UserRecord.id == user_id).with_for_update()
            ).scalar_one()
            existing_query = select(LinkedAccountRecord).where(
                LinkedAccountRecord.user_id == user_id,
                func.lower(LinkedAccountRecord.game_name) == game_name.lower(),
                func.lower(LinkedAccountRecord.tag_line) == tag_line.lower(),
            )
            if region is None:
                existing_query = existing_query.where(
                    LinkedAccountRecord.region.is_(None)
                )
            else:
                existing_query = existing_query.where(
                    func.lower(LinkedAccountRecord.region) == region.lower()
                )
            existing = session.scalar(existing_query)
            if existing is not None:
                if is_primary and not existing.is_primary:
                    session.execute(
                        update(LinkedAccountRecord)
                        .where(LinkedAccountRecord.user_id == user_id)
                        .values(is_primary=False)
                    )
                    existing.is_primary = True
                return {
                    "id": existing.id,
                    "user_id": existing.user_id,
                    "game_name": existing.game_name,
                    "tag_line": existing.tag_line,
                    "puuid": existing.puuid,
                    "region": existing.region,
                    "is_primary": existing.is_primary,
                    "linked_at": existing.linked_at.isoformat(),
                    "last_synced_at": (
                        existing.last_synced_at.isoformat()
                        if existing.last_synced_at
                        else None
                    ),
                }
            if is_primary:
                session.execute(
                    update(LinkedAccountRecord)
                    .where(LinkedAccountRecord.user_id == user_id)
                    .values(is_primary=False)
                )
            account = LinkedAccountRecord(
                id=link_id,
                user_id=user_id,
                game_name=game_name,
                tag_line=tag_line,
                puuid=puuid,
                region=region,
                is_primary=is_primary,
                linked_at=now,
            )
            session.add(account)
        return {
            "id": link_id,
            "user_id": user_id,
            "game_name": game_name,
            "tag_line": tag_line,
            "puuid": puuid,
            "region": region,
            "is_primary": is_primary,
            "linked_at": now.isoformat(),
            "last_synced_at": None,
        }

    def list_linked_accounts(self, user_id: str) -> list[dict[str, Any]]:
        with Session(self.engine) as session:
            accounts = (
                session.execute(
                    select(LinkedAccountRecord)
                    .where(LinkedAccountRecord.user_id == user_id)
                    .order_by(LinkedAccountRecord.linked_at.desc())
                )
                .scalars()
                .all()
            )
            return [
                {
                    "id": acc.id,
                    "user_id": acc.user_id,
                    "game_name": acc.game_name,
                    "tag_line": acc.tag_line,
                    "puuid": acc.puuid,
                    "region": acc.region,
                    "is_primary": acc.is_primary,
                    "linked_at": acc.linked_at.isoformat(),
                    "last_synced_at": (
                        acc.last_synced_at.isoformat() if acc.last_synced_at else None
                    ),
                }
                for acc in accounts
            ]

    def has_active_link(
        self, user_id: str, game_name: str, tag_line: str, region: str | None
    ) -> bool:
        with Session(self.engine) as session:
            statement = select(LinkedAccountRecord.id).where(
                LinkedAccountRecord.user_id == user_id,
                func.lower(LinkedAccountRecord.game_name) == game_name.lower(),
                func.lower(LinkedAccountRecord.tag_line) == tag_line.lower(),
            )
            if region is not None:
                statement = statement.where(
                    func.lower(LinkedAccountRecord.region) == region.lower()
                )
            return session.scalar(statement.limit(1)) is not None

    def get_linked_account(
        self, account_id: str, user_id: str
    ) -> dict[str, Any] | None:
        with Session(self.engine) as session:
            acc = session.execute(
                select(LinkedAccountRecord).where(
                    LinkedAccountRecord.id == account_id,
                    LinkedAccountRecord.user_id == user_id,
                )
            ).scalar_one_or_none()
            if acc is None:
                return None
            return {
                "id": acc.id,
                "user_id": acc.user_id,
                "game_name": acc.game_name,
                "tag_line": acc.tag_line,
                "puuid": acc.puuid,
                "region": acc.region,
                "is_primary": acc.is_primary,
                "linked_at": acc.linked_at.isoformat(),
                "last_synced_at": (
                    acc.last_synced_at.isoformat() if acc.last_synced_at else None
                ),
            }

    def delete_linked_account(self, account_id: str, user_id: str) -> bool:
        with Session(self.engine) as session, session.begin():
            result = session.execute(
                delete(LinkedAccountRecord).where(
                    LinkedAccountRecord.id == account_id,
                    LinkedAccountRecord.user_id == user_id,
                )
            )
            return bool(result.rowcount and result.rowcount > 0)

    def delete_user(self, user_id: str) -> bool:
        """Purge owned reports and accounts, retaining profiles used by others."""
        with Session(self.engine) as session, session.begin():
            user = session.get(UserRecord, user_id)
            if user is None:
                return False
            accounts = session.scalars(
                select(LinkedAccountRecord).where(
                    LinkedAccountRecord.user_id == user_id
                )
            ).all()
            session.execute(
                delete(CoachingReportRecord).where(
                    CoachingReportRecord.owner_user_id == user_id
                )
            )
            orphan_candidates: set[tuple[str, str]] = set()
            for account in accounts:
                other_link = session.scalar(
                    select(LinkedAccountRecord.id).where(
                        LinkedAccountRecord.user_id != user_id,
                        func.lower(LinkedAccountRecord.game_name)
                        == account.game_name.lower(),
                        func.lower(LinkedAccountRecord.tag_line)
                        == account.tag_line.lower(),
                    )
                )
                if other_link is not None:
                    continue
                player_id = request_key(
                    "identity",
                    {"game_name": account.game_name, "tag_line": account.tag_line},
                )
                other_report = session.scalar(
                    select(CoachingReportRecord.id).where(
                        CoachingReportRecord.player_id == player_id
                    )
                )
                if other_report is None:
                    player = session.get(PlayerRecord, player_id)
                    if player is not None:
                        orphan_candidates.update(
                            session.execute(
                                select(
                                    PlayerMatchHistory.provider,
                                    PlayerMatchHistory.match_id,
                                ).where(PlayerMatchHistory.player_id == player_id)
                            ).all()
                        )
                        session.delete(player)
            session.flush()
            for provider, match_id in orphan_candidates:
                still_used = session.scalar(
                    select(PlayerMatchHistory.player_id).where(
                        PlayerMatchHistory.provider == provider,
                        PlayerMatchHistory.match_id == match_id,
                    )
                )
                if still_used is None:
                    match = session.get(MatchRecord, (provider, match_id))
                    if match is not None:
                        session.delete(match)
                    session.execute(
                        delete(PlayerSnapshot).where(
                            PlayerSnapshot.key
                            == request_key("match_detail", {"match_id": match_id}),
                            PlayerSnapshot.operation == "match_detail",
                        )
                    )
            session.delete(user)
            return True

    def get_tracked_accounts(self) -> list[dict[str, Any]]:
        with Session(self.engine) as session:
            accounts = (
                session.execute(
                    select(LinkedAccountRecord)
                    .where(LinkedAccountRecord.is_primary.is_(True))
                    .order_by(LinkedAccountRecord.linked_at.desc())
                )
                .scalars()
                .all()
            )
            return [
                {
                    "id": acc.id,
                    "user_id": acc.user_id,
                    "game_name": acc.game_name,
                    "tag_line": acc.tag_line,
                    "puuid": acc.puuid,
                    "region": acc.region,
                    "is_primary": acc.is_primary,
                    "linked_at": acc.linked_at.isoformat(),
                    "last_synced_at": (
                        acc.last_synced_at.isoformat() if acc.last_synced_at else None
                    ),
                }
                for acc in accounts
            ]

    def update_account_sync_time(
        self,
        game_name: str,
        tag_line: str,
        user_id: str | None = None,
        region: str | None = None,
    ) -> bool:
        now = datetime.now(UTC)
        with Session(self.engine) as session, session.begin():
            query = update(LinkedAccountRecord).where(
                LinkedAccountRecord.game_name == game_name,
                LinkedAccountRecord.tag_line == tag_line,
            )
            if user_id is not None:
                query = query.where(LinkedAccountRecord.user_id == user_id)
            if region is not None:
                query = query.where(LinkedAccountRecord.region == region)
            result = session.execute(query.values(last_synced_at=now))
            return bool(result.rowcount and result.rowcount > 0)

    def close(self) -> None:
        self.engine.dispose()
