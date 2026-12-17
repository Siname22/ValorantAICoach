from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    false,
    true,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator):
    """Preserve UTC semantics when SQLite returns naive stored timestamps."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("An observation timestamp must include a timezone")
        return value.astimezone(UTC)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return (
            value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
        )


class Base(DeclarativeBase):
    pass


class PlayerRecord(Base):
    __tablename__ = "players"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    game_name: Mapped[str] = mapped_column(Text)
    tag_line: Mapped[str] = mapped_column(Text)
    puuid: Mapped[str | None] = mapped_column(Text)
    region: Mapped[str | None] = mapped_column(String(16))
    source: Mapped[str | None] = mapped_column(String(16))
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime())


class PlayerSnapshot(Base):
    __tablename__ = "player_snapshots"
    __table_args__ = (
        Index(
            "ix_snapshot_page",
            "linked_account_id",
            "operation",
            "match_timestamp",
            "key",
        ),
    )
    match_timestamp: Mapped[int | None] = mapped_column(BigInteger)

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    operation: Mapped[str] = mapped_column(String(32))
    player_id: Mapped[str | None] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE")
    )
    linked_account_id: Mapped[str | None] = mapped_column(
        ForeignKey("linked_player_accounts.id", ondelete="CASCADE"), index=True
    )
    payload: Mapped[Any] = mapped_column(JSON, nullable=False)
    providers: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime())
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)


class MatchRecord(Base):
    __tablename__ = "matches"

    provider: Mapped[str] = mapped_column(String(16), primary_key=True)
    match_id: Mapped[str] = mapped_column(Text, primary_key=True)
    map_name: Mapped[str | None] = mapped_column(Text)
    mode: Mapped[str | None] = mapped_column(Text)
    provider_timestamp: Mapped[Any | None] = mapped_column(JSON)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime())


class PlayerMatchHistory(Base):
    __tablename__ = "player_match_history"
    __table_args__ = (
        ForeignKeyConstraint(
            ["provider", "match_id"],
            ["matches.provider", "matches.match_id"],
            ondelete="CASCADE",
        ),
    )

    player_id: Mapped[str] = mapped_column(
        ForeignKey("players.id", ondelete="CASCADE"), primary_key=True
    )
    provider: Mapped[str] = mapped_column(String(16), primary_key=True)
    match_id: Mapped[str] = mapped_column(Text, primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime())


class CoachingReportRecord(Base):
    """Persisted report, optionally bound to the user who generated it."""

    __tablename__ = "coaching_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    player_id: Mapped[str] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"))
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, index=True
    )
    schema_version: Mapped[int] = mapped_column(Integer)
    provider: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class UserRecord(Base):
    """Registered application user."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), nullable=False
    )
    is_admin: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())


class LinkedAccountRecord(Base):
    """Player Riot account linked to a registered user."""

    __tablename__ = "linked_player_accounts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    game_name: Mapped[str] = mapped_column(String(64), nullable=False)
    tag_line: Mapped[str] = mapped_column(String(16), nullable=False)
    puuid: Mapped[str | None] = mapped_column(Text, nullable=True)
    region: Mapped[str | None] = mapped_column(String(16), nullable=True)
    is_primary: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False,
    )
    linked_at: Mapped[datetime] = mapped_column(UTCDateTime())
    last_synced_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), nullable=True, default=None
    )
    # Only a future verified RSO callback may issue these; never inferred from links.
    riot_consent_id: Mapped[str | None] = mapped_column(String(36))
    riot_consent_puuid: Mapped[str | None] = mapped_column(Text)
    riot_consent_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    riot_sync_token: Mapped[str | None] = mapped_column(String(36))
    riot_sync_until: Mapped[datetime | None] = mapped_column(UTCDateTime())


class HenrikQuotaRecord(Base):
    """Single exclusive quota domain, never tied to a player or API key."""

    __tablename__ = "henrik_quota"
    __table_args__ = (CheckConstraint("id = 1", name="ck_henrik_singleton"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    state: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class RiotQuotaRecord(Base):
    """One indexed serialization point per opaque application domain."""

    __tablename__ = "riot_quota"
    __table_args__ = (CheckConstraint("length(domain) = 32", name="ck_riot_domain"),)

    domain: Mapped[str] = mapped_column(String(32), primary_key=True)
    state: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
