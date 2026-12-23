"""AI permission.

Revision ID: 146979f5f4c2
Revises: ba4956806c68
Create Date: 2025-07-22 17:04:29.412888

"""

import logging

import sqlalchemy as sa
from alembic import op
from sqlalchemy import orm
from sqlalchemy.orm import declarative_base

Base = declarative_base()

# revision identifiers, used by Alembic.
revision = "146979f5f4c2"
down_revision = "ba4956806c68"
branch_labels = None
depends_on = None

logger = logging.getLogger(f"alembic.{revision}")


class PermissionAI(Base):
    """The permission table as this revision sees it."""

    __tablename__ = "permission"
    id = sa.Column(sa.String, primary_key=True)
    name = sa.Column(sa.String(), unique=True, nullable=False)
    description = sa.Column(sa.String())

    def __init__(self, permission_id: str, name: str, description: str) -> None:
        """Create a permission row."""
        self.id = permission_id
        self.name = name
        self.description = description

    @staticmethod
    def add(session: orm.Session, permission_id: str, name: str, description: str) -> None:
        """Add the permission unless it exists."""
        perm = session.query(PermissionAI).filter_by(id=permission_id).first()
        if not perm:
            session.add(PermissionAI(permission_id, name, description))

    @staticmethod
    def delete(session: orm.Session, permission_id: str) -> None:
        """Delete the permission if it exists."""
        perm = session.query(PermissionAI).filter_by(id=permission_id).first()
        if perm:
            session.delete(perm)
            logger.info(f"Permission {perm.id} deleted...")


class RoleAI(Base):
    """The role table as this revision sees it."""

    __tablename__ = "role"
    id = sa.Column(sa.Integer, primary_key=True)
    name = sa.Column(sa.String(64), unique=True, nullable=False)
    permissions = orm.relationship(PermissionAI, secondary="role_permission")


class RolePermissionAI(Base):
    """The role_permission table as this revision sees it."""

    __tablename__ = "role_permission"
    role_id = sa.Column(sa.Integer, sa.ForeignKey("role.id"), primary_key=True)
    permission_id = sa.Column(sa.String, sa.ForeignKey("permission.id"), primary_key=True)


def upgrade() -> None:
    """Add the CONFIG_AI_* permissions and give every permission to the Admin role."""
    conn = op.get_bind()
    session = orm.Session(bind=conn)

    PermissionAI.add(session, "CONFIG_AI_ACCESS", "Config AI access", "Access to AI configuration")
    PermissionAI.add(session, "CONFIG_AI_CREATE", "Config AI create", "Create AI configuration")
    PermissionAI.add(session, "CONFIG_AI_UPDATE", "Config AI update", "Update AI configuration")
    PermissionAI.add(session, "CONFIG_AI_DELETE", "Config AI delete", "Delete AI configuration")
    session.commit()

    role = session.query(RoleAI).filter_by(name="Admin").first()
    if role:
        role.permissions = session.query(PermissionAI).all()
        session.add(role)
        session.commit()


def downgrade() -> None:
    """Delete the CONFIG_AI_* permissions (and with them their role and user links)."""
    bind = op.get_bind()
    session = orm.Session(bind=bind)

    logger.info("deleting 'AI' permissions...")
    # this delete also role_permission, user_permission records
    PermissionAI.delete(session, "CONFIG_AI_ACCESS")
    PermissionAI.delete(session, "CONFIG_AI_CREATE")
    PermissionAI.delete(session, "CONFIG_AI_UPDATE")
    PermissionAI.delete(session, "CONFIG_AI_DELETE")
    session.commit()
