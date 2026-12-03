"""Save feedback with the authenticated author's identity and timestamp."""

import sqlalchemy as sa
from alembic import op

revision = "e013b5c62af4"
down_revision = "d902b71a8ef0"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "feedback",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("user_public_id", sa.String(12), nullable=False),
        sa.Column("user_name", sa.String(60), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_feedback_user_id", "feedback", ["user_id"])


def downgrade():
    op.drop_table("feedback")
