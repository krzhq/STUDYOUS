"""Allow long-running study sessions without integer overflow."""

from alembic import op
import sqlalchemy as sa

revision = "2bd14e97d9a0"
down_revision = "1391a4c01dfe"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "study_sessions",
        "elapsed_ms",
        existing_type=sa.Integer(),
        type_=sa.BigInteger(),
        existing_nullable=False,
    )


def downgrade():
    op.alter_column(
        "study_sessions",
        "elapsed_ms",
        existing_type=sa.BigInteger(),
        type_=sa.Integer(),
        existing_nullable=False,
    )
