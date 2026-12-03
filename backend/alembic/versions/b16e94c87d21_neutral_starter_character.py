"""Use a neutral starter outfit without changing customized characters."""

import copy
import json
from alembic import op
import sqlalchemy as sa

revision = "b16e94c87d21"
down_revision = "82fcb486ad01"
branch_labels = None
depends_on = None

STARTER = {
    "version": 1, "body": "masculine", "hair": "hair-m-03",
    "eyes": "eyes-m-00", "brows": "brows-00", "mouth": "mouth-01",
    "top": "top-00", "bottom": "bottom-02", "shoes": "shoes-00",
    "glasses": None, "hat": None, "accessory": None,
    "colors": {"skin": "#EAC3A5", "hair": "#4B3732", "eyes": "#648F80",
               "top": "#AEBB9B", "bottom": "#53667B", "shoes": "#E4DFD4",
               "glasses": "#393B3B", "hat": "#8A7799", "accessory": "#C4A361",
               "accent": "#E4CB99"},
}


def upgrade():
    connection = op.get_bind()
    users = sa.table("users", sa.column("id", sa.String),
                     sa.column("character", sa.JSON),
                     sa.column("character_revision", sa.Integer))
    previous = []
    for hair, eyes in [("hair-m-00", "eyes-00"), ("hair-m-03", "eyes-m-00")]:
        config = copy.deepcopy(STARTER)
        config.update(hair=hair, eyes=eyes, top="top-04", bottom="bottom-00")
        previous.append(config)
    for user in connection.execute(sa.select(users)).mappings():
        if user["character_revision"] == 1 and user["character"] in previous:
            connection.execute(users.update().where(users.c.id == user["id"])
                               .values(character=STARTER, character_revision=2))
    op.alter_column("users", "character",
                    server_default=sa.text("'" + json.dumps(STARTER) + "'::json"))


def downgrade():
    # Saved appearances are user data and must survive schema downgrades.
    op.alter_column("users", "character", server_default=None)
