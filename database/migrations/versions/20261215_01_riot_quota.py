"""Empty until separately provisioned. Never reset spend on downgrade."""

import sqlalchemy as sa
from alembic import op

revision = "20261215_01"
down_revision = "20261214_01"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "riot_quota",
        sa.Column("domain", sa.String(32), primary_key=True),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.CheckConstraint("length(domain) = 32", name="ck_riot_domain"),
    )


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("LOCK TABLE riot_quota IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM riot_quota")):
        raise RuntimeError("Cannot discard an existing Riot quota ledger")
    op.drop_table("riot_quota")
