"""Persist document AI budgets, reservations and reusable question sets."""

import sqlalchemy as sa
from alembic import op

revision = "c809a15d2e34"
down_revision = "b16e94c87d21"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_document_budgets",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("document_hash", sa.String(64), nullable=False),
        sa.Column("spent_microusd", sa.Integer(), nullable=False),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column("pending_key", sa.String(32), nullable=True),
        sa.Column("pending_since", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_usage", sa.JSON(), nullable=False),
        sa.UniqueConstraint("user_id", "document_hash"),
    )
    op.create_index(
        "ix_ai_document_budgets_user_id", "ai_document_budgets", ["user_id"]
    )


def downgrade():
    op.drop_table("ai_document_budgets")
