"""Give each delivery whether publishing a product ticks it to begin with.

``product_preset_delivery.default_checked`` says whether an analyst gets the box for this delivery
ticked when they publish a product. It is stored per delivery row, which is one channel, because
that is what Publish sends to separately.

The column is NOT NULL and new deliveries default to ticked, as that is what publishing has always
done. Deliveries made before it existed are backfilled to ticked - but only those that have a
channel: a delivery without one is a format that is only previewed, and the publish dialog never
offers it, so marking it ticked would be a fact about nothing.

Core creates the schema from its models itself (``db.create_all()``), so the step checks what is
already there.

Revision ID: c4d7e2a9b8f1
Revises: f6c2b9e41a70
Create Date: 2026-12-07 10:00:00.000000

"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "c4d7e2a9b8f1"
down_revision = "f6c2b9e41a70"
branch_labels = None
depends_on = None

TABLE = "product_preset_delivery"
COLUMN = "default_checked"


def _columns() -> set[str]:
    """The columns the table has."""
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(TABLE)}


def upgrade() -> None:
    """Add product_preset_delivery.default_value and tick the deliveries that send somewhere."""
    if COLUMN in _columns():
        return
    # server_default only covers rows written while the statement runs; existing rows get NULL,
    # so they are set explicitly - and a format without a channel is left at false, as it is never
    # offered for ticking.
    op.add_column(TABLE, sa.Column(COLUMN, sa.Boolean(), nullable=False, server_default=sa.false()))
    op.execute(sa.text(f"UPDATE {TABLE} SET {COLUMN} = true WHERE publishing_channel_id IS NOT NULL"))  # noqa: S608
    # From here on the model's default decides, so drop the constant the DDL would keep applying.
    op.alter_column(TABLE, COLUMN, server_default=None)


def downgrade() -> None:
    """Drop product_preset_delivery.default_value."""
    if COLUMN in _columns():
        op.drop_column(TABLE, COLUMN)
