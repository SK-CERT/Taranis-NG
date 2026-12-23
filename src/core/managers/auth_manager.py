"""This module contains the authentication manager."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Any

    import Flask
    from auth.base_authenticator import ExternalIdentity
    from shared.time_manager import SchedulerManager

import hmac
import os
import random
import time
import uuid
from datetime import datetime, timedelta
from enum import Enum, auto
from functools import wraps
from http import HTTPStatus

import jwt
from auth.base_authenticator import CREDENTIAL_CLAIM, SESSION_EXPIRED, SESSION_ID_CLAIM, BaseAuthenticator, session_credential
from auth.ldap_authenticator import LDAPAuthenticator
from auth.oauth2_authenticator import OAuth2Authenticator
from auth.password_authenticator import PasswordAuthenticator
from auth.saml_authenticator import SamlAuthenticator
from config import Config
from flask import g, has_request_context, request
from flask_jwt_extended import JWTManager, get_jwt, get_jwt_identity, verify_jwt_in_request
from flask_jwt_extended.exceptions import JWTExtendedException, RevokedTokenError, UserClaimsVerificationError
from jwt.exceptions import InvalidTokenError
from managers import ip_allowlist, log_manager, login_throttle, notification_manager, totp_manager, webauthn_manager
from managers.db_manager import db
from model.apikey import ApiKey
from model.auth_provider import FORM_KINDS, OAUTH_KINDS, AuthProvider, IdentityIssuerMismatchError, UserAuthIdentity
from model.bots_node import BotsNode
from model.collectors_node import CollectorsNode
from model.news_item import NewsItem
from model.osint_source import OSINTSourceGroup
from model.permission import Permission
from model.product_preset import ProductPreset
from model.public_web_node import PublicWebNode
from model.publishers_node import PublishersNode
from model.remote import RemoteAccess
from model.report_item import ReportItem
from model.security_settings import SecuritySettings
from model.token_blacklist import TokenBlacklist
from model.user import User
from shared.common import TZ

SCOPED_TOKEN_MINUTES = 5
API_KEY_SCHEME = "ApiKey"
OAUTH_STATE_MINUTES = 10
AUTH_GENERATION_CLAIM = "auth_generation"


def _auth_generation_is_current(_jwt_header: dict, jwt_payload: dict) -> bool:
    """Accept only tokens carrying the current positive integer generation."""
    claimed_generation = jwt_payload.get(AUTH_GENERATION_CLAIM)
    if type(claimed_generation) is not int or claimed_generation < 1:  # bool is intentionally invalid
        return False
    try:
        return claimed_generation == SecuritySettings.get_auth_generation()
    except Exception as ex:
        log_manager.store_auth_error_activity("Authentication generation could not be verified", ex)
        return False


SESSION_INVALID = ({"error": "Authentication token is no longer valid", "code": "SESSION_INVALID"}, HTTPStatus.UNAUTHORIZED)


def _auth_generation_rejected(_jwt_header: dict, _jwt_payload: dict) -> tuple[dict, HTTPStatus]:
    """Return the uniform response for a token that no longer holds (generation, credential, logout).

    ``SESSION_INVALID`` tells the GUI to end the session and show the login page, rather than sit
    in a page where every call fails.
    """
    return SESSION_INVALID


def _credential_is_current(jwt_payload: dict) -> bool:
    """Whether a token was issued for the account's present username and password.

    A token issued before the claim existed has none, and is refused: the next login issues one.
    """
    claimed = jwt_payload.get(CREDENTIAL_CLAIM)
    if not isinstance(claimed, str) or not claimed:
        return False
    try:
        user = User.find(jwt_payload.get("sub"))
    except Exception as ex:
        log_manager.store_auth_error_activity("Session credential could not be verified", ex)
        return False
    return user is not None and hmac.compare_digest(claimed, session_credential(user))


def _session_id(jwt_payload: dict) -> str | None:
    """The sign-in a token belongs to; None for a token without one (issued before the claim).

    Such a token is refused like one without a credential: its logout could not end the sign-in.
    """
    session_id = jwt_payload.get(SESSION_ID_CLAIM)
    return session_id if isinstance(session_id, str) and session_id else None


def _session_token_valid(jwt_header: dict, jwt_payload: dict) -> bool:
    """Whether a token still opens its session: a session id, current generation, current credential."""
    if _session_id(jwt_payload) is None:
        return False
    return _auth_generation_is_current(jwt_header, jwt_payload) and _credential_is_current(jwt_payload)


def _token_revoked(_jwt_header: dict, jwt_payload: dict) -> bool:
    """Whether a token, or the sign-in it belongs to, was logged out; a lookup that fails counts as revoked.

    Logging out blacklisted only the jti it was called with: a token refreshed from the same
    sign-in - a thief's, another tab's - stayed valid until the session's maximum length.
    """
    try:
        return TokenBlacklist.is_blacklisted(jwt_payload.get("jti"), _session_id(jwt_payload))
    except Exception as ex:
        log_manager.store_auth_error_activity("Token revocation could not be checked", ex)
        return True


def _configure_auth_generation_verification(jwt_manager: JWTManager) -> None:
    """Install the central JWT callbacks on Flask-JWT-Extended: generation and revocation.

    Revocation is checked here, for every endpoint that verifies a JWT, and no longer by hand in
    two decorators: the endpoints with a bare ``@jwt_required()`` (TOTP and passkey enrollment
    among them) accepted a token after its logout.
    """
    jwt_manager.token_verification_loader(_session_token_valid)
    jwt_manager.token_verification_failed_loader(_auth_generation_rejected)
    jwt_manager.token_in_blocklist_loader(_token_revoked)
    jwt_manager.revoked_token_loader(_auth_generation_rejected)


def cleanup_token_blacklist(app: Flask) -> None:
    """Clean up the token blacklist by deleting tokens older than one day.

    A day outlasts every token an entry stands for, a whole sign-in's too: once its session id is
    blacklisted no token of it passes verification, so none can be refreshed, and the last one
    issued expires within a token's lifetime (``JWT_ACCESS_TOKEN_EXPIRES``, four hours) of the
    logout - however long ``session_max_hours`` would have let the session run.

    Args:
        app: The Flask application object.
    """
    with app.app_context():
        TokenBlacklist.delete_older(datetime.now(TZ) - timedelta(days=1))


def initialize(app: Flask) -> None:
    """Initialize the authentication manager.

    Login methods are configured as database auth providers; see ``AuthProvider``.

    Args:
        app: The Flask application object.
    """
    jwt_manager = JWTManager(app)
    _configure_auth_generation_verification(jwt_manager)

    # The environment-selected authenticators (Keycloak, OpenID, LDAP) were removed.
    # Say so loudly: a deployment still configured that way would otherwise just
    # see the local login form and have no idea why its directory stopped working.
    legacy_authenticator = (os.getenv("TARANIS_NG_AUTHENTICATOR") or "").strip().lower()
    if legacy_authenticator not in ("", "password"):
        log_manager.logger.warning(
            f"TARANIS_NG_AUTHENTICATOR={legacy_authenticator} is no longer supported and is ignored; "
            "configure login methods in Access Management > Login methods",
        )


def schedule(manager: SchedulerManager, app: Flask) -> None:
    """Schedule token blacklist cleanup.

    Args:
        manager: time manager class.
        app: The Flask application instance.
    """
    manager.schedule_job_every_day("00:00", cleanup_token_blacklist, "Token blacklist cleanup", app)


def get_required_credentials() -> list:
    """Get the required credentials.

    Returns:
        The credential fields accepted by the login form.
    """
    return ["username", "password", "provider_id"]


def authenticate(credentials: dict) -> tuple[dict, HTTPStatus]:
    """Authenticate the user using the provided credentials.

    Args:
        credentials: The user's credentials.

    Returns:
        The result of the authentication process.
    """
    return authenticate_with_provider((credentials or {}).get("provider_id"), credentials)


def refresh(user: User, auth_time: object, session_id: object) -> tuple[dict, HTTPStatus]:
    """Refresh the authentication token for the given user, within the session's maximum length.

    Args:
        user: The user object for which the authentication token needs to be refreshed.
        auth_time: The sign-in time the current token carries; a token without one (issued
            before sessions had a maximum length) is not refreshed.
        session_id: The session id the current token carries; the new token keeps it, so the
            sign-in's logout ends it too.

    Returns:
        The refreshed authentication token, SESSION_EXPIRED or SESSION_INVALID.
    """
    if isinstance(auth_time, bool) or not isinstance(auth_time, int):
        return SESSION_EXPIRED
    if not isinstance(session_id, str) or not session_id:
        return SESSION_INVALID
    return BaseAuthenticator.generate_jwt(user, record_login=False, auth_time=auth_time, session_id=session_id)


def logout(jwt_id: str, session_id: str | None = None) -> None:
    """Logout the user.

    This function logs out the user by blacklisting their token and the sign-in it belongs to:
    the sign-in's other tokens (earlier or refreshed ones, another tab's) end with it.

    Args:
        jwt_id (str): The authentication token of the user.
        session_id (str | None): The token's session id.

    Returns:
        None: This function does not return any value.
    """
    if jwt_id is not None or session_id:
        BaseAuthenticator.logout(jwt_id, session_id)


def get_login_methods() -> dict:
    """List the enabled login methods for the (anonymous) login page.

    Returns:
        dict: Items with id, name, kind, form (credentials form applies) and
              login_url (redirect-based kinds only), plus passkey_enabled and
              passkey_login_enabled - passkeys are a site-wide capability, not a
              provider. The login page needs both: the first says the feature
              exists, the second whether a passkey may start a login at all. No
              configuration or secrets are exposed.
    """
    items = []
    for provider in AuthProvider.get_enabled():
        if provider.kind in OAUTH_KINDS:
            login_url = f"/api/v1/auth/oauth/{provider.slug}/login"
        elif provider.kind == "saml":
            login_url = f"/api/v1/auth/saml/{provider.slug}/login"
        else:
            login_url = None
        items.append(
            {
                "id": provider.id,
                "name": provider.name,
                "kind": provider.kind,
                "form": provider.kind in FORM_KINDS,
                "login_url": login_url,
            },
        )
    return {
        "items": items,
        "passkey_enabled": webauthn_manager.passkeys_enabled(),
        "passkey_login_enabled": webauthn_manager.passkey_first_factor_enabled(),
    }


def make_scoped_token(username: str, scope: str, expires_minutes: int = SCOPED_TOKEN_MINUTES, **claims: object) -> str:
    """Mint a short-lived single-purpose token (MFA step, TOTP enrollment, OAuth state).

    These tokens carry a ``scope`` claim and no flask-jwt ``type`` claim, so they
    can never be used as API access tokens.

    Args:
        username (str): Subject username.
        scope (str): Purpose of the token (e.g. "mfa", "mfa_enroll", "oauth_state").
        expires_minutes (int): Token lifetime.
        **claims: Additional claims to embed.

    Returns:
        str: The encoded token.
    """
    payload = {
        "sub": username,
        "scope": scope,
        "jti": str(uuid.uuid4()),
        "exp": datetime.now(TZ) + timedelta(minutes=expires_minutes),
        **claims,
    }
    return jwt.encode(payload, Config.JWT_SECRET_KEY, algorithm="HS256")


def decode_scoped_token(token: str, scope: str) -> dict | None:
    """Decode and validate a single-purpose token.

    Args:
        token (str): The encoded token.
        scope (str): The required scope.

    Returns:
        dict: The token payload, or None when invalid/expired/wrong scope.
    """
    if not token:
        return None
    try:
        payload = jwt.decode(token, Config.JWT_SECRET_KEY, algorithms=["HS256"])
    except Exception as ex:
        log_manager.store_auth_error_activity(f"Invalid scoped token: {ex!s}")
        return None
    if payload.get("scope") != scope:
        log_manager.store_auth_error_activity(f"Scoped token used with wrong scope: expected {scope}")
        return None
    return payload


def _mfa_method_offered(payload: dict, method: str) -> bool:
    """Whether the MFA step a scoped token carries may be completed with ``method``.

    A token from before the step named its methods carries none, and is refused: it lives five
    minutes, after which the person signs in again.
    """
    methods = payload.get("methods")
    return isinstance(methods, list) and method in methods


def _mfa_method_refused() -> tuple[dict, HTTPStatus]:
    """Refuse a second factor the MFA step did not offer."""
    return BaseAuthenticator.generate_error_code("This sign-in cannot be completed with that method", "MFA_METHOD_NOT_OFFERED")


def _mfa_session_expired() -> tuple[dict, HTTPStatus]:
    """Refuse a second-factor step whose scoped token no longer resolves to a user.

    Kept distinct from a plain authentication failure: the first factor did
    succeed, the short-lived token carrying that fact has simply run out (or was
    tampered with). Without a code the GUI can only fall back to its generic
    "username or password is incorrect", which is nonsense on a screen that asks
    for neither and leaves the person stranded mid-login instead of starting over.

    Returns:
        tuple: A 401 carrying the MFA_TOKEN_INVALID code.
    """
    return {"error": "Your sign-in session has expired", "code": "MFA_TOKEN_INVALID"}, HTTPStatus.UNAUTHORIZED


def mfa_required(provider: AuthProvider | None, user: User) -> bool:
    """Tell whether this user must hold a second factor.

    Four levels can demand it and they are OR-ed - the site, the user's
    organization, the login method, and the user themselves. Enforcement is the
    strictest of them: a level that requires MFA cannot be relaxed by another
    that does not.

    Args:
        provider (AuthProvider): The provider used for the first factor, or None
            for a passkey sign-in, which uses no provider at all.
        user (User): The authenticated user.

    Returns:
        bool: Whether a second factor is mandatory for this user.
    """
    if provider is not None:
        method_requires = provider.require_mfa
    else:
        # A passkey sign-in has no provider of its own - passkeys are credentials
        # owned by users. Take the strictest of the providers the account can log
        # in through, so choosing a passkey cannot walk around a requirement set
        # on the user's own login methods.
        method_requires = any(
            identity.provider.require_mfa for identity in user.auth_identities if identity.provider and identity.provider.enabled
        )
    return bool(
        SecuritySettings.mfa_required()
        or any(organization.require_mfa for organization in user.organizations)
        or method_requires
        or user.require_mfa,
    )


def _mfa_gate(provider: AuthProvider | None, user: User, *, passkey_used: bool = False) -> tuple[dict, HTTPStatus] | None:
    """Decide whether a login must complete a second factor.

    Triggered when any level requires MFA (see :func:`mfa_required`) or the user
    has a usable factor enrolled - one they enrolled themselves is always asked
    for, even where nothing requires it.

    A passkey only counts when passkeys are accepted as a second factor
    site-wide; with that switch off, TOTP is the only way to satisfy the step,
    and a user who owns nothing but passkeys is walked through TOTP enrollment.

    Args:
        provider (AuthProvider): The provider used for the first factor, or None
            for a passkey sign-in.
        user (User): The authenticated user.
        passkey_used (bool): Whether a passkey was the first factor.

    Returns:
        tuple | None: The MFA challenge response, or None when no MFA applies.
    """
    totp_enrolled = bool(user.totp_secret)
    # A passkey that has just been the first factor cannot also be the second
    # one: another credential from the same authenticator proves nothing new, so
    # TOTP is the only second factor a passkey sign-in can be completed with.
    passkey_accepted = webauthn_manager.passkey_second_factor_enabled() and not passkey_used
    has_passkeys = len(user.webauthn_credentials) > 0 and passkey_accepted
    if not (mfa_required(provider, user) or totp_enrolled or has_passkeys):
        return None
    if totp_enrolled or has_passkeys:
        methods = [method for method, enrolled in (("totp", totp_enrolled), ("passkey", has_passkeys)) if enrolled]
        return BaseAuthenticator.generate_error_code(
            "Additional authentication required",
            "MFA_REQUIRED",
            methods=methods,
            # The step token says which factors it may be completed with: after a passkey
            # sign-in only TOTP is offered, and the passkey endpoints used to accept the same
            # token anyway - the passkey that started the login counted as its second factor too.
            mfa_token=make_scoped_token(user.username, "mfa", methods=methods),
        )
    # Nothing enrolled yet: offer every factor this installation accepts, so a user
    # forced to set one up is not pushed into an authenticator app when a passkey
    # would do.
    enrollable = ["totp", "passkey"] if passkey_accepted else ["totp"]
    return BaseAuthenticator.generate_error_code(
        "Two-factor authentication enrollment is required",
        "MFA_ENROLLMENT_REQUIRED",
        methods=enrollable,
        # as with the MFA step: the enrollment may only be finished with a factor it offered
        enroll_token=make_scoped_token(user.username, "mfa_enroll", methods=enrollable),
    )


def _finalize_login(provider: AuthProvider | None, user: User, *, passkey_used: bool = False) -> tuple[dict, HTTPStatus]:
    """Run the status gate, then the MFA gate, then issue the JWT.

    The MFA gate applies to every provider kind, and to a passkey sign-in as
    well. A factor the user enrolled is theirs, not the provider's: skipping it
    for redirect logins would leave the external path weaker than the local one,
    and an attacker holding the account at the identity provider could then
    bypass the second factor by choosing it. The same reasoning makes a passkey
    sign-in a *first* factor like any other rather than a way past the step.

    Args:
        provider (AuthProvider): The provider the user authenticated against, or
            None for a passkey sign-in.
        user (User): The authenticated user.
        passkey_used (bool): Whether a passkey was the first factor.

    Returns:
        tuple: The login response.
    """
    status_error = BaseAuthenticator.check_user_status(user)
    if status_error:
        return status_error
    mfa_challenge = _mfa_gate(provider, user, passkey_used=passkey_used)
    if mfa_challenge:
        return mfa_challenge
    return BaseAuthenticator.generate_jwt(user)


# The responses with which a sign-in moves on from its first step to its second.
_SECOND_STEP_CODES = frozenset({"MFA_REQUIRED", "MFA_ENROLLMENT_REQUIRED"})


def _first_step_passed(response: tuple[dict, HTTPStatus], username: str, namespace: str) -> tuple[dict, HTTPStatus]:
    """Forget the failed attempts at the form once a sign-in got past it - only its own.

    Past it means a session token, or the second step. The wrong codes of the second step are
    counted apart (``login_throttle.MFA``) and a right password does not touch them: on one
    counter, whoever knew the password could alternate a sign-in and four wrong codes for ever,
    and so try every code. A right password of an account that may not sign in (disabled,
    awaiting approval, not linked) clears nothing.

    Args:
        response (tuple): The response of the sign-in so far.
        username (str): The name the first step counted its failures under.
        namespace (str): The namespace of that counter (see ``login_throttle.directory_login``).

    Returns:
        tuple: ``response``, unchanged.
    """
    body, status = response
    if (status == HTTPStatus.OK and "access_token" in body) or body.get("code") in _SECOND_STEP_CODES:
        login_throttle.register_success(username, namespace=namespace)
    return response


def _second_step_passed(response: tuple[dict, HTTPStatus], username: str) -> tuple[dict, HTTPStatus]:
    """Forget the wrong codes and passkeys of an account's second step once it issued the session token.

    Only those: the failures at the password form are another counter, which anyone can raise
    and only a right password clears.

    Args:
        response (tuple): The response that may carry the session token.
        username (str): The account that completed its second step.

    Returns:
        tuple: ``response``, unchanged.
    """
    body, status = response
    if status == HTTPStatus.OK and "access_token" in body:
        login_throttle.register_success(username, namespace=login_throttle.MFA)
    return response


def provision_and_issue_jwt(provider: AuthProvider, identity: ExternalIdentity) -> tuple[dict, HTTPStatus]:
    """Resolve an externally authenticated identity to a local user and issue the JWT.

    Matching order: existing identity link (by external id, then external
    username) -> otherwise provisioning per the provider's mode: "manual"
    rejects unlinked identities, "approval"/"automatic" auto-create the user
    (pending/active) when the optional domain filter passes and the username
    is free.

    Nothing is left behind when this fails: a login that errors out anywhere
    after the account is written rolls the transaction back, so a provider that
    is misconfigured today cannot block the same person from being provisioned
    once it is fixed.

    Args:
        provider (AuthProvider): The provider the subject authenticated against.
        identity (ExternalIdentity): The externally authenticated identity.

    Returns:
        tuple: The login response.
    """
    try:
        return _provision_and_issue_jwt(provider, identity)
    except IdentityIssuerMismatchError as ex:
        # a concurrent login through another IdP of the federation won the race for this identity
        db.session.rollback()
        return _identity_of_another_idp(provider, identity, ex)
    except Exception as ex:
        db.session.rollback()
        log_manager.store_auth_error_activity(f"Provisioning of '{identity.username}' via provider '{provider.name}' failed", ex)
        return BaseAuthenticator.generate_error()


def _is_orphaned_account(user: User) -> bool:
    """Tell whether an account holds no credential that could ever log into it.

    An orphan is left behind when the provider that created it is deleted (which
    removes its identity links) or when a user's identities are cleared: the row
    survives with no way in, and the username collision check then refuses to
    provision the same person ever again. Linking such an account to the provider
    takes it away from nobody, which is what makes the adoption safe.

    Every credential that alone grants entry counts, not just the password: a
    passkey is a passwordless login on its own, so an account holding one belongs
    to somebody and must still be reported as a collision. TOTP is deliberately
    not counted - it is only ever a second factor.

    A disabled account is never an orphan, whatever it holds: an administrator
    switched it off, and adopting it would switch it back on (active under
    automatic provisioning, pending under approval) for whoever presents its
    username at the identity provider.

    Args:
        user (User): The existing account whose username the identity collides with.

    Returns:
        bool: True when nothing can log into the account and it may be adopted.
    """
    if user.status == "disabled":
        return False
    return not (user.password or user.auth_identities or user.webauthn_credentials)


def _identity_of_another_idp(provider: AuthProvider, identity: ExternalIdentity, error: Exception) -> tuple[dict, HTTPStatus]:
    """Refuse a login whose identity link is bound to another IdP of the federation.

    Args:
        provider (AuthProvider): The provider the subject authenticated against.
        identity (ExternalIdentity): The externally authenticated identity.
        error (Exception): The mismatch, with both issuers.

    Returns:
        tuple: The IDP_MISMATCH error response.
    """
    log_manager.store_auth_error_activity(
        f"Identity '{identity.username}' asserted by '{identity.issuer}' refused by provider '{provider.name}': {error}",
    )
    return BaseAuthenticator.generate_error_code(
        "This account signs in through another organization. Contact your administrator.",
        "IDP_MISMATCH",
    )


def _provision_and_issue_jwt(provider: AuthProvider, identity: ExternalIdentity) -> tuple[dict, HTTPStatus]:
    """Resolve the identity and issue the JWT (see :func:`provision_and_issue_jwt`).

    Args:
        provider (AuthProvider): The provider the subject authenticated against.
        identity (ExternalIdentity): The externally authenticated identity.

    Returns:
        tuple: The login response.
    """
    bind_issuer = UserAuthIdentity.binds_issuer(provider)
    try:
        identity_row = UserAuthIdentity.find_by_external(
            provider.id,
            identity.external_id,
            identity.username,
            identity.issuer,
            bind_issuer=bind_issuer,
            scoped=identity.scoped,
            # A directory entry's name can be spelled many ways; one spelling is one account.
            normalize_id=UserAuthIdentity.id_normalizer(provider),
        )
    except IdentityIssuerMismatchError as ex:
        return _identity_of_another_idp(provider, identity, ex)
    if identity_row:
        user = identity_row.user
        identity_row.touch_login()
        return _finalize_login(provider, user)

    if provider.provisioning_mode == "manual":
        log_manager.store_auth_error_activity(
            f"Unlinked identity '{identity.username}' rejected by provider '{provider.name}' (linked users only)",
        )
        return BaseAuthenticator.generate_error_code(
            "This identity is not linked to any account. Contact your administrator.",
            "ACCOUNT_NOT_LINKED",
        )

    allowed_domains = provider.get_allowed_domains()
    if allowed_domains:
        domain = identity.email.rsplit("@", 1)[1].lower() if identity.email and "@" in identity.email else None
        if not domain or domain not in allowed_domains:
            log_manager.store_auth_error_activity(f"Identity '{identity.username}' rejected by provider '{provider.name}' domain filter")
            return BaseAuthenticator.generate_error_code(
                "Your e-mail domain is not allowed to sign up. Contact your administrator.",
                "DOMAIN_NOT_ALLOWED",
            )

    existing = User.find(identity.username)
    if existing:
        # In a federation an unscoped username ("alice") may be asserted by any of
        # its IdPs, so it proves nothing about which account it belongs to.
        if not _is_orphaned_account(existing) or (bind_issuer and not identity.scoped):
            log_manager.store_auth_error_activity(
                f"Provisioning of '{identity.username}' via provider '{provider.name}' collides with an existing username",
            )
            return BaseAuthenticator.generate_error_code(
                "An account with this username already exists. Ask your administrator to link this identity to it.",
                "USERNAME_COLLISION",
            )
        user = User.adopt_external(
            provider,
            existing,
            identity.username,
            identity.name,
            identity.email,
            identity.external_id,
            issuer=identity.issuer,
        )
        log_manager.store_user_activity(
            user,
            "PROVISION",
            f"Orphaned account re-provisioned via auth provider '{provider.name}' with status '{user.status}'",
        )
        return _finalize_login(provider, user)

    user = User.provision_external(
        provider,
        identity.username,
        identity.name,
        identity.email,
        identity.external_id,
        issuer=identity.issuer,
    )
    log_manager.store_user_activity(user, "PROVISION", f"Auto-created via auth provider '{provider.name}' with status '{user.status}'")
    return _finalize_login(provider, user)


def authenticate_with_provider(provider_id: object, credentials: dict) -> tuple[dict, HTTPStatus]:
    """Authenticate form credentials against one selected database provider.

    Without a provider ID, legacy clients use local login only. Database LDAP
    providers require explicit selection so a local password is never fanned out
    to every configured directory.

    Args:
        provider_id: The chosen provider ID (may be None or a string).
        credentials (dict): username/password credentials.

    Returns:
        tuple: The login response.
    """
    credentials = credentials or {}
    username = credentials.get("username")
    password = credentials.get("password")
    if not username or not password:
        return BaseAuthenticator.generate_error()

    # The counter of this step: the name exactly as typed, which is how a local account is
    # found; a directory matches names loosely and has a counter of its own (see directory_login).
    throttle_name, throttle_namespace = username, login_throttle.LOGIN
    if provider_id:
        try:
            provider = AuthProvider.find(int(provider_id))
        except (TypeError, ValueError):
            provider = None
        providers = [provider] if provider and provider.enabled and provider.kind in FORM_KINDS else []
        if provider and providers and provider.kind == "ldap":
            throttle_name, throttle_namespace = login_throttle.directory_login(provider.id, username)
    else:
        providers = AuthProvider.get_enabled_by_kind(("local",))

    # Brute-force gate: a username with too many recent failures is refused
    # before any credential check runs (works across all gunicorn workers
    # through Redis). Anonymous POST /auth/login keeps rendering the page.
    if not login_throttle.check_lock(throttle_name, namespace=throttle_namespace):
        return BaseAuthenticator.generate_error()

    # The failures of this step are forgotten once the sign-in gets past it; its second step
    # counts its wrong codes on a counter of its own, which a right password does not clear.
    for provider in providers:
        if provider.kind == "local":
            user = PasswordAuthenticator.verify(credentials)
            if user:
                return _first_step_passed(_finalize_login(provider, user), throttle_name, throttle_namespace)
        elif provider.kind == "ldap":
            identity = LDAPAuthenticator(provider).verify(credentials)
            if identity:
                return _first_step_passed(provision_and_issue_jwt(provider, identity), throttle_name, throttle_namespace)

    login_throttle.register_failure(throttle_name, namespace=throttle_namespace)
    data = request.get_json(silent=True) or {}
    if data.get("password"):
        data["password"] = log_manager.sensitive_value(data["password"])
    log_manager.store_auth_error_activity(f"Authentication failed for user: {username}", request_data=data)
    time.sleep(random.uniform(1, 3))  # noqa: S311 - timing jitter, not cryptographic
    return BaseAuthenticator.generate_error()


def complete_mfa_totp(mfa_token: str, code: str) -> tuple[dict, HTTPStatus]:
    """Complete a login by verifying the TOTP code of the MFA step.

    Args:
        mfa_token (str): The scoped token from the MFA_REQUIRED response.
        code (str): The submitted TOTP code.

    Returns:
        tuple: The login response.
    """
    payload = decode_scoped_token(mfa_token, "mfa")
    user = User.find(payload["sub"]) if payload else None
    if not user:
        return _mfa_session_expired()
    if not _mfa_method_offered(payload, "totp"):
        return _mfa_method_refused()
    # The counter of the second step: only a passed first factor gets here, so a stranger who
    # knows the username cannot lock it from the password form.
    if not login_throttle.check_lock(user.username, namespace=login_throttle.MFA):
        return _mfa_session_expired()
    if not totp_manager.verify_code(user, code):
        login_throttle.register_failure(user.username, namespace=login_throttle.MFA)
        log_manager.store_auth_error_activity(f"Invalid TOTP code for user: {user.username}")
        time.sleep(random.uniform(1, 3))  # noqa: S311 - timing jitter, not cryptographic
        return BaseAuthenticator.generate_error_code("Invalid authentication code", "TOTP_INVALID")
    return _second_step_passed(BaseAuthenticator.generate_jwt(user), user.username)


def complete_totp_enrollment(enroll_token: str, code: str | None) -> tuple[dict, HTTPStatus]:
    """Handle forced TOTP enrollment during login.

    Without a code, starts the enrollment and returns the otpauth URI for the
    QR code; with a code, confirms the enrollment and issues the JWT.

    Args:
        enroll_token (str): The scoped token from the MFA_ENROLLMENT_REQUIRED response.
        code (str): The confirmation TOTP code (None to begin enrollment).

    Returns:
        tuple: The enrollment payload or the login response.
    """
    payload = decode_scoped_token(enroll_token, "mfa_enroll")
    user = User.find(payload["sub"]) if payload else None
    if not user:
        return _mfa_session_expired()
    if not _mfa_method_offered(payload, "totp"):
        return _mfa_method_refused()
    if not code:
        return {"otpauth_uri": totp_manager.begin_enrollment(user.username)}, HTTPStatus.OK
    # Not counted as a failure: the code is checked against the new secret this client was just
    # shown, not against anything it does not know.
    if not totp_manager.confirm_enrollment(user, code):
        return BaseAuthenticator.generate_error_code("Invalid authentication code", "TOTP_INVALID")
    notification_manager.notify_user(user, notification_manager.TOTP_ENABLED)
    return _second_step_passed(BaseAuthenticator.generate_jwt(user), user.username)


def complete_passkey_enrollment(enroll_token: str, challenge_id: str | None, credential: dict | None, name: str) -> tuple[dict, HTTPStatus]:
    """Handle forced enrollment during login when the user picks a passkey over TOTP.

    Without a credential, starts the registration ceremony and returns the WebAuthn
    creation options; with one, stores the passkey and issues the JWT - registering
    it *is* the second factor, so no further step is needed.

    The user is mid-login and holds no access token, which is why this is driven by
    the same scoped enrollment token as the TOTP path rather than by a session.

    Args:
        enroll_token (str): The scoped token from the MFA_ENROLLMENT_REQUIRED response.
        challenge_id (str): Handle from the begin step (None to begin).
        credential (dict): The authenticator's response (None to begin).
        name (str): User-facing label for the passkey.

    Returns:
        tuple: The creation options or the login response.
    """
    if not webauthn_manager.passkey_second_factor_enabled():
        return BaseAuthenticator.generate_error_code("Passkeys are not accepted as a second factor", "PASSKEY_NOT_ALLOWED")

    payload = decode_scoped_token(enroll_token, "mfa_enroll")
    user = User.find(payload["sub"]) if payload else None
    if not user:
        return _mfa_session_expired()
    # After a passkey sign-in only TOTP is offered: registering another passkey (perhaps on the
    # same authenticator) must not finish the step that passkey started.
    if not _mfa_method_offered(payload, "passkey"):
        return _mfa_method_refused()

    try:
        if not credential:
            return webauthn_manager.begin_registration(user), HTTPStatus.OK
        # the WebAuthn library raises its own exception types on a bad attestation
        record = webauthn_manager.finish_registration(user, challenge_id or "", credential, name or "Passkey")
    except Exception as ex:
        log_manager.store_auth_error_activity(f"Passkey enrollment failed for user: {user.username}", ex)
        return BaseAuthenticator.generate_error_code(f"Passkey registration failed: {ex}", "PASSKEY_INVALID")
    notification_manager.notify_user(user, notification_manager.PASSKEY_ADDED, **notification_manager.passkey_details(record))
    return _second_step_passed(BaseAuthenticator.generate_jwt(user), user.username)


def get_user_from_scoped_token(token: str, scope: str) -> User | None:
    """Resolve the user of a scoped token (for MFA passkey ceremonies).

    Args:
        token (str): The scoped token.
        scope (str): The required scope.

    Returns:
        User: The subject user, or None.
    """
    payload = decode_scoped_token(token, scope)
    return User.find(payload["sub"]) if payload else None


def begin_passkey_authentication(mfa_token: str | None) -> tuple[dict, HTTPStatus]:
    """Start a passkey ceremony for passwordless login or the MFA step.

    Each mode is refused when its own switch is off, so a client cannot reach a
    ceremony the site does not offer by calling the endpoint directly.

    Args:
        mfa_token (str): Scoped MFA token (second-factor mode); None for
            passwordless (discoverable credential) login.

    Returns:
        tuple: WebAuthn request options and challenge handle, or an error.
    """
    user = None
    if mfa_token:
        if not webauthn_manager.passkey_second_factor_enabled():
            return BaseAuthenticator.generate_error_code("Passkeys are not accepted as a second factor", "PASSKEY_NOT_ALLOWED")
        payload = decode_scoped_token(mfa_token, "mfa")
        user = User.find(payload["sub"]) if payload else None
        if not user:
            return _mfa_session_expired()
        if not _mfa_method_offered(payload, "passkey"):
            return _mfa_method_refused()
    elif not webauthn_manager.passkey_first_factor_enabled():
        return BaseAuthenticator.generate_error_code("Passkey sign-in is not available", "PASSKEY_LOGIN_DISABLED")
    try:
        return webauthn_manager.begin_authentication(user), HTTPStatus.OK
    except ValueError as ex:
        return {"error": str(ex)}, HTTPStatus.BAD_REQUEST


def complete_passkey_login(challenge_id: str, credential: dict) -> tuple[dict, HTTPStatus]:
    """Complete a passwordless passkey login.

    The passkey is the *first* factor here, so the login runs the same status and
    MFA gates as any other: where a second factor applies, it is asked for, and
    only TOTP can satisfy it.

    Args:
        challenge_id (str): Handle from begin_passkey_authentication.
        credential (dict): The authenticator's assertion.

    Returns:
        tuple: The login response.
    """
    if not webauthn_manager.passkey_first_factor_enabled():
        return BaseAuthenticator.generate_error_code("Passkey sign-in is not available", "PASSKEY_LOGIN_DISABLED")
    try:
        user = webauthn_manager.finish_authentication(challenge_id, credential)
    except ValueError as ex:
        return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
    if not user:
        return BaseAuthenticator.generate_error()
    return _finalize_login(None, user, passkey_used=True)


def complete_mfa_passkey(mfa_token: str, challenge_id: str, credential: dict) -> tuple[dict, HTTPStatus]:
    """Complete a login by verifying a passkey assertion as the second factor.

    Args:
        mfa_token (str): The scoped token from the MFA_REQUIRED response.
        challenge_id (str): Handle from begin_passkey_authentication.
        credential (dict): The authenticator's assertion.

    Returns:
        tuple: The login response.
    """
    if not webauthn_manager.passkey_second_factor_enabled():
        return BaseAuthenticator.generate_error_code("Passkeys are not accepted as a second factor", "PASSKEY_NOT_ALLOWED")
    payload = decode_scoped_token(mfa_token, "mfa")
    if not payload:
        return _mfa_session_expired()
    if not _mfa_method_offered(payload, "passkey"):
        return _mfa_method_refused()
    # The same counter as the TOTP step: a locked account finishes no MFA step, whichever factor.
    if not login_throttle.check_lock(payload["sub"], namespace=login_throttle.MFA):
        return _mfa_session_expired()
    try:
        owner = webauthn_manager.finish_authentication(challenge_id, credential)
    except ValueError as ex:  # the site's passkey settings, not the person's assertion
        return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
    if not owner or owner.username != payload["sub"]:
        login_throttle.register_failure(payload["sub"], namespace=login_throttle.MFA)
        return BaseAuthenticator.generate_error()
    return _second_step_passed(BaseAuthenticator.generate_jwt(owner), owner.username)


def get_oauth_authenticator(slug: str) -> OAuth2Authenticator | None:
    """Build the OAuth2/OIDC authenticator for an enabled oauth-kind provider.

    Args:
        slug (str): The provider slug (from the auth URL).

    Returns:
        OAuth2Authenticator: The authenticator, or None for unknown/disabled providers.
    """
    provider = AuthProvider.find_by_slug(slug)
    if not provider or not provider.enabled or provider.kind not in OAUTH_KINDS:
        return None
    return OAuth2Authenticator(provider)


def get_saml_authenticator(slug: str) -> SamlAuthenticator | None:
    """Build the SAML authenticator for an enabled saml-kind provider.

    Args:
        slug (str): The provider slug (from the auth URL).

    Returns:
        SamlAuthenticator: The authenticator, or None for unknown/disabled providers.
    """
    provider = AuthProvider.find_by_slug(slug)
    if not provider or not provider.enabled or provider.kind != "saml":
        return None
    return SamlAuthenticator(provider)


class ACLCheck(Enum):
    """Enumeration for ACL checks.

    This enumeration defines the different types of access control checks that can be performed.

    Attributes:
        OSINT_SOURCE_GROUP_ACCESS: Access check for OSINT source group.
        NEWS_ITEM_ACCESS: Access check for news item.
        NEWS_ITEM_MODIFY: Modify check for news item.
        REPORT_ITEM_ACCESS: Access check for report item.
        REPORT_ITEM_MODIFY: Modify check for report item.
        PRODUCT_PRESET_ACCESS: Access check for a product, by the ACL of its product preset.
        PRODUCT_PRESET_MODIFY: Modify check for a product, by the ACL of its product preset.
    """

    OSINT_SOURCE_GROUP_ACCESS = auto()
    NEWS_ITEM_ACCESS = auto()
    NEWS_ITEM_MODIFY = auto()
    REPORT_ITEM_ACCESS = auto()
    REPORT_ITEM_MODIFY = auto()
    PRODUCT_PRESET_ACCESS = auto()
    PRODUCT_PRESET_MODIFY = auto()


def check_acl(item_id: str, acl_check: str, user: User) -> bool:
    """Check the access control list (ACL) for the given item.

    This function determines whether the user has the necessary permissions to perform the specified ACL check on the item.

    Args:
        item_id (str): The ID of the item.
        acl_check (str): The type of ACL check to perform.
        user (str): The user performing the ACL check.

    Returns:
        bool: True if the user is allowed to perform the ACL check, False otherwise.
    """
    check_see = "SEE" in str(acl_check)
    check_access = "ACCESS" in str(acl_check)
    check_modify = "MODIFY" in str(acl_check)
    allowed = False
    item_type = "UNKNOWN"

    if acl_check == ACLCheck.OSINT_SOURCE_GROUP_ACCESS:
        item_type = "OSINT Source Group"
        allowed = OSINTSourceGroup.allowed_with_acl(item_id, user, check_see, check_access, check_modify)

    if acl_check in [ACLCheck.NEWS_ITEM_ACCESS, ACLCheck.NEWS_ITEM_MODIFY]:
        item_type = "News Item"
        allowed = NewsItem.allowed_with_acl(item_id, user, check_see, check_access, check_modify)

    if acl_check in [ACLCheck.REPORT_ITEM_ACCESS, ACLCheck.REPORT_ITEM_MODIFY]:
        item_type = "Report Item"
        allowed = ReportItem.allowed_with_acl(item_id, user, check_see, check_access, check_modify)

    if acl_check in [ACLCheck.PRODUCT_PRESET_ACCESS, ACLCheck.PRODUCT_PRESET_MODIFY]:
        item_type = "Product"
        allowed = ProductPreset.allowed_product_with_acl(item_id, user, check_see, check_access, check_modify)

    if not allowed:
        if check_access:
            log_manager.store_user_auth_error_activity(user, f"Unauthorized access attempt to {item_type}: {item_id}")
        else:
            log_manager.store_user_auth_error_activity(user, f"Unauthorized modification attempt to {item_type}: {item_id}")

    return allowed


def no_auth(fn):  # noqa: ANN001, ANN201
    """Allow access to the decorated function without authentication.

    Args:
        fn (function): The function to be decorated.

    Returns:
        function: The decorated function.
    """

    @wraps(fn)
    def wrapper(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        """Wrapper that permits unauthenticated access and logs the access.

        Args:
            *args: Positional arguments forwarded to the wrapped function.
            **kwargs: Keyword arguments forwarded to the wrapped function.

        Returns:
            Any: The result returned by the wrapped function.
        """
        log_manager.store_activity("API_ACCESS", None)
        return fn(*args, **kwargs)

    return wrapper


def get_id_name_by_acl(acl: ACLCheck) -> str:
    """Get the ID name based on the ACL.

    This function takes an ACL object and returns the corresponding ID name based on the ACL's name.

    Args:
        acl: The ACL object.

    Returns:
        The ID name corresponding to the ACL's name.
    """
    if "NEWS_ITEM" in acl.name:
        return "item_id"
    if "REPORT_ITEM" in acl.name:
        return "report_item_id"
    if "OSINT_SOURCE_GROUP" in acl.name:
        return "group_id"
    if "PRODUCT" in acl.name:
        return "product_id"
    return None


def _find_active_user(identity: str) -> User | None:
    """Find a user by username and require an active account.

    Central status enforcement: pending/disabled users are rejected here, so
    disabling a user also invalidates their existing sessions.

    Args:
        identity (str): The username from the token.

    Returns:
        User: The active user, or None.
    """
    user = User.find(identity)
    if not user:
        log_manager.store_auth_error_activity(f"Unknown identity: {identity}")
        return None
    if user.status != "active":
        # Expected policy rejection: a previously-issued token for an account
        # that was later disabled (or is still pending approval) being refused.
        # This fires on every authenticated call with the stale token, so it is
        # logged as a warning rather than an error.
        log_manager.store_auth_warning_activity(f"Access of non-active user blocked: {identity}")
        return None
    return user


def uses_api_key() -> bool:
    """Tell whether the request authenticates with the ``ApiKey`` scheme (case-sensitive)."""
    return has_request_context() and request.headers.get("Authorization", "").startswith(API_KEY_SCHEME + " ")


def get_api_key_record() -> ApiKey | None:
    """Return the user API key that authenticated this request, once one has."""
    return g.get("api_key")


def get_user_from_api_key() -> User | None:
    """Try to authenticate the user by a user API key (``Authorization: ApiKey <key>``).

    The key must be enabled and unexpired, its owner active, and the client address (the one
    ProxyFix trusts, never the client's own ``X-Forwarded-For``) in the site-wide allowlist and
    in the key's own, wherever one is set. The accepted key is kept in ``flask.g`` for the
    permission check and the activity log, and its use is recorded.

    Returns:
        user (User object or None): The key's owner, or None when the request carries no usable key.
    """
    try:
        if not uses_api_key():
            return None
        record = g.get("api_key")
        if record is not None:  # already checked during this request
            return record.user
        record = ApiKey.find_by_key(get_api_key())
        if not record:
            return None
        ip = ip_allowlist.client_ip()
        refusal = record.refusal(ip, SecuritySettings.get_api_key_policy()["allowed_ips"])
        if refusal:
            # An expected policy rejection, like a disabled user's key below: a warning, and
            # the only entry for it (see auth_required).
            log_manager.store_auth_warning_activity(f"API key '{record.name}' of user id {record.user_id} refused: {refusal}")
            g.api_key_refused = True
            return None
        user = record.user
        if not user:
            return None
        if user.status != "active":
            # Expected policy rejection: an API key for an account that was
            # disabled (or is still pending approval) being refused. See the
            # matching note in _find_active_user for why this is a warning.
            log_manager.store_auth_warning_activity(f"API key access of non-active user blocked: {user.username}")
            g.api_key_refused = True
            return None
        g.api_key = record
        record.touch(ip)
        return record.user

    except Exception as ex:
        log_manager.store_auth_error_activity("API key check presence error", ex)
        return None


def get_perm_from_user(user: User) -> set:
    """Get user permissions.

    Args:
        user: User object representing the user.

    Returns:
        Set of user's permissions (as permission IDs) or None if an error occurs.
    """
    try:
        all_users_perms = set()
        for perm in user.permissions:
            all_users_perms.add(perm.id)
        for role in user.roles:
            role_perms = {perm.id for perm in role.permissions}
            all_users_perms = all_users_perms.union(role_perms)
        return all_users_perms
    except Exception as ex:
        log_manager.store_auth_error_activity("Get permission from user error", ex)
        return None


def get_user_from_jwt_token() -> User | None:
    """Try to authenticate the user by API key.

    This function verifies the JWT token in the request and retrieves the user object associated with the token's identity.

    Returns:
        user (User object or None): The authenticated user object if successful, otherwise None.
    """
    try:
        verify_jwt_in_request()
    # PyJWT's own errors (an expired, malformed or foreign-signed token) are not flask-jwt-extended's
    # and escaped auth_required as a 500. They answer a plain 401 now, as from jwt_token_required:
    # not SESSION_INVALID, since an expired token is no sign of a session ended on the server.
    except (JWTExtendedException, InvalidTokenError) as ex:
        if isinstance(ex, (UserClaimsVerificationError, RevokedTokenError)) and has_request_context():
            g.session_invalid = True
        log_manager.store_auth_error_activity("Missing or malformed JWT", ex)
        return None

    # does it encode an identity?
    identity = get_jwt_identity()
    if not identity:
        log_manager.store_auth_error_activity(f"Missing identity in JWT: {get_jwt()}")
        return None

    return _find_active_user(identity)


def auth_required(
    required_permissions: str | list,
    *acl_args: ACLCheck,
    allow_api_key: bool = True,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Check if the user has the required permissions and ACL access.

    A request with ``Authorization: ApiKey <key>`` is authenticated by that user API key only;
    any other request by its JWT. A key acts with its effective permissions (see
    :meth:`model.apikey.ApiKey.effective_permissions`).

    Args:
        required_permissions (str or list): The required permissions for the user.
        *acl_args: Variable number of arguments representing the ACLs to check.
        allow_api_key (bool): False refuses API keys, for endpoints only a signed-in person may
            use - managing API keys, so that a key can never mint or widen keys.

    Returns:
        The decorated function.
    """

    def auth_required_wrap(fn):  # noqa: ANN001, ANN202
        @wraps(fn)
        def wrapper(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
            """Wrapper for checking permmisions.

            Args:
                *args: Positional arguments forwarded to the wrapped function.
                **kwargs: Keyword arguments forwarded to the wrapped function.

            Returns:
                Any: The result returned by the wrapped function.
            """
            error = ({"error": "not authorized"}, HTTPStatus.UNAUTHORIZED)

            required_permissions_set = set(required_permissions) if isinstance(required_permissions, list) else {required_permissions}

            # obtain the identity and current permissions of that identity
            activity_detail = ""
            if uses_api_key():
                # An API key request is never also tried as a JWT: that only logged a bogus
                # "Missing JWT" error for every call made with a key.
                if not allow_api_key:
                    log_manager.store_auth_warning_activity("API key refused: this endpoint needs a signed-in user")
                    return error
                user = get_user_from_api_key()
                if not user:
                    if not g.get("api_key_refused"):  # a refused key has its warning already
                        log_manager.store_auth_error_activity("Unauthorized API call access (invalid API key)")
                    return error
                api_key = get_api_key_record()
                active_permissions_set = api_key.effective_permissions(get_perm_from_user(user))
                activity_detail = f"API key: {api_key.name}"

            else:
                user = get_user_from_jwt_token()
                if not user:
                    log_manager.store_auth_error_activity("Unauthorized API call access (invalid user)")
                    return SESSION_INVALID if g.get("session_invalid") else error
                # A logged-out token was refused by verify_jwt_in_request (token_in_blocklist_loader).
                # The permissions are the account's now, not the ones copied into the token when it
                # was issued: a role taken away used to keep working until the token expired, and
                # with the GUI refreshing it, never.
                active_permissions_set = get_perm_from_user(user)

            # is there at least one match with the permissions required by the call?
            if not required_permissions_set.intersection(active_permissions_set or set()):
                log_manager.store_user_auth_error_activity(user, f"Insufficient permissions for user: {user.username}")
                return error

            # if the object does have an ACL, do we match it?
            if len(acl_args) > 0 and not check_acl(kwargs[get_id_name_by_acl(acl_args[0])], acl_args[0], user):
                log_manager.store_user_auth_error_activity(user, f"Access denied by ACL for user: {user.username}")
                return error

            # allow - pass the parsed body through request_data so
            # generate_escaped_data redacts known-sensitive keys (passwords,
            # tokens, api keys) before it reaches the activity log.
            request_data = request.get_json(force=True, silent=True)
            log_manager.store_user_activity(
                user,
                str(required_permissions_set),
                activity_detail,
                request_data=request_data,
            )
            # A bare string, number or boolean where every endpoint wants an object or a list.
            # Short bodies were refused before authentication already; a long one is parsed only
            # here, now that its sender is known (see api_manager._reject_scalar_json_body).
            scalar_body = request_data is not None and not isinstance(request_data, dict | list)
            if scalar_body and request.is_json and request.method in ("POST", "PUT", "PATCH"):
                return {"error": "The request body must be a JSON object"}, HTTPStatus.BAD_REQUEST
            # The endpoint asks for its user again (get_user_from_jwt): it is the one just checked.
            g.authenticated_user = user
            # What this request may do: a restricted API key holds only part of its owner's
            # permissions, and whatever the request grants others stays within that part.
            g.active_permissions = set(active_permissions_set or ())
            return fn(*args, **kwargs)

        return wrapper

    return auth_required_wrap


def api_key_required(key_type: str | None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Enforce API key authentication with additional resource type parameter.

    Args:
        key_type: The type of resource being accessed.

    Returns:
        function: The decorated function.
    """

    def decorator(fn):  # noqa: ANN001, ANN202
        @wraps(fn)
        def wrapper(*args, **kwargs) -> tuple[dict, HTTPStatus]:  # noqa: ANN002, ANN003
            error = ({"error": "not authorized"}, HTTPStatus.UNAUTHORIZED)

            # do we have the authorization header?
            if "Authorization" not in request.headers:
                log_manager.store_auth_error_activity("Missing Authorization header for external access")
                return error

            # is it properly encoded?
            auth_header = request.headers["Authorization"]
            if not auth_header.startswith("ApiKey"):
                log_manager.store_auth_error_activity("Missing Authorization ApiKey for external access")
                return error
            api_key = get_api_key()
            if not api_key:
                log_manager.store_auth_error_activity("Empty ApiKey for external access")
                return error

            master_id = None
            if key_type == "collectors":
                master_class = CollectorsNode
                master_id = kwargs.get("collector_id")
            elif key_type == "publishers":
                master_class = PublishersNode
            elif key_type == "bots":
                master_class = BotsNode
            elif key_type == "remote":
                master_class = RemoteAccess
            elif key_type == "public_web":
                master_class = PublicWebNode
            else:
                log_manager.store_auth_error_activity(f"Incorrect validation type: {key_type}")
                return error

            # keep for debugging
            # import inspect
            # for frame in inspect.stack():
            #     if 'self' in frame.frame.f_locals:
            #         class_name = frame.frame.f_locals['self'].__class__.__name__
            #         break
            # print(f"api_key_required: {key_type},  {class_name}.{fn.__name__}", flush=True)

            # in case the same api_key is used for different nodes, we also need to check the node ID (if available)
            # otherwise return first node with valid api_key
            validated_object = master_class.get_by_api_key_id(api_key, master_id) if master_id else master_class.get_by_api_key(api_key)
            if not validated_object:
                api_key = log_manager.sensitive_value(api_key)
                log_manager.store_auth_error_activity(f"Incorrect api key: {api_key} for external access with type '{key_type}'")
                return error
            if key_type == "remote" and validated_object.enabled is not True:
                # Switched off by an administrator: its key authenticates nothing - not the sync
                # endpoints either, which used to serve it all the same.
                log_manager.store_auth_warning_activity(f"API key of the disabled Remote Access '{validated_object.name}' refused")
                return error

            kwargs.update({key_type + "_node": validated_object})

            return fn(*args, **kwargs)

        return wrapper

    return decorator


def jwt_token_required(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Check if a valid JWT is present in the request headers.

    Args:
        fn: The function to be decorated.

    Returns:
        The decorated function.
    """

    @wraps(fn)
    def wrapper(*args, **kwargs) -> tuple[dict, HTTPStatus]:  # noqa: ANN002, ANN003
        try:
            verify_jwt_in_request()
        except (JWTExtendedException, InvalidTokenError) as ex:
            log_manager.store_auth_error_activity("Missing or malformed JWT", ex)
            if isinstance(ex, (UserClaimsVerificationError, RevokedTokenError)):
                return SESSION_INVALID
            return {"error": "authorization required"}, HTTPStatus.UNAUTHORIZED

        # A logged-out token was refused by verify_jwt_in_request (token_in_blocklist_loader).
        identity = get_jwt_identity()
        if not identity:
            log_manager.store_auth_error_activity(f"Missing identity in JWT: {get_jwt()}")
            return {"error": "authorization failed"}, HTTPStatus.UNAUTHORIZED

        user = _find_active_user(identity)
        if user is None:
            return {"error": "authorization failed"}, HTTPStatus.UNAUTHORIZED

        log_manager.store_user_activity(user, "API_ACCESS", "Access permitted")
        return fn(*args, **kwargs)

    return wrapper


def get_api_key() -> str:
    """Get the API key from the request headers.

    The "Authorization" header must read exactly "ApiKey <api_key>"; the scheme is
    case-sensitive.

    Returns:
        The API key, or an empty string when the header does not carry one.
    """
    scheme, _, key = request.headers.get("Authorization", "").partition(" ")
    if scheme != API_KEY_SCHEME:
        return ""
    return key.strip()


def get_user_from_jwt() -> User:
    """Obtain the identity and current permissions.

    A request made with ``Authorization: ApiKey <key>`` is identified by that user API key,
    any other by its JWT.

    An endpoint reporting its own failed flush calls this for the error log
    (``store_data_error_activity(get_user_from_jwt(), ...)``) before anything has rolled the
    session back. The lookups below cannot run on such a session: they failed and logged bogus
    "Authentication generation could not be verified" and "Missing JWT" errors next to the real
    one. So that session is rolled back first; nothing in it could be committed anyway.

    Returns:
        The user object containing the identity and current permissions.
    """
    if not db.session.is_active:
        db.session.rollback()
    # Behind auth_required the user was resolved and checked moments ago, in this request: looking
    # it up again re-verified the token and reloaded the user (with its permissions and hotkeys).
    authenticated = g.get("authenticated_user") if has_request_context() else None
    if authenticated is not None:
        return authenticated
    if uses_api_key():
        return get_user_from_api_key()
    return get_user_from_jwt_token()


def decode_user_from_jwt(jwt_token: str) -> User:
    """Decode the user from a JWT token.

    Args:
        jwt_token (str): The JWT token to decode.

    Returns:
        User: The user object decoded from the JWT token.
    """
    decoded = None
    try:
        decoded = jwt.decode(jwt_token, Config.JWT_SECRET_KEY, algorithms=["HS256"])
    except Exception as ex:  # e.g. "Signature has expired"
        log_manager.store_auth_error_activity(f"Invalid JWT: {ex!s}")
    if decoded is None:
        return None
    if decoded.get("scope"):
        # single-purpose tokens (MFA step, OAuth state) must never open a session
        log_manager.store_auth_error_activity("Scoped token rejected as session JWT")
        return None
    if not _auth_generation_is_current({}, decoded):
        log_manager.store_auth_error_activity("Session JWT rejected because its authentication generation is stale or missing")
        return None
    if not _credential_is_current(decoded):
        log_manager.store_auth_warning_activity("Session JWT rejected: the account's password or username changed since it was issued")
        return None
    if _session_id(decoded) is None:
        log_manager.store_auth_warning_activity("Session JWT rejected because it names no session")
        return None
    if _token_revoked({}, decoded):
        log_manager.store_auth_warning_activity("Session JWT rejected because it was logged out")
        return None
    return _find_active_user(decoded["sub"])


def decode_user_from_session(claims: dict | None) -> User | None:
    """Resolve the user of an SSE session opened by ``/sse-init``.

    The session keeps the claims of the access token it was opened with - not the token, which
    would be a bearer credential lying in Redis for every container that reaches it - so the
    checks a token gets are made here on those claims: not a scoped token, not expired, neither
    it nor its sign-in logged out, of the current authentication generation, issued for the
    account's present username and password, and an active user.

    Args:
        claims (dict | None): ``sub``, ``jti``, ``exp``, the auth generation, the session id and
            the credential, as stored.

    Returns:
        User: The active user, or None.
    """
    if not isinstance(claims, dict) or claims.get("scope"):
        return None
    expires = claims.get("exp")
    if not isinstance(expires, int | float) or isinstance(expires, bool) or expires <= time.time():
        return None
    if _token_revoked({}, claims):
        log_manager.store_auth_warning_activity("SSE session of a logged-out token refused")
        return None
    if not _session_token_valid({}, claims):
        return None
    return _find_active_user(claims.get("sub"))


def get_external_permissions_ids() -> list[str]:
    """Get the external permissions IDs."""
    return ["MY_ASSETS_ACCESS", "MY_ASSETS_CREATE", "MY_ASSETS_CONFIG", "CONFIG_ACCESS"]


def get_external_permissions() -> list[Permission]:
    """Get the external permissions.

    This function retrieves a list of external permissions by calling the `get_external_permissions_ids` function
    and then fetching the corresponding permission objects using the `Permission.find` method.

    Returns:
        A list of external permission objects.
    """
    return [Permission.find(pid) for pid in get_external_permissions_ids()]
