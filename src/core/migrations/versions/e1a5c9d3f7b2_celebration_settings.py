"""Add the settings that switch the celebration animations on.

When a product is published, the GUI can let a creature cross the screen. It is decoration, so it
is opt-in twice over:

- ``CELEBRATIONS_ENABLED`` is the application's switch, and starts off: nobody sees a creature until
  an administrator turns it on.
- ``CELEBRATIONS`` is each user's own switch, and starts on: once the application allows them, a
  user sees them until they turn theirs off.

Both rows are added only when missing, so the upgrade can run again on a database that has them.

Revision ID: e1a5c9d3f7b2
Revises: c4d7e2a9b8f1
Create Date: 2026-12-11 10:00:00.000000

"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "e1a5c9d3f7b2"
down_revision = "c4d7e2a9b8f1"
branch_labels = None
depends_on = None

APPLICATION_SETTING = "CELEBRATIONS_ENABLED"
USER_SETTING = "CELEBRATIONS"
SETTINGS = (
    {
        "key": APPLICATION_SETTING,
        "type": "B",
        "value": "false",
        "default_val": "false",
        "description": "Celebration animations when a product is published",
        "is_global": True,
    },
    {
        "key": USER_SETTING,
        "type": "B",
        "value": "true",
        "default_val": "true",
        "description": "Celebration animations",
        "is_global": False,
    },
)

settings_table = sa.table(
    "settings",
    sa.column("key", sa.String),
    sa.column("type", sa.String),
    sa.column("value", sa.String),
    sa.column("default_val", sa.String),
    sa.column("description", sa.String),
    sa.column("is_global", sa.Boolean),
    sa.column("options", sa.String),
    sa.column("updated_by", sa.String),
)


def _existing_keys() -> set[str]:
    """The keys of the settings the database has."""
    return set(op.get_bind().execute(sa.select(settings_table.c.key)).scalars())


def upgrade() -> None:
    """Add the application's and the user's celebration switch."""
    existing = _existing_keys()
    rows = [{**setting, "options": "", "updated_by": "system-migration"} for setting in SETTINGS if setting["key"] not in existing]
    if rows:
        op.bulk_insert(settings_table, rows)


def downgrade() -> None:
    """Remove both switches, and first what users chose for theirs."""
    # The users' choices go first. A settings_user table made by its migration deletes them with the
    # setting, but one made from the model (db.create_all) has no such cascade and would refuse.
    op.execute(
        sa.text("DELETE FROM settings_user WHERE settings_id IN (SELECT id FROM settings WHERE key = :key)").bindparams(key=USER_SETTING),
    )
    for key in (APPLICATION_SETTING, USER_SETTING):
        op.execute(sa.text("DELETE FROM settings WHERE key = :key").bindparams(key=key))
