"""Create a closed quota ledger. Migration never grants quota."""

import sqlalchemy as sa
from alembic import op

revision = "20261212_01"
down_revision = "20261126_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "henrik_quota",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_henrik_singleton"),
    )


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM henrik_quota")):
        raise RuntimeError("Cannot discard an existing Henrik quota ledger")
    op.drop_table("henrik_quota")
