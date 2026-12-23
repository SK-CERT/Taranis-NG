"""Add number attribute.

Revision ID: aaf3d8b31972
Revises: 0889a25ac61b
Create Date: 2023-03-24 09:56:46.885407

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import orm
from sqlalchemy.orm import declarative_base
from sqlalchemy.sql import text

Base = declarative_base()

# revision identifiers, used by Alembic.
revision = "aaf3d8b31972"
down_revision = "0889a25ac61b"
branch_labels = None
depends_on = None


class Attributeaaf3d8b31972(Base):
    """The attribute table as this revision sees it."""

    __tablename__ = "attribute"
    id = sa.Column(sa.Integer, primary_key=True)
    name = sa.Column(sa.String())
    description = sa.Column(sa.String())
    type = sa.Column(sa.String())
    validator = sa.Column(sa.String())

    def __init__(self, name: str, description: str, attribute_type: str, validator: str) -> None:
        """Create an attribute row."""
        self.id = None
        self.name = name
        self.description = description
        self.type = attribute_type
        self.validator = validator


def upgrade() -> None:
    """Insert the Number attribute."""
    bind = op.get_bind()
    session = orm.Session(bind=bind)
    session.execute(
        text(
            "INSERT INTO attribute (name, description, type, validator) "
            "VALUES (:name, :description, CAST(:type AS attributetype), :validator)",
        ),
        {"name": "Number", "description": "Numeric value", "type": "NUMBER", "validator": "NONE"},
    )
    session.commit()


def downgrade() -> None:
    """Keep the Number attribute: removing it is complicated once data is joined with this record."""
