"""Create a persistent modular character for every existing and new user."""

from alembic import op
import sqlalchemy as sa

revision = "82fcb486ad01"
down_revision = "4f5836ee51f7"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column(
            "character",
            sa.JSON(),
            server_default=sa.text(
                '\'{"version": 1,"body":"masculine","hair":"hair-m-00","eyes":"eyes-00","brows":"brows-00","mouth":"mouth-01","top":"top-04","bottom":"bottom-00","shoes":"shoes-00","glasses": null,"hat": null,"accessory": null,"colors":{"skin":"#EAC3A5","hair":"#4B3732","eyes":"#648F80","top":"#AEBB9B","bottom":"#53667B","shoes":"#E4DFD4","glasses":"#393B3B","hat":"#8A7799","accessory":"#C4A361","accent":"#E4CB99"}}\'::json'
            ),
            nullable=False,
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "character_revision", sa.Integer(), server_default="1", nullable=False
        ),
    )


def downgrade():
    op.drop_column("users", "character_revision")
    op.drop_column("users", "character")
