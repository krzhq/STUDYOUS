"""Persist authoritative island positions and movement for reconnects."""

import sqlalchemy as sa
from alembic import op

revision = "d902b71a8ef0"
down_revision = "c809a15d2e34"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "players",
        sa.Column(
            "motion", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")
        ),
    )


def downgrade():
    op.drop_column("players", "motion")
