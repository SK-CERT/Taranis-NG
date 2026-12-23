"""add language setting to user profile.

Revision ID: e87b34c74db0
Revises: d776f47ce040
Create Date: 2024-01-10 12:58:52.257692

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "e87b34c74db0"
down_revision = "d776f47ce040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add the user_profile.language column."""
    op.add_column("user_profile", sa.Column("language", sa.VARCHAR(length=2)))


def downgrade() -> None:
    """Drop the user_profile.language column."""
    op.drop_column("user_profile", "language")
