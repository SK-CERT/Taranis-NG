"""fix created field being null.

Revision ID: 7607d7d98f71
Revises: 74e214f93e88
Create Date: 2021-11-18 13:17:43.606541

"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy import orm
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class CollectorsNodeRev7607d7d98f71(Base):
    """The collectors_node table as this revision sees it."""

    __tablename__ = "collectors_node"
    id = sa.Column(sa.String(64), primary_key=True)
    created = sa.Column(sa.DateTime, default=datetime.now)
    last_seen = sa.Column(sa.DateTime, default=datetime.now)


class OSINTSourceRev7607d7d98f71(Base):
    """The osint_source table as this revision sees it."""

    __tablename__ = "osint_source"
    id = sa.Column(sa.String(64), primary_key=True)
    modified = sa.Column(sa.DateTime, default=datetime.now)


# revision identifiers, used by Alembic.
revision = "7607d7d98f71"
down_revision = "74e214f93e88"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Set a missing collectors_node.created/last_seen and osint_source.modified to the current time."""
    bind = op.get_bind()
    session = orm.Session(bind=bind)

    to_update = session.query(CollectorsNodeRev7607d7d98f71).filter_by(created=None).all()
    for node in to_update:
        node.created = datetime.now()  # noqa: DTZ005  - the columns are naive local time; tz-aware would change the stored values
        node.last_seen = datetime.now()  # noqa: DTZ005  - the columns are naive local time; tz-aware would change the stored values
        session.add(node)
    session.commit()

    to_update = session.query(OSINTSourceRev7607d7d98f71).filter_by(modified=None).all()
    for source in to_update:
        source.modified = datetime.now()  # noqa: DTZ005  - the column is naive local time; tz-aware would change the stored values
        session.add(source)
    session.commit()


def downgrade() -> None:
    """Nothing to undo."""
