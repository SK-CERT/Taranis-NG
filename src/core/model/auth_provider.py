"""Authentication provider model (multiple simultaneous identity providers).

Kind-specific non-secret settings live in the ``config`` JSON column:

- oidc: issuer_url, internal_issuer_url (back-channel address of the same
  issuer; the browser-facing endpoints and the issuer itself are never rewritten
  to it), allow_insecure_internal_transport (default False; permits plain HTTP
  on the internal issuer hop only), client_id, scopes, username_claim,
  name_claim, email_claim, redirect_uri_override, logout_url, pkce_method
- oauth2: authorize_url, token_url, userinfo_url, client_id, scopes,
  username_claim, name_claim, email_claim, pkce_method
- saml (single IdP): idp_sso_url, idp_entity_id, idp_certificate, sp_entity_id,
  acs_url_override, username_attr, name_attr, email_attr
- saml (federation / discovery mode, when discovery_url is set): discovery_url,
  discovery_params (raw query string appended to the WAYF; some federations
  accept a filter parameter here), federation_metadata_url,
  federation_metadata_cert (PEM trust anchor), federation_metadata_refresh_hours;
  the idp_* fields are then unused, the chosen IdP being resolved from the
  verified federation metadata
- ldap: server_url, use_tls, ca_cert, user_dn_template OR (bind_dn, search_base,
  search_filter, username_attr, name_attr)
- local: (empty)

Passkeys are NOT a provider kind: they are credentials owned by users, and the
relying-party configuration they need is a site-wide security setting (see
:mod:`model.security_settings`).

The single secret per provider (OIDC/OAuth2 client secret, LDAP bind password)
is stored Fernet-encrypted in the ``secret`` column.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import TYPE_CHECKING

from managers import crypto_manager
from managers.db_manager import db
from managers.log_manager import logger
from managers.stored_secrets import changed_destination, refuse_moved_secret
from marshmallow import fields, post_load
from model.organization import Organization
from model.role import Role
from shared.common import TZ
from shared.schema.auth_provider import AUTH_PROVIDER_KINDS, AuthProviderSchema
from shared.schema.organization import OrganizationIdSchema
from shared.schema.role import RoleIdSchema

if TYPE_CHECKING:
    from collections.abc import Callable

# A slug is a URL-safe, stable identifier used in the IdP-facing auth URLs
# (metadata/ACS/discovery, OAuth redirect) instead of the database id, so those
# URLs survive recreating a provider or moving between environments.
SLUG_PATTERN = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?$")


def slugify(value: str) -> str:
    """Turn a display name into a URL-safe slug (lowercase, hyphen-separated)."""
    slug = re.sub(r"[^a-z0-9]+", "-", (value or "").strip().lower()).strip("-")
    return slug or "provider"


SINGLETON_KINDS = ("local",)
# The config keys that say where a provider's secret goes: an OIDC/OAuth 2.0 client secret to the
# issuer's or the configured endpoints, an LDAP bind password to the server, over TLS or not.
SECRET_DESTINATION_KEYS = (
    "issuer_url",
    "internal_issuer_url",
    "allow_insecure_internal_transport",
    "authorize_url",
    "token_url",
    "userinfo_url",
    "server_url",
    "use_tls",
    "ca_cert",
)


def secret_destination(kind: str | None, config: dict | None) -> dict:
    """Where a provider's secret goes, from its config: SECRET_DESTINATION_KEYS with their defaults.

    A key left out means its default, so that saving a dialog that now sends it does not read as
    a change: LDAP uses TLS unless told otherwise, and the internal hop is HTTPS unless opted out.
    ``use_tls`` is read exactly as :class:`auth.ldap_authenticator.LDAPAuthenticator` reads it
    (absent is TLS, a stored ``null`` is plain), or this check and the login could disagree on
    whether the bind password travels in clear text.
    """
    config = config if isinstance(config, dict) else {}
    view = {key: config.get(key) for key in SECRET_DESTINATION_KEYS}
    if kind == "ldap":
        view["use_tls"] = bool(config.get("use_tls", True))
    if view["allow_insecure_internal_transport"] is None:
        view["allow_insecure_internal_transport"] = False
    return view


FORM_KINDS = ("local", "ldap")
# kinds that log in via a browser redirect to the IdP; oidc/oauth2 use the
# /auth/oauth/... endpoints, saml uses the /auth/saml/... endpoints
REDIRECT_KINDS = ("oidc", "oauth2", "saml")
OAUTH_KINDS = ("oidc", "oauth2")


class NewAuthProviderSchema(AuthProviderSchema):
    """Schema for creating a new authentication provider."""

    organization = fields.Nested(OrganizationIdSchema, allow_none=True, load_default=None)
    default_roles = fields.Nested(RoleIdSchema, many=True, load_default=list)

    @post_load
    def make(self, data: dict, **kwargs) -> AuthProvider:  # noqa: ANN003, ARG002
        """Create a new AuthProvider from deserialized data.

        Args:
            data (dict): Deserialized provider data.
            **kwargs: Additional keyword arguments.

        Returns:
            AuthProvider: New authentication provider object.
        """
        return AuthProvider(**data)


class AuthProvider(db.Model):
    """Authentication provider configured in the database.

    Attributes:
        id (int): Provider ID.
        name (str): Display name (unique, shown on the login page).
        slug (str): URL-safe stable identifier (unique) used in the IdP-facing
            auth URLs instead of the database id, so registering the provider at
            an IdP survives recreation and moving between environments.
        kind (str): One of local | oidc | oauth2 | saml | ldap.
        enabled (bool): Whether the provider can be used for login.
        organization_id (int): Organization assigned to auto-created users.
        provisioning_mode (str): manual (linked identities only) | approval
            (auto-create pending users) | automatic (auto-create active users).
        allowed_domains (str): Comma-separated email domains allowed to
            auto-provision; empty means all.
        require_mfa (bool): Force MFA for form-based logins (local/ldap kinds).
        config (dict): Kind-specific non-secret settings (see module docstring).
        secret (str): Fernet-encrypted secret (client secret / bind password).
        updated_by (str): User who last updated the record.
        updated_at (datetime): Timestamp of the last update.
    """

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(), nullable=False, unique=True)
    slug = db.Column(db.String(), nullable=False, unique=True)
    kind = db.Column(db.String(16), nullable=False)
    enabled = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    organization_id = db.Column(db.Integer, db.ForeignKey("organization.id"), nullable=True)
    provisioning_mode = db.Column(db.String(16), nullable=False, default="manual", server_default="manual")
    allowed_domains = db.Column(db.String(), nullable=True)
    require_mfa = db.Column(db.Boolean, nullable=False, default=False, server_default="false")
    config = db.Column(db.JSON, nullable=False, default=dict)
    secret = db.Column(db.String(), nullable=True)
    updated_by = db.Column(db.String())
    updated_at = db.Column(db.DateTime)

    organization = db.relationship("Organization")
    default_roles = db.relationship("Role", secondary="auth_provider_role")

    def __init__(
        self,
        name: str,
        kind: str,
        slug: str | None = None,
        enabled: bool = False,
        organization: object | None = None,
        default_roles: list | None = None,
        provisioning_mode: str = "manual",
        allowed_domains: str | None = "",
        require_mfa: bool = False,
        config: dict | None = None,
        secret: str | None = None,
        id: int | None = None,  # noqa: A002, ARG002
    ) -> None:
        """Create a new authentication provider."""
        self.name = name
        self.slug = (slug or "").strip()
        self.kind = kind
        self.enabled = enabled
        self.organization = Organization.find(organization.id) if organization else None
        self.default_roles = [role for role in (Role.find(r.id) for r in default_roles or []) if role]
        self.provisioning_mode = provisioning_mode
        self.allowed_domains = allowed_domains or ""
        self.require_mfa = require_mfa
        self.config = config or {}
        self.secret = crypto_manager.encrypt(secret) if secret else None

    @property
    def has_secret(self) -> bool:
        """Tell whether a secret is stored for this provider."""
        return bool(self.secret)

    def get_secret_plaintext(self) -> str | None:
        """Decrypt and return the stored secret, or None when absent or undecryptable."""
        if not self.secret:
            return None
        return crypto_manager.decrypt(self.secret)

    def get_allowed_domains(self) -> list[str]:
        """Return the allowed email domains as a normalized list (empty = all)."""
        return [domain.strip().lower() for domain in (self.allowed_domains or "").split(",") if domain.strip()]

    @classmethod
    def find(cls, provider_id: int) -> AuthProvider | None:
        """Find an authentication provider by ID.

        Args:
            provider_id (int): Provider ID.

        Returns:
            AuthProvider: Provider object or None.
        """
        return db.session.get(cls, provider_id)

    @classmethod
    def find_by_slug(cls, slug: str) -> AuthProvider | None:
        """Find an authentication provider by its URL slug.

        Args:
            slug (str): Provider slug.

        Returns:
            AuthProvider: Provider object or None.
        """
        if not slug:
            return None
        return cls.query.filter_by(slug=slug).first()

    @classmethod
    def _unique_slug(cls, base: str, provider_id: int | None = None) -> str:
        """Return a unique slug derived from ``base`` (appending -2, -3, ... on collision)."""
        base = slugify(base)
        candidate = base
        suffix = 2
        while True:
            existing = cls.query.filter_by(slug=candidate).first()
            if not existing or existing.id == provider_id:
                return candidate
            candidate = f"{base}-{suffix}"
            suffix += 1

    @classmethod
    def get_all(cls) -> list[AuthProvider]:
        """Get all authentication providers ordered by id (the order they were created)."""
        return cls.query.order_by(db.asc(AuthProvider.id)).all()

    @classmethod
    def get_enabled(cls) -> list[AuthProvider]:
        """Get all enabled authentication providers ordered by id.

        This is the order the login page shows them in, so it is the admin's to
        control: renaming a provider must not reshuffle the login buttons.
        """
        return cls.query.filter_by(enabled=True).order_by(db.asc(AuthProvider.id)).all()

    @classmethod
    def get_enabled_by_kind(cls, kinds: tuple | list) -> list[AuthProvider]:
        """Get enabled providers of the given kinds ordered by id.

        Args:
            kinds (tuple | list): Provider kinds to include.
        """
        return cls.query.filter(AuthProvider.enabled.is_(True), AuthProvider.kind.in_(kinds)).order_by(db.asc(AuthProvider.id)).all()

    @classmethod
    def get(cls, search_string: str | None) -> tuple[list[AuthProvider], int]:
        """Get authentication providers filtered by a search string, ordered by id.

        Args:
            search_string (str): Search string.

        Returns:
            tuple: Providers and their count.
        """
        query = cls.query
        if search_string is not None:
            query = query.filter(AuthProvider.name.ilike(f"%{search_string}%"))
        return query.order_by(db.asc(AuthProvider.id)).all(), query.count()

    @classmethod
    def get_all_json(cls, search: str | None) -> dict:
        """Get all authentication providers in JSON format.

        Args:
            search (str): Search string.

        Returns:
            dict: Total count and provider items (secrets are never dumped).
        """
        providers, count = cls.get(search)
        schema = AuthProviderSchema(many=True)
        items = schema.dump(providers)
        for item, provider in zip(items, providers, strict=True):
            item["linked_identity_count"] = UserAuthIdentity.count_for_provider(provider.id)
        return {"total_count": count, "items": items}

    @classmethod
    def _validate(cls, provider: AuthProvider, provider_id: int | None = None, *, keeps_stored_secret: bool = True) -> None:
        """Validate provider constraints (kind values, singleton kinds, certificates, OIDC config).

        ``keeps_stored_secret`` is False when the update removes the stored secret, so an empty
        secret is not checked as the stored one.

        Raises:
            ValueError: When the kind is unknown, a singleton kind already
                exists, the slug is malformed or taken, a SAML certificate
                cannot be parsed, or the OIDC/OAuth2 config is inconsistent
                (unusable internal issuer URL, invalid insecure-transport
                opt-in, or plain HTTP without the opt-in).
        """
        if provider.kind not in AUTH_PROVIDER_KINDS:
            msg = f"Unknown authentication provider kind: {provider.kind}"
            raise ValueError(msg)
        slug = (provider.slug or "").strip()
        if not SLUG_PATTERN.match(slug):
            msg = "The slug may contain only lowercase letters, digits and hyphens, and must start and end with one"
            raise ValueError(msg)
        taken = cls.query.filter_by(slug=slug).first()
        if taken and taken.id != provider_id:
            msg = f"The slug '{slug}' is already used by another login method"
            raise ValueError(msg)
        if provider.kind in SINGLETON_KINDS:
            existing = cls.query.filter_by(kind=provider.kind).first()
            if existing and existing.id != provider_id:
                msg = f"Only one provider of kind '{provider.kind}' is allowed"
                raise ValueError(msg)
        if provider.kind == "saml":
            # a certificate or keypair that does not parse would otherwise only
            # fail at the first login, as an opaque "auth_failed"
            from auth.saml_authenticator import (  # noqa: PLC0415 - avoid an import cycle at module load
                load_idp_certificates,
                validate_sp_keypair,
            )
            from auth.saml_federation import is_federation_mode  # noqa: PLC0415

            config = provider.config or {}
            if is_federation_mode(config):
                # No single pinned IdP certificate in federation mode: the chosen
                # IdP is resolved from the federation metadata, whose signature is
                # verified against this pinned trust anchor. Both must be present
                # and the anchor must parse.
                if not config.get("federation_metadata_url"):
                    msg = "Federation mode needs a federation metadata URL"
                    raise ValueError(msg)
                if not (config.get("federation_metadata_cert") or "").strip():
                    msg = "Federation mode needs the federation metadata signing certificate (the trust anchor)"
                    raise ValueError(msg)
                load_idp_certificates(config["federation_metadata_cert"])
            else:
                load_idp_certificates(config.get("idp_certificate", ""))

            # The SP private key (in the encrypted secret column) and its certificate must
            # belong together, or the IdP encrypts to a key we cannot use. On edit an empty
            # secret means "keep the stored key", so fall back to the saved one.
            certificate = (config.get("sp_certificate") or "").strip()
            private_key = provider.get_secret_plaintext() or ""
            if not private_key and provider_id and keeps_stored_secret:
                existing = db.session.get(cls, provider_id)
                private_key = (existing.get_secret_plaintext() or "") if existing else ""

            if certificate or private_key:
                if not (certificate and private_key):
                    msg = "A service provider keypair needs both the private key and the certificate"
                    raise ValueError(msg)
                validate_sp_keypair(private_key, certificate)
        if provider.kind in OAUTH_KINDS:
            cls._validate_oidc_config(provider.config or {})
        if provider.kind == "ldap":
            cls._validate_ldap_config(provider.config or {})

    @classmethod
    def _validate_ldap_config(cls, config: dict) -> None:
        """Validate the LDAP ``config`` dict at save time.

        ``use_tls`` may be left out (TLS) or be a real boolean. Anything else is read by the
        login by its truthiness - a ``null`` as plain LDAP - while it looks like the default
        to a reader, so it is refused rather than stored.

        Raises:
            ValueError: When ``use_tls`` is present and not a boolean.
        """
        if "use_tls" in config and not isinstance(config["use_tls"], bool):
            msg = "use_tls must be true or false"
            raise ValueError(msg)

    @classmethod
    def _validate_oidc_config(cls, config: dict) -> None:
        """Validate the OAuth2/OIDC ``config`` dict at save time.

        The GUI enforces these rules in its forms, but ``config`` is a free-form
        dict writable through the API, where an invalid value would otherwise
        only surface as an opaque "auth_failed" on the first login:

        - a whitespace-only ``internal_issuer_url`` is normalised to absent, so
          it cannot redirect every back-channel call to an invalid URL (the
          runtime treats blank as set because ``bool(" ")`` is true);
        - the insecure-transport opt-in must be a real boolean — the string
          ``"false"`` previously evaluated truthy and enabled plain HTTP;
        - a leftover opt-in with no internal issuer is dropped (it is a no-op
          at runtime; persisting it would silently re-arm later);
        - a plain-HTTP internal issuer is rejected unless the opt-in is on or
          the host is loopback, mirroring
          :func:`auth.url_guard.assert_auth_endpoint_url`.

        Raises:
            ValueError: When the internal issuer URL is not an acceptable
                http(s) URL, or plain HTTP is used without the opt-in.
        """
        from urllib.parse import urlparse  # noqa: PLC0415 - stdlib, but keep the hot import path lean

        internal_issuer = str(config.get("internal_issuer_url") or "").strip()
        if "internal_issuer_url" in config:
            if internal_issuer:
                config["internal_issuer_url"] = internal_issuer
            else:
                config.pop("internal_issuer_url", None)

        flag = config.get("allow_insecure_internal_transport")
        if "allow_insecure_internal_transport" in config:
            if flag is True or flag is False:
                pass
            elif isinstance(flag, str):
                # Accept obvious JSON-ish spellings, reject anything murky.
                lowered = flag.strip().lower()
                if lowered in ("true", "1", "yes", "on"):
                    config["allow_insecure_internal_transport"] = True
                elif lowered in ("false", "0", "no", "off", ""):
                    config["allow_insecure_internal_transport"] = False
                else:
                    msg = "allow_insecure_internal_transport must be a boolean"
                    raise ValueError(msg)
            elif isinstance(flag, int):
                config["allow_insecure_internal_transport"] = bool(flag)
            else:
                msg = "allow_insecure_internal_transport must be a boolean"
                raise ValueError(msg)

        if not internal_issuer:
            # The opt-in is meaningless without an internal issuer; drop it so a
            # later-added URL cannot silently inherit the stale opt-in.
            config.pop("allow_insecure_internal_transport", None)
            return

        parsed = urlparse(internal_issuer)
        if parsed.scheme not in ("http", "https"):
            msg = "The internal issuer URL must be an http(s) URL"
            raise ValueError(msg)
        if not parsed.hostname:
            msg = "The internal issuer URL has no host"
            raise ValueError(msg)
        if parsed.username is not None or parsed.password is not None:
            msg = "The internal issuer URL must not contain credentials"
            raise ValueError(msg)
        if parsed.fragment:
            msg = "The internal issuer URL must not contain a fragment"
            raise ValueError(msg)
        if parsed.scheme == "http" and not config.get("allow_insecure_internal_transport"):
            from auth.url_guard import is_loopback_host  # noqa: PLC0415 - avoid an import cycle at module load

            if not is_loopback_host(parsed.hostname):
                msg = 'The internal issuer URL must use HTTPS unless "Allow insecure internal transport" is enabled'
                raise ValueError(msg)

    @classmethod
    def add_new(cls, data: dict, user_name: str) -> AuthProvider:
        """Add a new authentication provider.

        Args:
            data (dict): Provider data (plaintext secret is encrypted here).
            user_name (str): User who is creating the provider.

        Returns:
            AuthProvider: New provider object.
        """
        schema = NewAuthProviderSchema()
        new = schema.load(data)
        # An admin-supplied slug is respected (and validated); a blank one is
        # auto-generated from the name and made unique.
        new.slug = (new.slug or "").strip() or cls._unique_slug(new.name)
        cls._validate(new)
        new.updated_by = user_name
        new.updated_at = datetime.now(TZ)
        db.session.add(new)
        db.session.commit()
        return new

    @classmethod
    def update(cls, provider_id: int, data: dict, user_name: str) -> AuthProvider:
        """Update an existing authentication provider.

        An empty/absent secret keeps the currently stored one; with ``clear_secret: true`` it is
        removed instead (an OIDC client turned public, LDAP moved to direct bind, a SAML service
        provider that no longer decrypts assertions).

        Args:
            provider_id (int): ID of the provider to update.
            data (dict): New provider data.
            user_name (str): User who is updating the provider.

        Returns:
            AuthProvider: Updated provider object.
        """
        data = dict(data or {})
        # JSON true only: "false", or any other non-empty value, must not remove the secret.
        clear_secret = data.pop("clear_secret", False) is True
        schema = NewAuthProviderSchema()
        new = schema.load(data)
        clear_secret = clear_secret and not new.secret
        old = db.session.get(cls, provider_id)
        new.kind = old.kind  # kind is immutable after creation
        new.slug = (new.slug or "").strip() or cls._unique_slug(new.name, provider_id)
        cls._validate(new, provider_id, keeps_stored_secret=not clear_secret)
        if not new.secret and old.secret and not clear_secret:
            # The stored secret is kept only for the server it was saved for: a client secret or
            # bind password must not follow a changed issuer, endpoint or LDAP server unseen.
            submitted, stored = secret_destination(old.kind, new.config), secret_destination(old.kind, old.config)
            refuse_moved_secret(changed_destination(submitted, stored, SECRET_DESTINATION_KEYS), "secret")
        old.name = new.name
        old.slug = new.slug
        old.enabled = new.enabled
        old.organization = new.organization
        old.default_roles = new.default_roles
        old.provisioning_mode = new.provisioning_mode
        old.allowed_domains = new.allowed_domains
        old.require_mfa = new.require_mfa
        old.config = new.config
        if new.secret:
            old.secret = new.secret
        elif clear_secret:
            old.secret = None
        old.updated_by = user_name
        old.updated_at = datetime.now(TZ)
        db.session.commit()
        if old.kind == "saml":
            # a changed metadata URL/cert or discovery setting must take effect now
            from auth.saml_federation import invalidate  # noqa: PLC0415 - avoid an import cycle at module load

            invalidate(provider_id)
        return old

    @classmethod
    def delete(cls, provider_id: int) -> None:
        """Delete an authentication provider (its identity links are removed too).

        Args:
            provider_id (int): Provider ID.
        """
        UserAuthIdentity.query.filter_by(auth_provider_id=provider_id).delete()
        record = db.session.get(cls, provider_id)
        db.session.delete(record)
        db.session.commit()
        from auth.saml_federation import invalidate  # noqa: PLC0415 - avoid an import cycle at module load

        invalidate(provider_id)


class AuthProviderRole(db.Model):
    """Association table between AuthProvider and its default Roles.

    Attributes:
        auth_provider_id (int): The ID of the authentication provider.
        role_id (int): The ID of the role.
    """

    auth_provider_id = db.Column(db.Integer, db.ForeignKey("auth_provider.id", ondelete="CASCADE"), primary_key=True)
    role_id = db.Column(db.Integer, db.ForeignKey("role.id", ondelete="CASCADE"), primary_key=True)


class IdentityIssuerMismatchError(Exception):
    """An identity link is bound to another identity provider than the one vouching now."""


class UserAuthIdentity(db.Model):
    """Link between a local user account and an identity at an authentication provider.

    One user can hold identities at many providers (and log in through any of
    them); one identity belongs to exactly one user.

    Attributes:
        id (int): Identity ID.
        user_id (int): The local user account.
        auth_provider_id (int): The authentication provider.
        external_username (str): Username at the provider (admin-enterable).
        external_id (str): Stable identifier at the provider (OIDC ``sub`` /
            LDAP DN), backfilled at first login.
        issuer (str): The SAML IdP entityID that vouched for the identity. A SAML
            provider in federation mode stands for many IdPs, and the link only
            ever works through the IdP it is bound to.
        created_at (datetime): When the link was created.
        last_login_at (datetime): Last successful login through this identity.
    """

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    auth_provider_id = db.Column(db.Integer, db.ForeignKey("auth_provider.id", ondelete="CASCADE"), nullable=False)
    external_username = db.Column(db.String(), nullable=False)
    external_id = db.Column(db.String(), nullable=True)
    issuer = db.Column(db.String(), nullable=True)
    created_at = db.Column(db.DateTime)
    last_login_at = db.Column(db.DateTime)

    __table_args__ = (
        db.UniqueConstraint("auth_provider_id", "external_username", name="uq_identity_provider_username"),
        db.Index(
            "uq_identity_provider_external",
            "auth_provider_id",
            "external_id",
            unique=True,
            postgresql_where=db.text("external_id IS NOT NULL"),
        ),
    )

    user = db.relationship("User", back_populates="auth_identities")
    provider = db.relationship("AuthProvider")

    def __init__(
        self,
        user_id: int | None,
        auth_provider_id: int,
        external_username: str,
        external_id: str | None = None,
        issuer: str | None = None,
    ) -> None:
        """Create a new identity link."""
        self.user_id = user_id
        self.auth_provider_id = auth_provider_id
        self.external_username = external_username
        self.external_id = external_id
        self.issuer = issuer
        self.created_at = datetime.now(TZ)

    @staticmethod
    def binds_issuer(provider: AuthProvider) -> bool:
        """Tell whether the provider's identity links are bound to the IdP that created them.

        Only a SAML provider in federation mode stands for more than one identity
        provider; every other provider has one issuer, chosen by the administrator.

        Args:
            provider (AuthProvider): The provider.

        Returns:
            bool: True for a SAML provider in federation mode.
        """
        from auth.saml_federation import is_federation_mode  # noqa: PLC0415 - avoid an import cycle at module load

        return provider.kind == "saml" and is_federation_mode(provider.config)

    @staticmethod
    def id_normalizer(provider: AuthProvider) -> Callable[[str], str] | None:
        """How the provider's external ids are brought to one spelling; None when they are taken as given.

        Only a directory names its entries in a way that can be written differently and mean the
        same (see :func:`auth.ldap_authenticator.normalize_dn`). An OIDC ``sub`` or a SAML
        identifier is an opaque value and is compared exactly.

        Args:
            provider (AuthProvider): The provider.

        Returns:
            Callable | None: The normalizing function for an LDAP provider.
        """
        if provider.kind != "ldap":
            return None
        from auth.ldap_authenticator import normalize_dn  # noqa: PLC0415 - avoid an import cycle at module load

        return normalize_dn

    @classmethod
    def find_by_external(
        cls,
        provider_id: int,
        external_id: str | None,
        external_username: str | None,
        issuer: str | None = None,
        *,
        bind_issuer: bool = False,
        scoped: bool = False,
        normalize_id: Callable[[str], str] | None = None,
    ) -> UserAuthIdentity | None:
        """Find the identity matching an externally authenticated subject.

        Matches by (provider, external_id) first; falls back to
        (provider, external_username) only when the stored identity has no
        conflicting external_id, in which case the external_id is backfilled.

        With ``bind_issuer`` (see :meth:`binds_issuer`) a match is only accepted
        from the IdP the link is bound to. A link from before issuers were recorded
        (or entered by an administrator) has none yet: it is bound by the first
        login whose *scoped* username - already checked against the IdP's
        federation scopes - equals its external_username, and refused otherwise.
        Without ``bind_issuer`` the issuer is only recorded.

        With ``normalize_id`` (see :meth:`id_normalizer`) the external id is matched in
        its one spelling, and so is an id that was stored before ids were normalized:
        such a link keeps matching, and its id is rewritten in that spelling.

        Args:
            provider_id (int): The authentication provider ID.
            external_id (str): Stable subject identifier from the provider.
            external_username (str): Username reported by the provider.
            issuer (str): The IdP that vouched for the subject.
            bind_issuer (bool): Refuse a link bound to another issuer.
            scoped (bool): ``external_username`` passed the issuer's scope check.
            normalize_id (Callable): Brings an external id of this provider to one spelling.

        Returns:
            UserAuthIdentity: The matching identity or None.

        Raises:
            IdentityIssuerMismatchError: When the matching link belongs to another IdP.
                It is never a "no match": provisioning must not run either.
        """
        if external_id and normalize_id:
            external_id = normalize_id(external_id)
        identity = cls._match(provider_id, external_id, external_username, normalize_id)
        if identity is None:
            return None
        if bind_issuer and not cls._issuer_accepted(identity, issuer, external_username, scoped=scoped):
            msg = f"identity link {identity.id} is bound to '{identity.issuer}', not to '{issuer}'"
            raise IdentityIssuerMismatchError(msg)
        changed = False
        if external_id and not identity.external_id:
            identity.external_id = external_id
            changed = True
        elif normalize_id and external_id and identity.external_id != external_id:
            # Matched in another spelling: stored before ids were normalized. No other link of
            # the provider holds the id in this spelling, or it would have been the match.
            identity.external_id = external_id
            changed = True
        if issuer and identity.issuer != issuer:
            # bound: only ever a backfill of a link without an issuer
            identity.issuer = issuer
            changed = True
        if changed:
            db.session.commit()
        return identity

    @classmethod
    def _match(
        cls,
        provider_id: int,
        external_id: str | None,
        external_username: str | None,
        normalize_id: Callable[[str], str] | None = None,
    ) -> UserAuthIdentity | None:
        """The link matching the subject by external_id, else by a username without a conflicting id."""
        if external_id:
            identity = cls.query.filter_by(auth_provider_id=provider_id, external_id=external_id).first()
            if identity is None and normalize_id:
                identity = cls._match_other_spelling(provider_id, external_id, normalize_id)
            if identity:
                return identity
        if external_username:
            identity = cls.query.filter_by(auth_provider_id=provider_id, external_username=external_username).first()
            if identity and (not identity.external_id or identity.external_id == external_id):
                return identity
        return None

    @classmethod
    def _match_other_spelling(cls, provider_id: int, external_id: str, normalize_id: Callable[[str], str]) -> UserAuthIdentity | None:
        """The provider's link whose stored id is another spelling of ``external_id``.

        Ids were stored as the login form or the server spelled them; such a link must keep
        working once ids are normalized. Where that old behaviour gave one directory entry
        several accounts - one for each spelling of the name typed at the form - the entry is
        the oldest link's from now on, and the others are named in the log for an
        administrator to look at.

        Args:
            provider_id (int): The authentication provider ID.
            external_id (str): The normalized external id of the subject.
            normalize_id (Callable): Brings an external id of this provider to one spelling.

        Returns:
            UserAuthIdentity: The link, or None when no stored id is a spelling of this one.
        """
        links = sorted(
            (
                link
                for link in cls.query.filter_by(auth_provider_id=provider_id).all()
                if link.external_id and normalize_id(link.external_id) == external_id
            ),
            key=lambda link: link.id,
        )
        if len(links) > 1:
            others = ", ".join(str(link.id) for link in links[1:])
            logger.warning(
                f"Identity links {others} of login method {provider_id} name the same entry as link {links[0].id} ('{external_id}'); "
                f"the entry now signs in through link {links[0].id} only",
            )
        return links[0] if links else None

    @staticmethod
    def _issuer_accepted(identity: UserAuthIdentity, issuer: str | None, external_username: str | None, *, scoped: bool) -> bool:
        """Tell whether ``issuer`` may log in through a link of a provider that binds issuers."""
        if identity.issuer:
            return identity.issuer == issuer
        return bool(issuer and scoped and external_username and identity.external_username == external_username)

    @classmethod
    def count_for_provider(cls, provider_id: int) -> int:
        """Count identity links of a provider (for GUI delete warnings).

        Args:
            provider_id (int): Provider ID.
        """
        return cls.query.filter_by(auth_provider_id=provider_id).count()

    def touch_login(self) -> None:
        """Record a successful login through this identity."""
        self.last_login_at = datetime.now(TZ)
        db.session.commit()
