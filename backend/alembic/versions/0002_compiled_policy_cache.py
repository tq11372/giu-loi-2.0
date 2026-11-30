"""Persist validated AI translations for repeat reviews."""

import sqlalchemy as sa

from alembic import op

revision = "0002_compiled_policy_cache"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "compiled_policy_cache",
        sa.Column("cache_key", sa.String(64), primary_key=True),
        sa.Column("provider", sa.String(200), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_table("compiled_policy_cache")
