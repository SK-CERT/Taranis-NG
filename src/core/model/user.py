"""User module for the model representing a user in the system."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection

from managers.db_manager import db
from marshmallow import EXCLUDE, Schema, ValidationError, fields, post_load
from model.auth_provider import AuthProvider, UserAuthIdentity
from model.organization import Organization
from model.permission import Permission
from model.role import Role
from model.webauthn_credential import WebauthnCredential
from model.word_list import WordList
from shared.common import TZ
from shared.schema.organization import OrganizationIdSchema
from shared.schema.role import PermissionIdSchema, RoleIdSchema
from shared.schema.user import USER_STATUSES, HotkeySchema, UserIdentitySchema, UserPresentationSchema, UserSchemaBase
from shared.schema.word_list import WordListSchema
from sqlalchemy import or_, orm
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash


class Hotkey(db.Model):
    """Represents a hotkey for a user.

    Attributes:
        id (int): The unique identifier for the hotkey.
        key (str): The key associated with the hotkey.
        alias (str): The alias for the hotkey.
        user_id (int): The foreign key referencing the user.

    Args:
        db.Model: The base class for all models in the application.
    """

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String)
    alias = db.Column(db.String)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))

    def __init__(self, key: str, alias: str) -> None:
        """Initialize a User object."""
        self.id = None
        self.key = key
        self.alias = alias

    @classmethod
    def get_json(cls, user: User) -> dict:
        """Return the JSON representation of a user's hotkeys.

        Args:
            cls (class): The class object.
            user (User): The user object.

        Returns:
            dict: The JSON representation of the user's hotkeys.
        """
        schema = HotkeySchema(many=True)
        return schema.dump(user.hotkeys)

    @classmethod
    def update(cls, user: User, data: dict) -> dict:
        """Update the user's hotkeys with the provided data.

        Args:
            cls (class): The class object.
            user (User): The user object to update the hotkeys for.
            data (dict): The data containing the updated hotkeys information.

        Returns:
            dict: The updated hotkeys information in JSON format.
        """
        schema = NewHotkeySchema(many=True)
        updated_data = schema.load(data)
        user.hotkeys = updated_data
        db.session.commit()

        return cls.get_json(user)


class NewHotkeySchema(HotkeySchema):
    """Represents a schema for creating a new hotkey."""

    @post_load
    def make(self, data: dict, **kwargs) -> Hotkey:  # noqa: ANN003, ARG002
        """Create a new Hotkey instance based on the given data.

        Args:
            data (dict): A dictionary containing the data for the Hotkey.
            **kwargs: Additional keyword arguments.

        Returns:
            Hotkey: A new Hotkey instance.
        """
        return Hotkey(**data)


def is_external_user(user: User, external_permissions: Collection[str]) -> bool:
    """Whether a user is an external (asset portal) user: no role, only external permissions, no login identity.

    An account a login method provisioned holds no role while it waits for approval (or when the
    method grants none). It is not the asset portal's: an asset administrator who set its password
    would sign in as it once an administrator approves it and gives it roles. The portal never
    links identities (``add_new_external`` drops them).

    Args:
        user (User): The user.
        external_permissions (Collection[str]): The permissions an external user may hold.

    Returns:
        bool: True for an external user.
    """
    return not user.roles and not user.auth_identities and all(permission.id in external_permissions for permission in user.permissions)


class User(db.Model):
    """User class represents a user in the system.

    Attributes:
        id (int): The unique identifier of the user.
        username (str): The username of the user.
        name (str): The name of the user.
        password (str): The password of the user.
        organizations (list): The organizations the user belongs to.
        roles (list): The roles assigned to the user.
        permissions (list): The permissions granted to the user.
        title (str): The title of the user.
        subtitle (str): The subtitle of the user.
        tag (str): The tag associated with the user.
    """

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    name = db.Column(db.String(), nullable=False)
    password = db.Column(db.String(), nullable=True)
    email = db.Column(db.String(), nullable=True)
    status = db.Column(db.String(16), nullable=False, default="active", server_default="active")
    require_mfa = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    totp_secret = db.Column(db.String(), nullable=True)
    totp_last_used_step = db.Column(db.BigInteger, nullable=True)
    # When this account last completed a sign-in, whatever the method. UserAuthIdentity has its
    # own last_login_at, but that only covers external providers - a local password login writes
    # no identity row, so it would leave most accounts looking as if they had never signed in.
    last_login_at = db.Column(db.DateTime, nullable=True)

    organizations = db.relationship("Organization", secondary="user_organization")
    roles = db.relationship(Role, secondary="user_role")
    # Loaded with the user on every request, but each in a query of its own: joined into the one
    # that loads the user, they multiplied into permissions x hotkeys x every entry of every word
    # list the user highlights with (word lists join their categories and entries in turn). Word
    # lists only load when read (the profile's highlighting settings).
    permissions = db.relationship(Permission, secondary="user_permission", lazy="selectin")
    hotkeys = db.relationship(Hotkey, cascade="all, delete-orphan", lazy="selectin")
    word_lists = db.relationship(WordList, secondary="user_word_list", lazy="select")
    auth_identities = db.relationship(UserAuthIdentity, back_populates="user", cascade="all, delete-orphan")
    webauthn_credentials = db.relationship(WebauthnCredential, back_populates="user", cascade="all, delete-orphan")

    def __init__(
        self,
        id: int,  # noqa: A002, ARG002
        username: str,
        name: str,
        password: str | None = None,
        organizations: list | None = None,
        roles: list | None = None,
        permissions: list | None = None,
        email: str | None = None,
        status: str = "active",
        identities: list | None = None,
        require_mfa: bool = False,
    ) -> None:
        """Initialize a User object with the given parameters.

        Args:
            id (int): The unique identifier of the user.
            username (str): The username of the user.
            name (str): The name of the user.
            password (str): The password of the user; None for externally
                authenticated users (disables local password login).
            organizations (list): The organizations the user belongs to.
            roles (list): The roles assigned to the user.
            permissions (list): The permissions granted to the user.
            email (str): The e-mail address of the user.
            status (str): Account status (pending | active | disabled).
            identities (list): Identity links as dicts with auth_provider_id
                and external_username.
            require_mfa (bool): Whether this user must have a second factor,
                regardless of what the site, organization or provider demand.

        Returns:
            None
        """
        self.id = None
        self.username = username
        self.name = name
        self.password = generate_password_hash(password) if password else None
        self.email = email
        self.status = status if status in USER_STATUSES else "active"
        self.require_mfa = bool(require_mfa)
        self.auth_identities = [
            UserAuthIdentity(None, identity["auth_provider_id"], identity["external_username"]) for identity in identities or []
        ]
        self.organizations = []
        if organizations:
            for organization in organizations:
                self.organizations.append(Organization.find(organization.id))

        self.roles = []
        if roles:
            for role in roles:
                self.roles.append(Role.find(role.id))

        self.permissions = []
        if permissions:
            for permission in permissions:
                self.permissions.append(Permission.find(permission.id))

        self.hotkeys = []
        self.word_lists = []

        self.title = ""
        self.subtitle = ""
        self.tag = ""

    @orm.reconstructor
    def reconstruct(self) -> None:
        """Reconstruct the user object."""
        self.title = self.name
        self.subtitle = self.username
        self.tag = "mdi-account"

    def touch_login(self) -> None:
        """Record that this account has just signed in."""
        self.last_login_at = datetime.now(TZ)
        db.session.commit()

    @classmethod
    def find(cls, username: str) -> User | None:
        """Find a user by their username.

        Args:
            cls: The class object.
            username: The username of the user to find.

        Returns:
            The user object if found, None otherwise.
        """
        return cls.query.filter_by(username=username).first()

    @classmethod
    def find_by_id(cls, user_id: int) -> User | None:
        """Find a user by their ID.

        Args:
            cls: The class object.
            user_id: The ID of the user to find.

        Returns:
            The user object if found, None otherwise.
        """
        return db.session.get(cls, user_id)

    @classmethod
    def get_all(cls) -> list[User]:
        """Retrieve all instances of the User class from the database.

        Returns:
            list: A list of User instances, ordered by name in ascending order.
        """
        return cls.query.order_by(db.asc(User.name)).all()

    @classmethod
    def get(cls, search: str, organizations: list[Organization] | None) -> tuple[list[User], int]:
        """Retrieve users based on search criteria and organizations.

        Args:
            cls: The class object.
            search (str): The search string to filter users by name or username.
            organizations: Only users of one of these organizations; None: every user.

        Returns:
            tuple: A tuple containing two elements:
                    A list of users matching the search criteria and organizations, ordered by name.
                    The total count of users matching the search criteria and organizations.
        """
        query = cls.query

        if organizations is not None:
            # The join used to stop here, with no condition on the organization: every user of
            # any organization came back.
            query = query.filter(User.organizations.any(Organization.id.in_([organization.id for organization in organizations])))

        if search is not None:
            search_string = f"%{search}%"
            query = query.filter(or_(User.name.ilike(search_string), User.username.ilike(search_string)))

        return query.order_by(db.asc(User.name)).all(), query.count()

    @classmethod
    def get_all_json(cls, search: str) -> dict:
        """Retrieve all users matching the given search criteria and returns them as a JSON object.

        Args:
            cls: The class object.
            search: The search criteria.

        Returns:
            A JSON object containing the total count of users and a list of user items matching the search criteria.
        """
        users, count = cls.get(search, None)
        user_schema = UserPresentationSchema(many=True)
        return {"total_count": count, "items": user_schema.dump(users)}

    @classmethod
    def get_all_external_json(cls, user: User, search: str, external_permissions: Collection[str], *, members: bool = False) -> dict:
        """List the external users an organization's asset administrator manages.

        Args:
            cls (class): The class object.
            user (User): Who asks (holds MY_ASSETS_CONFIG).
            search (str): The search query.
            external_permissions (Collection[str]): The permissions an external user may hold.
            members (bool): List every user of the asker's organizations instead, for an asset
                group's allowed users (read-only: they are not managed here), with their id,
                username and name only.

        Returns:
            dict: The external users (or all members) of the asker's organizations (see :meth:`is_external`).
        """
        if not user.organizations:
            return {"total_count": 0, "items": []}
        users, _count = cls.get(search, list(user.organizations))
        if members:
            # The group's user picker shows a username and a name. Administrators are among the
            # members, and their e-mail, roles, permissions, identity links and MFA state are not
            # an asset administrator's to read.
            return {"total_count": len(users), "items": UserSchemaBase(many=True, only=("id", "username", "name")).dump(users)}
        listed = [one for one in users if is_external_user(one, external_permissions)]
        user_schema = UserPresentationSchema(many=True)
        return {"total_count": len(listed), "items": user_schema.dump(listed)}

    def is_external(self, external_permissions: Collection[str]) -> bool:
        """Whether the user is an external (asset portal) user: no role, and only external permissions."""
        return is_external_user(self, external_permissions)

    @classmethod
    def _managed_external(cls, actor: User, user_id: int, external_permissions: Collection[str]) -> User:
        """The external user ``actor`` may change or delete through the asset portal.

        The portal used to check only that the two shared an organization, so an asset
        administrator (MY_ASSETS_CONFIG, nothing more) could rename, set the password of, or delete
        any account of their organization - an administrator's included, whose roles stayed.

        Raises:
            ValueError: When the user does not exist, is not external, or belongs to an
                organization the actor does not.
        """
        target = db.session.get(cls, user_id)
        actor_organizations = {organization.id for organization in actor.organizations}
        if (
            target is None
            or not is_external_user(target, external_permissions)
            or not target.organizations
            or not {organization.id for organization in target.organizations} <= actor_organizations
        ):
            msg = "Only external users of your own organization can be changed here"
            raise ValueError(msg)
        return target

    @classmethod
    def _validate_identities(cls, user_id: int | None, identities: list[dict]) -> None:
        """Ensure none of the requested identity links belongs to another user.

        An identity maps one person at one provider, so it can only ever point at a
        single account - otherwise two Taranis users would answer to the same login.

        Args:
            user_id (int): The user being created/updated (None for new users).
            identities (list): Dicts with auth_provider_id and external_username.

        Raises:
            ValueError: When an identity is already linked to a different user.
        """
        for identity in identities:
            existing = UserAuthIdentity.query.filter_by(
                auth_provider_id=identity["auth_provider_id"],
                external_username=identity["external_username"],
            ).first()
            if existing and existing.user_id != user_id:
                # Name the account holding it: without that, resolving this means
                # hunting through every user's login identities by hand.
                owner = db.session.get(cls, existing.user_id)
                provider = db.session.get(AuthProvider, identity["auth_provider_id"])
                owner_name = f"'{owner.username}'" if owner else "another user"
                provider_name = f"'{provider.name}'" if provider else "this login method"
                msg = (
                    f"The identity '{identity['external_username']}' at {provider_name} is already linked to {owner_name}. "
                    f"An identity can belong to only one account - remove it from {owner_name} first, "
                    f"or link this account to a different identity."
                )
                raise ValueError(msg)

    @classmethod
    def add_new(cls, data: dict) -> None:
        """Add a new user to the database.

        Args:
            data: A dictionary containing the user data.
        """
        if not isinstance(data, dict):
            raise ValidationError({"_schema": ["Send the user as an object."]})
        cls._validate_identities(None, data.get("identities") or [])
        new_user_schema = NewUserSchema()
        user = new_user_schema.load(data)
        db.session.add(user)
        db.session.commit()

    @classmethod
    def provision_external(
        cls,
        provider: AuthProvider,
        username: str,
        name: str | None,
        email: str | None,
        external_id: str | None,
        *,
        issuer: str | None = None,
    ) -> User:
        """Auto-create a user account at first login through an external provider.

        The new account gets the provider's organization and default roles. Its
        status follows the provider's provisioning mode: pending for "approval"
        (admin must approve), active for "automatic".

        Args:
            provider (AuthProvider): The provider the user authenticated against.
            username (str): Username reported by the provider.
            name (str): Display name reported by the provider.
            email (str): E-mail address reported by the provider.
            external_id (str): Stable subject identifier at the provider.
            issuer (str): The SAML IdP that vouched for the subject.

        Returns:
            User: The newly created user, or the one a concurrent login created first.

        Raises:
            IntegrityError: When the account could not be written for a reason
                other than a concurrent login having already created it.
        """
        user = cls(-1, username, name or username, None, None, None, None)
        cls._apply_provider_defaults(user, provider, name, email)
        user.auth_identities = [UserAuthIdentity(None, provider.id, username, external_id, issuer)]
        db.session.add(user)
        return cls._commit_provisioning(user, provider, username, external_id, issuer)

    @classmethod
    def _apply_provider_defaults(cls, user: User, provider: AuthProvider, name: str | None, email: str | None) -> None:
        """Give an account exactly what a first login through this provider grants, and nothing more.

        Shared by :meth:`provision_external` and :meth:`adopt_external` so the two
        can never drift: whether the account row is new or an adopted orphan, what
        it ends up holding is decided by the provider alone.

        Args:
            user (User): The account being provisioned.
            provider (AuthProvider): The provider the user authenticated against.
            name (str): Display name reported by the provider.
            email (str): E-mail address reported by the provider.
        """
        user.status = "active" if provider.provisioning_mode == "automatic" else "pending"
        user.organizations = [provider.organization] if provider.organization else []
        user.roles = list(provider.default_roles)
        # Direct per-user grants are not inherited either: an adopted account must
        # end up with the provider's authority, never with whatever authority the
        # row happened to carry before it was orphaned.
        user.permissions = []
        user.name = name or user.username
        user.email = email

    @classmethod
    def adopt_external(
        cls,
        provider: AuthProvider,
        user: User,
        username: str,
        name: str | None,
        email: str | None,
        external_id: str | None,
        *,
        issuer: str | None = None,
    ) -> User:
        """Link an existing account that has no way in to an external provider.

        Used when auto-provisioning finds the username taken by an account that
        holds no credential able to log into it (see
        :func:`managers.auth_manager._is_orphaned_account`) - typically left
        behind when the provider it was provisioned by was deleted or re-created.
        Adopting it spares the administrator having to delete and re-provision the
        user by hand.

        The row is **re-provisioned, not inherited**: roles, permissions,
        organization and status are reset to what a first login through this
        provider grants. Keeping them would hand whoever can present this username
        at the identity provider whatever authority the account happened to carry -
        an orphaned administrator would give away its rights - and would let an
        already-active row walk past the approval step that "auto-create, admin
        approves" promises. The outcome is instead exactly what the administrator
        gets today by deleting the orphan and letting it be provisioned afresh.

        ``totp_secret`` is deliberately kept: it makes adoption fail closed, since
        whoever claims the row is then challenged for a code they do not have,
        while a returning legitimate user keeps the factor they enrolled.

        Args:
            provider (AuthProvider): The provider the user authenticated against.
            user (User): The orphaned account to link.
            username (str): Username reported by the provider.
            name (str): Display name reported by the provider.
            email (str): E-mail address reported by the provider.
            external_id (str): Stable subject identifier at the provider.
            issuer (str): The SAML IdP that vouched for the subject.

        Returns:
            User: The linked account, or the one a concurrent login resolved to.

        Raises:
            IntegrityError: When the link could not be written for a reason other
                than a concurrent login having already created it.
            ValueError: When the account is disabled: adoption resets the status, and
                must never switch an account back on that an administrator switched off.
        """
        if user.status == "disabled":
            msg = f"The disabled account '{user.username}' cannot be adopted by a login method"
            raise ValueError(msg)
        # Set directly rather than through set_status: the last-active-admin guard
        # must not fire here, because an orphan cannot log in and so was never a
        # reachable administrator to be the last of.
        cls._apply_provider_defaults(user, provider, name, email)
        user.auth_identities.append(UserAuthIdentity(user.id, provider.id, username, external_id, issuer))
        return cls._commit_provisioning(user, provider, username, external_id, issuer)

    @classmethod
    def _commit_provisioning(
        cls,
        user: User,
        provider: AuthProvider,
        username: str,
        external_id: str | None,
        issuer: str | None = None,
    ) -> User:
        """Commit a provisioning change, conceding to a concurrent login that won the race.

        Two callbacks for the same subject can arrive at once - a double-clicked
        login button is enough. The loser hits the identity uniqueness constraint;
        rather than leaving a failed transaction on the session for the rest of
        the request, it rolls back and adopts the winner's result.

        Args:
            user (User): The user the pending change belongs to.
            provider (AuthProvider): The provider being linked.
            username (str): Username reported by the provider.
            external_id (str): Stable subject identifier at the provider.
            issuer (str): The SAML IdP that vouched for the subject.

        Returns:
            User: The user owning the identity after the commit.

        Raises:
            IntegrityError: When the conflict was not a concurrent provisioning
                of this same identity.
            IdentityIssuerMismatchError: When the identity that won the race is bound
                to another IdP of the federation.
        """
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            identity = UserAuthIdentity.find_by_external(
                provider.id,
                external_id,
                username,
                issuer,
                bind_issuer=UserAuthIdentity.binds_issuer(provider),
            )
            if not identity:
                raise
            return identity.user
        return user

    @classmethod
    def set_status(cls, user_id: int, status: str) -> User:
        """Set the account status of a user (approve / disable / re-enable).

        Args:
            user_id (int): The ID of the user.
            status (str): New status (pending | active | disabled).

        Returns:
            User: The updated user.

        Raises:
            ValueError: For unknown statuses, unknown users, or when the change
                would deactivate the last active user manager.
        """
        if status not in USER_STATUSES:
            msg = f"Unknown user status: {status}"
            raise ValueError(msg)
        user = db.session.get(cls, user_id)
        if not user:
            msg = f"User {user_id} not found"
            raise ValueError(msg)
        cls._check_status_change(user, status)
        user.status = status
        db.session.commit()
        return user

    @classmethod
    def _check_status_change(cls, user: User, status: str) -> None:
        """Refuse a status change that would deactivate the last active user administrator.

        Args:
            user (User): The user whose status is changing.
            status (str): The requested new status.

        Raises:
            ValueError: When no other active user with CONFIG_USER_UPDATE would remain.
        """
        if status == "active" or user.status != "active" or "CONFIG_USER_UPDATE" not in user.get_permissions():
            return
        other_admins = [
            other
            for other in cls.query.filter(User.id != user.id, User.status == "active").all()
            if "CONFIG_USER_UPDATE" in other.get_permissions()
        ]
        if not other_admins:
            msg = "Cannot deactivate the last active user administrator"
            raise ValueError(msg)

    @classmethod
    def reset_mfa(cls, user_id: int, *, reset_totp: bool = True, reset_passkeys: bool = True) -> None:
        """Reset a user's MFA enrollments (admin recovery action).

        Args:
            user_id (int): The ID of the user.
            reset_totp (bool): Clear the TOTP enrollment.
            reset_passkeys (bool): Remove all registered passkeys.
        """
        user = db.session.get(cls, user_id)
        if not user:
            return
        if reset_totp:
            user.totp_secret = None
            user.totp_last_used_step = None
        if reset_passkeys:
            WebauthnCredential.delete_for_user(user_id)
        db.session.commit()

    @classmethod
    def add_new_external(cls, user: User, permissions: list, data: dict) -> None:
        """Add a new external user to the system.

        Args:
            cls: The class object.
            user: The user object.
            permissions: The list of permissions.
            data: The data for the new user.
        """
        new_user_schema = NewUserSchema()
        new_user = new_user_schema.load(data)
        new_user.roles = []
        new_user.organizations = user.organizations
        # Account settings that are not the portal's to give: an identity link would let whoever
        # holds that identity at a login provider into this account.
        new_user.auth_identities = []
        new_user.status = "active"
        new_user.require_mfa = False

        for permission in new_user.permissions[:]:
            if permission.id not in permissions:
                new_user.permissions.remove(permission)

        db.session.add(new_user)
        db.session.commit()

    @classmethod
    def update(cls, user_id: int, data: dict) -> None:
        """Update a user with the given user_id using the provided data.

        Args:
            cls (class): The class object.
            user_id (int): The ID of the user to be updated.
            data (dict): The data containing the updated user information.
        """
        schema = UpdateUserSchema()
        updated_user = schema.load(data)
        if not updated_user.get("username") or not updated_user.get("name"):
            # An update replaces the whole account record; without these it raised KeyError (500).
            raise ValidationError({"username": ["Required."], "name": ["Required."]})
        user = db.session.get(cls, user_id)
        user.username = updated_user["username"]
        user.name = updated_user["name"]
        if updated_user["password"]:  # update password only when user fill it
            user.password = generate_password_hash(updated_user["password"])
        elif updated_user.get("clear_password"):  # explicitly remove local password login
            user.password = None
        if "email" in updated_user:
            user.email = updated_user["email"]
        # Clients that do not know this field omit it from their PUT.
        # Absence means "leave unchanged"; an explicit false still clears it.
        if "require_mfa" in data:
            user.require_mfa = bool(updated_user.get("require_mfa"))
        if updated_user.get("status") in USER_STATUSES and updated_user["status"] != user.status:
            cls._check_status_change(user, updated_user["status"])
            user.status = updated_user["status"]
        if updated_user.get("identities") is not None:
            cls._validate_identities(user_id, updated_user["identities"])
            desired = {(identity["auth_provider_id"], identity["external_username"]) for identity in updated_user["identities"]}
            user.auth_identities = [
                identity for identity in user.auth_identities if (identity.auth_provider_id, identity.external_username) in desired
            ]
            existing = {(identity.auth_provider_id, identity.external_username) for identity in user.auth_identities}
            for provider_id, external_username in desired - existing:
                user.auth_identities.append(UserAuthIdentity(user_id, provider_id, external_username))
        user.organizations = []
        for o in updated_user["organizations"]:
            org = Organization.find(o.id)
            if org:
                user.organizations.append(org)
        user.roles = []
        for r in updated_user["roles"]:
            role = Role.find(r.id)
            if role:
                user.roles.append(role)
        user.permissions = []
        for p in updated_user["permissions"]:
            perm = Permission.find(p.id)
            if perm:
                user.permissions.append(perm)
        db.session.commit()

    @classmethod
    def update_external(cls, current_user: User, assets_permissions: list, user_id: int, data: dict) -> None:
        """Update an external user with the provided data.

        Args:
            cls (class): The class object.
            current_user (User): The current user performing the update.
            assets_permissions (list): The list of ASSETS permissions.
            user_id (int): The ID of the user to be updated.
            data (dict): The data to update the user with.
        """
        schema = UpdateUserSchema()
        user_data = schema.load(data)
        user = cls._managed_external(current_user, user_id, assets_permissions)
        user.username = user_data["username"]
        user.name = user_data["name"]
        if user_data["password"]:  # update password only when user fill it
            user.password = generate_password_hash(user_data["password"])
        user.permissions = []
        for p in user_data["permissions"]:
            perm = Permission.find(p.id)
            if perm and perm.id in assets_permissions:
                user.permissions.append(perm)
        db.session.commit()

    @classmethod
    def delete(cls, user_id: int) -> None:
        """Delete a user from the database.

        Args:
            cls (class): The class representing the user model.
            user_id (int): The ID of the user to be deleted.
        """
        user = db.session.get(cls, user_id)
        db.session.delete(user)
        db.session.commit()

    @classmethod
    def delete_external(cls, user: User, user_id: int, external_permissions: Collection[str]) -> None:
        """Delete an external user from the database.

        Args:
            cls (class): The class object.
            user (User): The user performing the deletion.
            user_id (int): The ID of the user to be deleted.
            external_permissions (Collection[str]): The permissions an external user may hold.
        """
        existing_user = cls._managed_external(user, user_id, external_permissions)
        db.session.delete(existing_user)
        db.session.commit()

    def get_permissions(self) -> list[int]:
        """Return a list of all permissions associated with the user.

        Returns:
            list: A list of permission IDs.
        """
        all_permissions = set()

        for permission in self.permissions:
            all_permissions.add(permission.id)

        for role in self.roles:
            all_permissions.update(role.get_permissions())

        return list(all_permissions)

    @property
    def has_password(self) -> bool:
        """Tell whether local password login is available for this user."""
        return bool(self.password)

    @property
    def mfa(self) -> dict:
        """Summarize the user's MFA enrollments for the GUI."""
        return {
            "totp": bool(self.totp_secret),
            "passkeys": len(self.webauthn_credentials),
            "passkey_details": [credential.to_json() for credential in self.webauthn_credentials],
        }

    def get_current_organization_name(self) -> str:
        """Return the name of the current organization.

        Returns:
            str: The name of the current organization. If no organization is available, an empty string is returned.
        """
        if len(self.organizations) > 0:
            return self.organizations[0].name
        return ""


class NewUserSchema(UserSchemaBase):
    """NewUserSchema class for defining the schema of a new user.

    Attributes:
        roles (Nested): A nested field representing the roles of the user.
        permissions (Nested): A nested field representing the permissions of the user.
        organizations (Nested): A nested field representing the organizations the user belongs to.

    Returns:
        User: A User object created from the given data.
    """

    roles = fields.Nested(RoleIdSchema, many=True)
    permissions = fields.Nested(PermissionIdSchema, many=True)
    organizations = fields.Nested(OrganizationIdSchema, many=True)
    identities = fields.Nested(UserIdentitySchema, many=True, load_default=None, allow_none=True)

    @post_load
    def make(self, data: dict, **kwargs) -> User:  # noqa: ANN003, ARG002
        """Create a new User object based on the provided data.

        Args:
            data (dict): A dictionary containing the user data.
            **kwargs: Additional keyword arguments.

        Returns:
            User: A new User object initialized with the provided data.
        """
        return User(**data)


class UpdateUserSchema(UserSchemaBase):
    """Schema for updating user information.

    Attributes:
        password (str): The user's password. If not provided, the password will not be updated.
        clear_password (bool): When true and no password is given, remove the local password.
        roles (list): A list of role IDs assigned to the user.
        permissions (list): A list of permission IDs assigned to the user.
        organizations (list): A list of organization IDs associated with the user.
        identities (list): Identity links (auth_provider_id + external_username).
    """

    password = fields.Str(load_default=None, allow_none=True)
    clear_password = fields.Bool(load_default=False)
    roles = fields.Nested(RoleIdSchema, many=True)
    permissions = fields.Nested(PermissionIdSchema, many=True)
    organizations = fields.Nested(OrganizationIdSchema, many=True)
    identities = fields.Nested(UserIdentitySchema, many=True, load_default=None, allow_none=True)


class UserOrganization(db.Model):
    """Represents the association table between User and Organization.

    Attributes:
        user_id (int): The ID of the user.
        organization_id (int): The ID of the organization.
    """

    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    organization_id = db.Column(db.Integer, db.ForeignKey("organization.id"), primary_key=True)


class UserRole(db.Model):
    """Model class representing the association table between User and Role.

    Attributes:
        user_id (int): The ID of the user.
        role_id (int): The ID of the role.
    """

    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    role_id = db.Column(db.Integer, db.ForeignKey("role.id"), primary_key=True)


class UserPermission(db.Model):
    """Represents the association table between User and Permission models.

    Attributes:
        user_id (int): The ID of the user.
        permission_id (str): The ID of the permission.
    """

    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    permission_id = db.Column(db.String, db.ForeignKey("permission.id"), primary_key=True)


class UserWordList(db.Model):
    """Model class representing the association table between User and WordList.

    Attributes:
        user_id (int): The ID of the user.
        word_list_id (int): The ID of the word list.
    """

    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), primary_key=True)
    word_list_id = db.Column(db.Integer, db.ForeignKey("word_list.id"), primary_key=True)

    def __init__(self, user_id: int, word_list_id: int) -> None:
        """Initialize a UserWordList object."""
        self.user_id = user_id
        self.word_list_id = word_list_id

    @classmethod
    def get_json(cls, user: User) -> dict:
        """Return the JSON representation of a user's word lists.

        Args:
            cls (class): The class object.
            user (User): The user object.

        Returns:
            dict: The JSON representation of the user's word lists.
        """
        schema = WordListSchema(many=True)
        return schema.dump(user.word_lists)

    @classmethod
    def update(cls, user: User, data: dict) -> dict:
        """Update the user's word list with the provided data.

        Args:
            cls (class): The class object.
            user (User): The user object to update the word list for.
            data (dict): The data containing the updated word list information.

        Returns:
            dict: The updated word list information in JSON format.
        """
        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise ValidationError({"_schema": ["Send the word lists as a list of {id}."]})
        ids = [item.get("id") for item in data]
        user.word_lists = [db.session.get(WordList, i) for i in ids if i is not None]

        db.session.commit()
        return cls.get_json(user)


class NewUserWordListSchema(Schema):
    """Represents a schema for creating a new UserWordList."""

    class Meta(Schema.Meta):  # ty: ignore[incompatible-attribute-override]  # astral-sh/ty#4711
        """Meta class to define schema behavior."""

        unknown = EXCLUDE

    user_id = fields.Int()
    word_list_id = fields.Int()

    @post_load
    def make(self, data: dict, **kwargs) -> UserWordList:  # noqa: ANN003, ARG002
        """Create a new UserWordList instance based on the given data.

        Args:
            data (dict): A dictionary containing the data for the UserWordList.
            **kwargs: Additional keyword arguments.

        Returns:
            UserWordList: A new UserWordList instance.
        """
        return UserWordList(**data)
