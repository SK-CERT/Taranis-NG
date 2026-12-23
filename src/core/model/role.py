"""Role model."""

from typing import TYPE_CHECKING, Any

from managers.db_manager import db
from marshmallow import fields, post_load
from model.permission import Permission
from shared.schema.role import PermissionIdSchema, RolePresentationSchema, RoleSchemaBase
from sqlalchemy import or_, orm

if TYPE_CHECKING:
    from shared.schema.role import PermissionId


class NewRoleSchema(RoleSchemaBase):
    """New Role schema.

    Attributes:
        permissions (list): List of permissions.
    """

    permissions = fields.Nested(PermissionIdSchema, many=True)

    @post_load
    def make(self, data: dict, **kwargs) -> "Role":  # noqa: ANN003, ARG002 - marshmallow passes many/partial to post_load hooks
        """Return a new Role object.

        Args:
            data (dict): Data to create a new Role object.
            **kwargs: Extra arguments marshmallow passes to post_load hooks.

        Returns:
            Role: New Role object.
        """
        return Role(**data)


class Role(db.Model):
    """Role model.

    Attributes:
        id (int): Role ID.
        name (str): Role name.
        description (str): Role description.
        permissions (list): List of permissions.
    """

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), unique=True, nullable=False)
    description = db.Column(db.String())

    permissions = db.relationship(Permission, secondary="role_permission")

    def __init__(
        self,
        id: int | None,  # noqa: A002, ARG002 - the schema field marshmallow unpacks into the constructor
        name: str,
        description: str | None,
        permissions: "list[PermissionId] | list[Permission]",
    ) -> None:
        """Initialize a new Role object.

        Args:
            id (int | None): Ignored; the database assigns the ID.
            name (str): Role name.
            description (str | None): Role description.
            permissions (list[PermissionId] | list[Permission]): The permissions, looked up again by their IDs.
        """
        self.id = None
        self.name = name
        self.description = description
        self.permissions = []
        for permission in permissions:
            self.permissions.append(Permission.find(permission.id))

        self.title = ""
        self.subtitle = ""
        self.tag = ""

    @orm.reconstructor
    def reconstruct(self) -> None:
        """Reconstruct the object."""
        self.title = self.name
        self.subtitle = self.description
        self.tag = "mdi-account-arrow-right"

    @classmethod
    def find(cls, role_id: int | str) -> "Role | None":
        """Find a role by ID.

        Args:
            role_id (int | str): Role ID; the role ID schemas deliver it as text.

        Returns:
            Role | None: Role object.
        """
        return db.session.get(cls, role_id)

    @classmethod
    def find_by_name(cls, role_name: str) -> "Role | None":
        """Find a role by name.

        Args:
            role_name (str): Role name.

        Returns:
            Role | None: Role object.
        """
        return cls.query.filter_by(name=role_name).first()

    @classmethod
    def get_all(cls) -> "list[Role]":
        """Get all roles.

        Returns:
            list[Role]: List of roles.
        """
        return cls.query.order_by(db.asc(Role.name)).all()

    @classmethod
    def get(cls, search: str | None) -> "tuple[list[Role], int]":
        """Get roles.

        Args:
            search (str | None): Search string.

        Returns:
            tuple[list[Role], int]: Roles and count.
        """
        query = cls.query

        if search is not None:
            search_string = f"%{search}%"
            query = query.filter(or_(Role.name.ilike(search_string), Role.description.ilike(search_string)))

        return query.order_by(db.asc(Role.name)).all(), query.count()

    @classmethod
    def get_all_json(cls, search: str | None) -> dict[str, Any]:
        """Get all roles in JSON format.

        Args:
            search (str | None): Search string.

        Returns:
            dict[str, Any]: Roles in JSON format.
        """
        roles, count = cls.get(search)
        roles_schema = RolePresentationSchema(many=True)
        return {"total_count": count, "items": roles_schema.dump(roles)}

    @classmethod
    def add_new(cls, data: dict) -> None:
        """Add a new role.

        Args:
            data (dict): Data to create a new role.
        """
        new_role_schema = NewRoleSchema()
        role = new_role_schema.load(data)
        db.session.add(role)
        db.session.commit()

    def get_permissions(self) -> set[str]:
        """Get all permissions.

        Returns:
            set[str]: Set of all permission IDs.
        """
        all_permissions = set()
        for permission in self.permissions:
            all_permissions.add(permission.id)

        return all_permissions

    @classmethod
    def update(cls, role_id: int, data: dict) -> None:
        """Update a role.

        Args:
            role_id (int): Role ID.
            data (dict): Data to update a role.
        """
        schema = NewRoleSchema()
        updated_role = schema.load(data)
        role = db.session.get(cls, role_id)
        role.name = updated_role.name
        role.description = updated_role.description
        role.permissions = updated_role.permissions
        db.session.commit()

    @classmethod
    def delete(cls, role_id: int) -> None:
        """Delete a role.

        Args:
            role_id (int): Role ID.
        """
        role = db.session.get(cls, role_id)
        db.session.delete(role)
        db.session.commit()


class RolePermission(db.Model):
    """Role Permission model.

    Attributes:
        role_id (int): Role ID.
        permission_id (str): Permission ID.
    """

    role_id = db.Column(db.Integer, db.ForeignKey("role.id"), primary_key=True)
    permission_id = db.Column(db.String, db.ForeignKey("permission.id"), primary_key=True)
