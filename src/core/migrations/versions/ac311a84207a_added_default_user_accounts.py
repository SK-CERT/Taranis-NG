"""added default user accounts and permissions.

Revision ID: ac311a84207a
Revises: dc12ca6eddba
Create Date: 2022-07-01 20:12:38.716047

"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import orm
from sqlalchemy.orm import declarative_base

Base = declarative_base()


# revision identifiers, used by Alembic.
revision = "ac311a84207a"
down_revision = "dc12ca6eddba"
branch_labels = None
depends_on = None


class UserREVac311a84207a(Base):
    """The user table as this revision sees it."""

    __tablename__ = "user"
    id = sa.Column(sa.Integer, primary_key=True)
    username = sa.Column(sa.String(64), unique=True, nullable=False)
    name = sa.Column(sa.String(), nullable=False)
    profile_id = sa.Column(sa.Integer, sa.ForeignKey("user_profile.id"))

    def __init__(self, username: str, name: str, profile_id: int) -> None:
        """Create a user row."""
        self.id = None
        self.username = username
        self.name = name
        self.profile_id = profile_id


class UserOrganizationREVac311a84207a(Base):
    """The user_organization table as this revision sees it."""

    __tablename__ = "user_organization"
    user_id = sa.Column(sa.Integer, sa.ForeignKey("user.id"), primary_key=True)
    organization_id = sa.Column(sa.Integer, sa.ForeignKey("organization.id"), primary_key=True)

    def __init__(self, user_id: int, organization_id: int) -> None:
        """Link a user to an organization."""
        self.user_id = user_id
        self.organization_id = organization_id


class UserRoleREVac311a84207a(Base):
    """The user_role table as this revision sees it."""

    __tablename__ = "user_role"
    user_id = sa.Column(sa.Integer, sa.ForeignKey("user.id"), primary_key=True)
    role_id = sa.Column(sa.Integer, sa.ForeignKey("role.id"), primary_key=True)

    def __init__(self, user_id: int, role_id: int) -> None:
        """Give a user a role."""
        self.user_id = user_id
        self.role_id = role_id


class UserProfileREVac311a84207a(Base):
    """The user_profile table as this revision sees it."""

    __tablename__ = "user_profile"
    id = sa.Column(sa.Integer, primary_key=True)
    spellcheck = sa.Column(sa.Boolean, default=True)
    dark_theme = sa.Column(sa.Boolean, default=False)

    def __init__(self, spellcheck: bool, dark_theme: bool) -> None:
        """Create a user profile row."""
        self.id = None
        self.spellcheck = spellcheck
        self.dark_theme = dark_theme
        self.hotkeys = []
        self.word_lists = []


class PermissionREVac311a84207a(Base):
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
        result = session.query(PermissionREVac311a84207a).filter_by(id=permission_id).first()
        if not result:
            session.add(PermissionREVac311a84207a(permission_id, name, description))


class RoleREVac311a84207a(Base):
    """The role table as this revision sees it."""

    __tablename__ = "role"
    id = sa.Column(sa.Integer, primary_key=True)
    name = sa.Column(sa.String(64), unique=True, nullable=False)
    description = sa.Column(sa.String())
    permissions = orm.relationship(PermissionREVac311a84207a, secondary="role_permission")

    def __init__(self, name: str, description: str, permissions: list[PermissionREVac311a84207a] | None = None) -> None:
        """Create a role row."""
        if not permissions:
            permissions = []
        self.id = None
        self.name = name
        self.description = description
        self.permissions = permissions


class RolePermissionREVac311a84207a(Base):
    """The role_permission table as this revision sees it."""

    __tablename__ = "role_permission"
    role_id = sa.Column(sa.Integer, sa.ForeignKey("role.id"), primary_key=True)
    permission_id = sa.Column(sa.String, sa.ForeignKey("permission.id"), primary_key=True)

    def __init__(self, role_id: int, permission_id: str) -> None:
        """Give a role a permission."""
        self.role_id = role_id
        self.permission_id = permission_id


class AddressREVac311a84207a(Base):
    """The address table as this revision sees it."""

    __tablename__ = "address"
    id = sa.Column(sa.Integer, primary_key=True)
    street = sa.Column(sa.String())
    city = sa.Column(sa.String())
    zip = sa.Column(sa.String())
    country = sa.Column(sa.String())

    def __init__(self, street: str, city: str, zip_code: str, country: str) -> None:
        """Create an address row."""
        self.id = None
        self.street = street
        self.city = city
        self.zip = zip_code
        self.country = country


class OrganizationREVac311a84207a(Base):
    """The organization table as this revision sees it."""

    __tablename__ = "organization"
    id = sa.Column(sa.Integer, primary_key=True)
    name = sa.Column(sa.String(), nullable=False)
    description = sa.Column(sa.String())
    address_id = sa.Column(sa.Integer, sa.ForeignKey("address.id"))

    def __init__(self, name: str, description: str, address_id: int) -> None:
        """Create an organization row."""
        self.id = None
        self.name = name
        self.description = description
        self.address_id = address_id


# (id, name, description) of every permission this revision adds.
DEFAULT_PERMISSIONS = (
    ("ANALYZE_ACCESS", "Analyze access", "Access to Analyze module"),
    ("ANALYZE_CREATE", "Analyze create", "Create report item"),
    ("ANALYZE_UPDATE", "Analyze update", "Update report item"),
    ("ANALYZE_DELETE", "Analyze delete", "Delete report item"),
    ("ASSESS_ACCESS", "Assess access", "Access to Assess module"),
    ("ASSESS_CREATE", "Assess create", "Create news item"),
    ("ASSESS_UPDATE", "Assess update", "Update news item"),
    ("ASSESS_DELETE", "Assess delete", "Delete news item"),
    ("MY_ASSETS_ACCESS", "My Assets access", "Access to My Assets module"),
    ("MY_ASSETS_CREATE", "My Assets create", "Creation of products in My Assets module"),
    ("MY_ASSETS_CONFIG", "My Assets config", "Configuration of access and groups in My Assets module"),
    ("CONFIG_ACCESS", "Configuration access", "Access to Configuration module"),
    ("CONFIG_ORGANIZATION_ACCESS", "Config organizations access", "Access to attributes configuration"),
    ("CONFIG_ORGANIZATION_CREATE", "Config organization create", "Create organization configuration"),
    ("CONFIG_ORGANIZATION_UPDATE", "Config organization update", "Update organization configuration"),
    ("CONFIG_ORGANIZATION_DELETE", "Config organization delete", "Delete organization configuration"),
    ("CONFIG_USER_ACCESS", "Config users access", "Access to users configuration"),
    ("CONFIG_USER_CREATE", "Config user create", "Create user configuration"),
    ("CONFIG_USER_UPDATE", "Config user update", "Update user configuration"),
    ("CONFIG_USER_DELETE", "Config user delete", "Delete user configuration"),
    ("CONFIG_ROLE_ACCESS", "Config roles access", "Access to roles configuration"),
    ("CONFIG_ROLE_CREATE", "Config role create", "Create role configuration"),
    ("CONFIG_ROLE_UPDATE", "Config role update", "Update role configuration"),
    ("CONFIG_ROLE_DELETE", "Config role delete", "Delete role configuration"),
    ("CONFIG_ACL_ACCESS", "Config acls access", "Access to acls configuration"),
    ("CONFIG_ACL_CREATE", "Config acl create", "Create acl configuration"),
    ("CONFIG_ACL_UPDATE", "Config acl update", "Update acl configuration"),
    ("CONFIG_ACL_DELETE", "Config acl delete", "Delete acl configuration"),
    ("CONFIG_PRODUCT_TYPE_ACCESS", "Config product types access", "Access to product types configuration"),
    ("CONFIG_PRODUCT_TYPE_CREATE", "Config product type create", "Create product type configuration"),
    ("CONFIG_PRODUCT_TYPE_UPDATE", "Config product type update", "Update product type configuration"),
    ("CONFIG_PRODUCT_TYPE_DELETE", "Config product type delete", "Delete product type configuration"),
    ("CONFIG_ATTRIBUTE_ACCESS", "Config attributes access", "Access to attributes configuration"),
    ("CONFIG_ATTRIBUTE_CREATE", "Config attribute create", "Create attribute configuration"),
    ("CONFIG_ATTRIBUTE_UPDATE", "Config attribute update", "Update attribute configuration"),
    ("CONFIG_ATTRIBUTE_DELETE", "Config attribute delete", "Delete attribute configuration"),
    ("CONFIG_REPORT_TYPE_ACCESS", "Config report item types access", "Access to report item types configuration"),
    ("CONFIG_REPORT_TYPE_CREATE", "Config report item type create", "Create report item type configuration"),
    ("CONFIG_REPORT_TYPE_UPDATE", "Config report item type update", "Update report item type configuration"),
    ("CONFIG_REPORT_TYPE_DELETE", "Config report item type delete", "Delete report item type configuration"),
    ("CONFIG_WORD_LIST_ACCESS", "Config word lists access", "Access to word lists configuration"),
    ("CONFIG_WORD_LIST_CREATE", "Config word list create", "Create word list configuration"),
    ("CONFIG_WORD_LIST_UPDATE", "Config word list update", "Update word list configuration"),
    ("CONFIG_WORD_LIST_DELETE", "Config word list delete", "Delete word list configuration"),
    ("CONFIG_COLLECTORS_NODE_ACCESS", "Config collectors nodes access", "Access to collectors nodes configuration"),
    ("CONFIG_COLLECTORS_NODE_CREATE", "Config collectors node create", "Create collectors node configuration"),
    ("CONFIG_COLLECTORS_NODE_UPDATE", "Config collectors node update", "Update collectors node configuration"),
    ("CONFIG_COLLECTORS_NODE_DELETE", "Config collectors node delete", "Delete collectors node configuration"),
    ("CONFIG_OSINT_SOURCE_ACCESS", "Config OSINT source access", "Access to OSINT sources configuration"),
    ("CONFIG_OSINT_SOURCE_CREATE", "Config OSINT source create", "Create OSINT source configuration"),
    ("CONFIG_OSINT_SOURCE_UPDATE", "Config OSINT source update", "Update OSINT source configuration"),
    ("CONFIG_OSINT_SOURCE_DELETE", "Config OSINT source delete", "Delete OSINT source configuration"),
    ("CONFIG_OSINT_SOURCE_GROUP_ACCESS", "Config OSINT source group access", "Access to OSINT sources groups configuration"),
    ("CONFIG_OSINT_SOURCE_GROUP_CREATE", "Config OSINT source group create", "Create OSINT source group configuration"),
    ("CONFIG_OSINT_SOURCE_GROUP_UPDATE", "Config OSINT source group update", "Update OSINT source group configuration"),
    ("CONFIG_OSINT_SOURCE_GROUP_DELETE", "Config OSINT source group delete", "Delete OSINT source group configuration"),
    ("CONFIG_REMOTE_ACCESS_ACCESS", "Config remote access access", "Access to remote access configuration"),
    ("CONFIG_REMOTE_ACCESS_CREATE", "Config remote access create", "Create remote access configuration"),
    ("CONFIG_REMOTE_ACCESS_UPDATE", "Config remote access update", "Update remote access configuration"),
    ("CONFIG_REMOTE_ACCESS_DELETE", "Config remote access delete", "Delete remote access configuration"),
    ("CONFIG_REMOTE_NODE_ACCESS", "Config remote nodes access", "Access to remote nodes configuration"),
    ("CONFIG_REMOTE_NODE_CREATE", "Config remote node create", "Create remote node configuration"),
    ("CONFIG_REMOTE_NODE_UPDATE", "Config remote node update", "Update remote node configuration"),
    ("CONFIG_REMOTE_NODE_DELETE", "Config remote node delete", "Delete remote node configuration"),
    ("CONFIG_PRESENTERS_NODE_ACCESS", "Config presenters nodes access", "Access to presenters nodes configuration"),
    ("CONFIG_PRESENTERS_NODE_CREATE", "Config presenters node create", "Create presenters node configuration"),
    ("CONFIG_PRESENTERS_NODE_UPDATE", "Config presenters node update", "Update presenters node configuration"),
    ("CONFIG_PRESENTERS_NODE_DELETE", "Config presenters node delete", "Delete presenters node configuration"),
    ("CONFIG_PUBLISHERS_NODE_ACCESS", "Config publishers nodes access", "Access to publishers nodes configuration"),
    ("CONFIG_PUBLISHERS_NODE_CREATE", "Config publishers node create", "Create publishers node configuration"),
    ("CONFIG_PUBLISHERS_NODE_UPDATE", "Config publishers node update", "Update publishers node configuration"),
    ("CONFIG_PUBLISHERS_NODE_DELETE", "Config publishers node delete", "Delete publishers node configuration"),
    ("CONFIG_PUBLISHER_PRESET_ACCESS", "Config publisher presets access", "Access to publisher presets configuration"),
    ("CONFIG_PUBLISHER_PRESET_CREATE", "Config publisher preset create", "Create publisher preset configuration"),
    ("CONFIG_PUBLISHER_PRESET_UPDATE", "Config publisher preset update", "Update publisher preset configuration"),
    ("CONFIG_PUBLISHER_PRESET_DELETE", "Config publisher preset delete", "Delete publisher preset configuration"),
    ("CONFIG_BOTS_NODE_ACCESS", "Config bots nodes access", "Access to bots nodes configuration"),
    ("CONFIG_BOTS_NODE_CREATE", "Config bots node create", "Create bots node configuration"),
    ("CONFIG_BOTS_NODE_UPDATE", "Config bots node update", "Update bots node configuration"),
    ("CONFIG_BOTS_NODE_DELETE", "Config bots node delete", "Delete bots node configuration"),
    ("CONFIG_BOT_PRESET_ACCESS", "Config bot presets access", "Access to bot presets configuration"),
    ("CONFIG_BOT_PRESET_CREATE", "Config bot preset create", "Create bot preset configuration"),
    ("CONFIG_BOT_PRESET_UPDATE", "Config bot preset update", "Update bot preset configuration"),
    ("CONFIG_BOT_PRESET_DELETE", "Config bot preset delete", "Delete bot preset configuration"),
    ("CONFIG_PRESENTERS_NODE_ACCESS", "Config presenters nodes access", "Access to presenters nodes configuration"),
    ("CONFIG_PRESENTERS_NODE_CREATE", "Config presenters node create", "Create presenters node configuration"),
    ("CONFIG_PRESENTERS_NODE_UPDATE", "Config presenters node update", "Update presenters node configuration"),
    ("CONFIG_PRESENTERS_NODE_DELETE", "Config presenters node delete", "Delete presenters node configuration"),
    ("PUBLISH_ACCESS", "Publish access", "Access to publish module"),
    ("PUBLISH_CREATE", "Publish create", "Create product"),
    ("PUBLISH_UPDATE", "Publish update", "Update product"),
    ("PUBLISH_DELETE", "Publish delete", "Delete product"),
    ("PUBLISH_PRODUCT", "Publish product", "Publish product"),
    ("CONFIG_PUBLISHERS_NODE_ACCESS", "Config publishers nodes access", "Access to publishers nodes configuration"),
    ("CONFIG_PUBLISHERS_NODE_CREATE", "Config publishers node create", "Create publishers node configuration"),
    ("CONFIG_PUBLISHERS_NODE_UPDATE", "Config publishers node update", "Update publishers node configuration"),
    ("CONFIG_PUBLISHERS_NODE_DELETE", "Config publishers node delete", "Delete publishers node configuration"),
    ("CONFIG_PUBLISHER_PRESET_ACCESS", "Config publisher presets access", "Access to publisher presets configuration"),
    ("CONFIG_PUBLISHER_PRESET_CREATE", "Config publisher preset create", "Create publisher preset configuration"),
    ("CONFIG_PUBLISHER_PRESET_UPDATE", "Config publisher preset update", "Update publisher preset configuration"),
    ("CONFIG_PUBLISHER_PRESET_DELETE", "Config publisher preset delete", "Delete publisher preset configuration"),
)


def upgrade() -> None:
    """Add the default permissions, give them all to the Admin role and create the default admin and user accounts."""
    bind = op.get_bind()
    session = orm.Session(bind=bind)

    # add all default permissions

    for permission in DEFAULT_PERMISSIONS:
        PermissionREVac311a84207a.add(session, *permission)
    session.commit()

    role = session.query(RoleREVac311a84207a).filter_by(name="Admin").first()

    if role:
        role.permissions = session.query(PermissionREVac311a84207a).all()
        session.add(role)
        session.commit()

    # Admin user account

    user = session.query(UserREVac311a84207a).filter_by(username="admin").first()

    if not user and role:
        address = AddressREVac311a84207a("29 Arlington Avenue", "Islington, London", "N1 7BE", "United Kingdom")
        session.add(address)
        session.commit()

        organization = OrganizationREVac311a84207a(
            "The Earth",
            "Earth is the third planet from the Sun and the only astronomical object known to harbor life.",
            address.id,
        )
        session.add(organization)
        session.commit()

        profile = UserProfileREVac311a84207a(spellcheck=True, dark_theme=False)
        session.add(profile)
        session.commit()

        user = UserREVac311a84207a("admin", "Arthur Dent", profile.id)
        session.add(user)
        session.commit()

        session.add(UserOrganizationREVac311a84207a(user.id, organization.id))
        session.add(UserRoleREVac311a84207a(user.id, role.id))
        session.commit()

    # Basic user account

    user = session.query(UserREVac311a84207a).filter_by(username="user").first()
    role = session.query(RoleREVac311a84207a).filter_by(name="User").first()

    if not user:
        if not role:
            role = RoleREVac311a84207a("User", "Basic user role")
            session.add(role)
            session.commit()

            session.add(RolePermissionREVac311a84207a(role.id, "ASSESS_ACCESS"))
            session.add(RolePermissionREVac311a84207a(role.id, "ASSESS_CREATE"))
            session.add(RolePermissionREVac311a84207a(role.id, "ASSESS_UPDATE"))
            session.add(RolePermissionREVac311a84207a(role.id, "ASSESS_DELETE"))
            session.add(RolePermissionREVac311a84207a(role.id, "ANALYZE_ACCESS"))
            session.add(RolePermissionREVac311a84207a(role.id, "ANALYZE_CREATE"))
            session.add(RolePermissionREVac311a84207a(role.id, "ANALYZE_UPDATE"))
            session.add(RolePermissionREVac311a84207a(role.id, "ANALYZE_DELETE"))
            session.add(RolePermissionREVac311a84207a(role.id, "PUBLISH_ACCESS"))
            session.add(RolePermissionREVac311a84207a(role.id, "PUBLISH_CREATE"))
            session.add(RolePermissionREVac311a84207a(role.id, "PUBLISH_UPDATE"))
            session.add(RolePermissionREVac311a84207a(role.id, "PUBLISH_DELETE"))
            session.add(RolePermissionREVac311a84207a(role.id, "PUBLISH_PRODUCT"))

            session.commit()

        address = AddressREVac311a84207a("Cherry Tree Rd", "Beaconsfield, Buckinghamshire", "HP9 1BH", "United Kingdom")
        session.add(address)
        session.commit()

        organization = OrganizationREVac311a84207a(
            "The Clacks",
            "A network infrastructure of Semaphore Towers, that operate in a similar fashion to telegraph.",
            address.id,
        )
        session.add(organization)
        session.commit()

        profile = UserProfileREVac311a84207a(spellcheck=True, dark_theme=False)
        session.add(profile)
        session.commit()

        user = UserREVac311a84207a("user", "Terry Pratchett", profile.id)
        session.add(user)
        session.commit()

        session.add(UserOrganizationREVac311a84207a(user.id, organization.id))
        session.add(UserRoleREVac311a84207a(user.id, role.id))
        session.commit()


def downgrade() -> None:
    """Nothing to undo: the permissions and accounts are kept."""
