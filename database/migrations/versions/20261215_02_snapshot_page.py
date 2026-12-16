"""Index owner-scoped acquisition summaries, preserving the ledger."""

import sqlalchemy as sa
from alembic import op

revision = "20261215_02"
down_revision = "20261215_01"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "player_snapshots", sa.Column("match_timestamp", sa.BigInteger(), nullable=True)
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""
            UPDATE player_snapshots SET match_timestamp = CASE
              WHEN json_typeof(payload->'match'->'timestamp') = 'number'
              AND payload->'match'->>'timestamp' ~ '^[0-9]{1,15}$'
              THEN CAST(payload->'match'->>'timestamp' AS bigint) END
            WHERE operation='riot_acquisition'
        """)
    else:
        op.execute("""
            UPDATE player_snapshots
            SET match_timestamp=json_extract(payload,'$.match.timestamp')
            WHERE operation='riot_acquisition'
            AND json_type(payload,'$.match.timestamp')='integer'
            AND json_extract(payload,'$.match.timestamp') BETWEEN 0 AND 999999999999999
        """)
    op.create_index(
        "ix_snapshot_page",
        "player_snapshots",
        ["linked_account_id", "operation", "match_timestamp", "key"],
    )


def downgrade():
    op.drop_index("ix_snapshot_page", table_name="player_snapshots")
    op.drop_column("player_snapshots", "match_timestamp")
