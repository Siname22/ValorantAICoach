"""Owner-scoped acquisitions reuse snapshots, never the global match cache."""

import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import delete, or_, select, text, update
from sqlalchemy.orm import Session

from backend.app.domain.models import (
    PlayerMatch,
    PlayerNotFoundError,
    PlayerServiceUnavailableError,
)
from backend.app.storage.models import LinkedAccountRecord, PlayerSnapshot, UserRecord
from backend.app.storage.repository import SQLPlayerStore, request_key

CONTRACT_VERSION = 1
RETENTION = timedelta(days=30)  # Provisional application ceiling, not Riot policy.
MANIFEST_TTL = timedelta(seconds=60)
LEASE_TTL = timedelta(seconds=60)
DETAIL_BACKOFF = timedelta(minutes=15)
DETAIL_ATTEMPTS = 3


class SyncBusy(PlayerServiceUnavailableError):
    pass


@dataclass(frozen=True)
class RiotGrant:
    account_id: str
    user_id: str
    puuid: str
    region: str
    consent_id: str


@dataclass(frozen=True)
class SnapshotBatch:
    matches: dict[str, PlayerMatch]
    expires_at: datetime | None
    synced_at: str | None = None
    failures: dict[str, int] = field(default_factory=dict)


class RiotSyncStore:
    def __init__(self, store: SQLPlayerStore, *, clock=None):
        self.store = store
        self.clock = clock or (lambda: datetime.now(UTC))

    @contextmanager
    def _transaction(self):
        with Session(self.store.engine) as session, session.begin():
            if self.store.engine.dialect.name == "postgresql":
                session.execute(text("SET LOCAL statement_timeout = '2s'"))
                session.execute(text("SET LOCAL lock_timeout = '500ms'"))
            yield session

    def _account(self, session, user_id, account_id):
        account = session.scalar(
            select(LinkedAccountRecord)
            .join(UserRecord)
            .where(
                LinkedAccountRecord.id == account_id,
                LinkedAccountRecord.user_id == user_id,
                UserRecord.is_active.is_(True),
            )
            .with_for_update(of=LinkedAccountRecord)
        )
        if account is None:
            raise PlayerNotFoundError("Linked account not found.")
        return account

    def _authorize(self, session, user_id, account_id):
        account = self._account(session, user_id, account_id)
        if (
            not account.riot_consent_id
            or not account.puuid
            or account.riot_consent_puuid != account.puuid
            or account.region not in {"eu", "na", "ap", "kr", "br", "latam"}
            or account.riot_consent_expires_at is None
            or account.riot_consent_expires_at <= self.clock()
        ):
            raise PlayerNotFoundError("Verified Riot consent is unavailable.")
        return account

    def grant(self, user_id, account_id):
        with self._transaction() as session:
            a = self._authorize(session, user_id, account_id)
            return RiotGrant(a.id, a.user_id, a.puuid, a.region, a.riot_consent_id)

    def _current(self, session, grant, token=None):
        a = self._authorize(session, grant.user_id, grant.account_id)
        if (a.puuid, a.region, a.riot_consent_id) != (
            grant.puuid,
            grant.region,
            grant.consent_id,
        ):
            raise PlayerNotFoundError("Riot consent changed during acquisition.")
        if token is not None and (
            a.riot_sync_token != token
            or a.riot_sync_until is None
            or a.riot_sync_until <= self.clock()
        ):
            raise SyncBusy("Riot acquisition lease expired.")
        return a

    @staticmethod
    def key(grant, item):
        return request_key(
            "riot_acquisition",
            {
                "account": grant.account_id,
                "puuid": grant.puuid,
                "region": grant.region,
                "consent": grant.consent_id,
                "version": CONTRACT_VERSION,
                "item": item,
            },
        )

    @staticmethod
    def identifiers(ids):
        if (
            not isinstance(ids, list)
            or len(ids) > 20
            or any(
                not isinstance(mid, str)
                or not mid
                or len(mid) > 128
                or mid == "manifest"
                for mid in ids
            )
        ):
            raise ValueError("Invalid Riot match identifiers")
        return list(dict.fromkeys(ids))

    def _active(self, grant):
        return select(PlayerSnapshot).where(
            PlayerSnapshot.linked_account_id == grant.account_id,
            PlayerSnapshot.operation == "riot_acquisition",
            PlayerSnapshot.expires_at > self.clock(),
        )

    def _validated_match(self, grant, row):
        if row.providers != ["riot"] or not isinstance(row.payload, dict):
            return None
        try:
            match = PlayerMatch.model_validate(row.payload.get("match"), strict=True)
        except ValidationError:
            return None
        if (
            match.provider != "riot"
            or not match.match_id
            or len(match.match_id) > 128
            or match.match_id == "manifest"
            or row.key != self.key(grant, match.match_id)
            or not isinstance(match.timestamp, int)
            or not 0 <= match.timestamp <= 253402300799999
            or (match.score is not None and match.score < 0)
            or min(match.kills, match.deaths, match.assists) < 0
        ):
            return None
        return match

    def _batch(self, session, grant, ids):
        if not ids:
            return SnapshotBatch({}, None)
        keys = {self.key(grant, mid): mid for mid in ids}
        rows = session.scalars(
            self._active(grant).where(PlayerSnapshot.key.in_(list(keys)))
        )
        found = {}
        failures = {}
        expires = None
        for row in rows:
            match = self._validated_match(grant, row)
            if match is not None:
                found[match.match_id] = match
            elif (
                row.providers == ["riot"]
                and row.match_timestamp is None
                and isinstance(row.payload, dict)
                and set(row.payload) == {"unavailable"}
                and type(row.payload["unavailable"]) is int
                and 1 <= row.payload["unavailable"] <= DETAIL_ATTEMPTS
            ):
                failures[keys[row.key]] = row.payload["unavailable"]
            else:
                continue
            expires = min(expires, row.expires_at) if expires else row.expires_at
        return SnapshotBatch(
            {mid: found[mid] for mid in ids if mid in found}, expires, failures=failures
        )

    def read_many(self, grant, ids, token=None):
        """One fenced read. Missing or invalid details remain cache misses."""
        ids = self.identifiers(ids)
        with self._transaction() as session:
            self._current(session, grant, token)
            return self._batch(session, grant, ids)

    def read_cached(self, grant, limit):
        """Resolve the manifest and its ordered prefix under one account lock."""
        with self._transaction() as session:
            self._current(session, grant)
            row = session.scalar(
                self._active(grant).where(
                    PlayerSnapshot.key == self.key(grant, "manifest")
                )
            )
            if (
                row is None
                or row.providers != ["riot"]
                or not isinstance(row.payload, dict)
            ):
                return None
            data = row.payload
            size = data.get("limit")
            at = data.get("at")
            if (
                type(size) is not int
                or not limit <= size <= 20
                or not isinstance(at, str)
            ):
                return None
            try:
                ids = self.identifiers(data.get("ids"))
                if datetime.fromisoformat(at).tzinfo is None:
                    return None
            except ValueError:
                return None
            if len(ids) != len(data["ids"]) or len(ids) > size:
                return None
            requested = ids[:limit]
            batch = self._batch(session, grant, requested)
            if len(batch.matches) + len(batch.failures) != len(requested) or any(
                n != DETAIL_ATTEMPTS for n in batch.failures.values()
            ):
                return None
            expires = min(row.expires_at, batch.expires_at or row.expires_at)
            return SnapshotBatch(
                batch.matches,
                expires,
                None if data.get("partial") else at,
                batch.failures,
            )

    def claim(self, grant, token=None):
        token = token or str(uuid.uuid4())
        with self._transaction() as session:
            self._current(session, grant)
            now = self.clock()
            result = session.execute(
                update(LinkedAccountRecord)
                .where(
                    LinkedAccountRecord.id == grant.account_id,
                    or_(
                        LinkedAccountRecord.riot_sync_until.is_(None),
                        LinkedAccountRecord.riot_sync_until <= now,
                    ),
                )
                .values(riot_sync_token=token, riot_sync_until=now + LEASE_TTL)
            )
            if result.rowcount != 1:
                raise SyncBusy("Riot synchronization is already running.")
        return token

    def check(self, grant, token=None, *, valid_until=None):
        with self._transaction() as session:
            self._current(session, grant, token)
            if valid_until is not None and valid_until <= self.clock():
                raise PlayerServiceUnavailableError(
                    "Riot snapshots expired during retrieval."
                )

    def prune_expired(self):
        """Physical deletion, also callable by a periodic maintenance worker."""
        with self._transaction() as session:
            result = session.execute(
                delete(PlayerSnapshot).where(
                    PlayerSnapshot.key.in_(
                        select(PlayerSnapshot.key)
                        .where(
                            PlayerSnapshot.operation == "riot_acquisition",
                            PlayerSnapshot.expires_at <= self.clock(),
                        )
                        .limit(500)
                        .with_for_update(skip_locked=True)
                    ),
                    PlayerSnapshot.expires_at <= self.clock(),
                )
            )
            return result.rowcount

    def list_matches(self, grant, limit):
        with self._transaction() as session:
            self._current(session, grant)
            if not 1 <= limit <= 20:
                raise ValueError("Invalid page size")
            stamp = PlayerSnapshot.match_timestamp
            key = PlayerSnapshot.key
            query = (
                self._active(grant)
                .where(stamp.is_not(None))
                .order_by(stamp.desc(), key.desc())
            )
            matches = {}
            expires = None
            cursor = None
            for _ in range(20):
                page = query
                if cursor:
                    ts, last = cursor
                    page = page.where(or_(stamp < ts, (stamp == ts) & (key < last)))
                batch = session.scalars(page.limit(limit)).all()
                for row in batch:
                    match = self._validated_match(grant, row)
                    if match is not None and row.match_timestamp == match.timestamp:
                        matches[match.match_id] = match
                        expires = (
                            min(expires, row.expires_at) if expires else row.expires_at
                        )
                        if len(matches) == limit:
                            return SnapshotBatch(matches, expires)
                if len(batch) < limit:
                    return SnapshotBatch(matches, expires)
                cursor = batch[-1].match_timestamp, batch[-1].key
            raise PlayerServiceUnavailableError("Snapshot page requires repair.")

    def put(self, grant, token, item, payload, *, manifest=False):
        with self._transaction() as session:
            account = self._current(session, grant, token)
            now = self.clock()
            unavailable = "unavailable" in payload
            ttl = (
                MANIFEST_TTL
                if manifest
                else DETAIL_BACKOFF if unavailable else RETENTION
            )
            self.store._upsert(
                session,
                PlayerSnapshot,
                {
                    "key": self.key(grant, item),
                    "operation": "riot_acquisition",
                    "player_id": None,
                    "linked_account_id": grant.account_id,
                    "payload": payload,
                    "match_timestamp": (
                        None
                        if manifest or unavailable
                        else payload["match"]["timestamp"]
                    ),
                    "providers": ["riot"],
                    "observed_at": now,
                    "expires_at": min(
                        account.riot_consent_expires_at,
                        now + ttl,
                    ),
                },
            )
            if manifest and not payload.get("partial"):
                account.last_synced_at = now

    def release(self, grant, token):
        with self._transaction() as session:
            session.execute(
                update(LinkedAccountRecord)
                .where(
                    LinkedAccountRecord.id == grant.account_id,
                    LinkedAccountRecord.riot_sync_token == token,
                )
                .values(riot_sync_token=None, riot_sync_until=None)
            )

    def revoke(self, user_id, account_id):
        with self._transaction() as session:
            a = self._account(session, user_id, account_id)
            a.riot_consent_id = a.riot_consent_puuid = None
            a.riot_consent_expires_at = a.riot_sync_until = a.riot_sync_token = None
            session.execute(
                delete(PlayerSnapshot).where(
                    PlayerSnapshot.linked_account_id == account_id
                )
            )
