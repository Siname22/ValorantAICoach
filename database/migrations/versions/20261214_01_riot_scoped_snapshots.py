"""Scope Riot acquisitions to an explicitly consented link; grant no consent."""

import sqlalchemy as sa
from alembic import op

revision = "20261214_01"
down_revision = "20261212_01"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("linked_player_accounts") as batch:
        batch.add_column(sa.Column("riot_consent_id", sa.String(36)))
        batch.add_column(sa.Column("riot_consent_puuid", sa.Text()))
        batch.add_column(
            sa.Column("riot_consent_expires_at", sa.DateTime(timezone=True))
        )
        batch.add_column(sa.Column("riot_sync_token", sa.String(36)))
        batch.add_column(sa.Column("riot_sync_until", sa.DateTime(timezone=True)))
    with op.batch_alter_table("player_snapshots") as batch:
        batch.add_column(sa.Column("linked_account_id", sa.String(36)))
        batch.create_foreign_key(
            "fk_snapshot_link",
            "linked_player_accounts",
            ["linked_account_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_index(
            "ix_player_snapshots_linked_account_id", ["linked_account_id"]
        )


def downgrade():
    # Removing a security scope must not leave its data accessible as legacy data.
    op.execute("DELETE FROM player_snapshots WHERE linked_account_id IS NOT NULL")
    with op.batch_alter_table("player_snapshots") as batch:
        batch.drop_index("ix_player_snapshots_linked_account_id")
        batch.drop_constraint("fk_snapshot_link", type_="foreignkey")
        batch.drop_column("linked_account_id")
    with op.batch_alter_table("linked_player_accounts") as batch:
        for name in (
            "riot_sync_until",
            "riot_sync_token",
            "riot_consent_expires_at",
            "riot_consent_puuid",
            "riot_consent_id",
        ):
            batch.drop_column(name)
