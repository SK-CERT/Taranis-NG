"""This module provides authentication resources for the Taranis-NG application."""

import urllib.parse
import uuid
from http import HTTPStatus

from auth import saml_authenticator, saml_federation, session_cookie
from auth.base_authenticator import AUTH_TIME_CLAIM, SESSION_ID_CLAIM, ProviderConfigurationError
from config import Config
from flask import Response, make_response, redirect
from flask_jwt_extended import get_jwt
from flask_restful import Api, Resource, reqparse, request
from managers import auth_manager, auth_transaction_manager
from managers.auth_manager import jwt_token_required, no_auth
from managers.auth_transaction_manager import AuthTransactionKind
from managers.cache_manager import redis_client
from managers.log_manager import logger
from werkzeug.wrappers import Response as BaseResponse

REDIRECT_REDEMPTION_COOKIE = "auth_redemption"
REDIRECT_REDEMPTION_SECONDS = 60

# Anyone can call the sign-in endpoints, so they read far less than the application-wide limit
# (MAX_CONTENT_LENGTH): a login is a few fields of JSON, and the largest honest body, a passkey
# registration with its attestation certificates, stays within a few kilobytes.
SIGN_IN_PATH_PREFIX = "/api/v1/auth/"
MAX_SIGN_IN_BODY_BYTES = 64 * 1024


def sign_in_body_limit(path: str) -> int | None:
    """The most body bytes a sign-in endpoint reads.

    The SAML assertion consumer keeps the allowance it gives itself: an identity provider's
    signed response is a form far larger than a login. It has to be known before the request
    is dispatched, because the access log of a public endpoint reads the body before
    ``SamlAcs.post`` runs.

    Args:
        path (str): The request path.

    Returns:
        int | None: The limit in bytes, or None for a path that is not a sign-in endpoint.
    """
    if not path.startswith(SIGN_IN_PATH_PREFIX):
        return None
    if path.startswith(f"{SIGN_IN_PATH_PREFIX}saml/") and path.endswith("/acs"):
        return saml_authenticator.MAX_SAML_FORM_BYTES
    return MAX_SIGN_IN_BODY_BYTES


class Login(Resource):
    """A resource for handling user login."""

    def post(self) -> Response | tuple[dict, HTTPStatus]:
        """Handle POST requests for authentication.

        This method parses the required credentials from the JSON payload of the request,
        and then attempts to authenticate the user using these credentials.

        Returns:
            Response: The result of the authentication attempt. Its token is in the body, or in an
                HttpOnly cookie when the request asks for it with ``"session": "cookie"``; the
                other endpoints that complete a sign-in do the same.
        """
        parser = reqparse.RequestParser()
        for credential in auth_manager.get_required_credentials():
            parser.add_argument(credential, location="json")
        credentials = parser.parse_args()

        return session_cookie.hand_over(auth_manager.authenticate(credentials), as_cookie=session_cookie.requested())


class Refresh(Resource):
    """A resource for handling token refresh requests."""

    @jwt_token_required
    def get(self) -> Response | tuple[dict, HTTPStatus]:
        """Handle GET request to refresh the authentication token.

        This method retrieves the current user from the JWT (JSON Web Token) and
        refreshes their authentication token using the auth_manager.

        Returns:
            dict: A dictionary containing the refreshed authentication token; for a session kept in
                the cookie, the token is only in the new cookie.
        """
        claims = get_jwt()
        result = auth_manager.refresh(auth_manager.get_user_from_jwt(), claims.get(AUTH_TIME_CLAIM), claims.get(SESSION_ID_CLAIM))
        if not session_cookie.in_use() or result[1] == HTTPStatus.OK:
            return session_cookie.hand_over(result, as_cookie=session_cookie.in_use())
        # The session cannot go on (its maximum length): a reloaded page must not pick it up again.
        response = make_response(*result)
        session_cookie.clear(response)
        return response


class Session(Resource):
    """What a page may know of the session its browser keeps in the cookie."""

    @no_auth
    def get(self) -> Response | tuple[dict, HTTPStatus]:
        """Return the signed-in user and the seconds left, for a page that was just loaded.

        Returns:
            dict: ``user`` and ``expires_in``, as a sign-in returns them; an empty 204 response
                without a session, which is no error: everyone starts without one.
        """
        session = auth_manager.get_session() if session_cookie.SESSION_COOKIE in request.cookies else None
        response = make_response(session, HTTPStatus.OK) if session else make_response("", HTTPStatus.NO_CONTENT)
        response.headers["Cache-Control"] = "no-store"
        return response


class Logout(Resource):
    """A resource for handling user logout requests."""

    @jwt_token_required
    def post(self) -> Response:
        """Handle the POST request for logging out a user.

        Blacklists the current token and its sign-in, and clears the session and SSE cookies.

        Returns:
            Response: An empty 200 response.
        """
        try:
            jwt_data = get_jwt()
            jwt_id = jwt_data.get("jti")
            # The token and its sign-in first: the SSE session below lives in Redis, and Redis
            # being down must not leave the token valid after the person logged out.
            auth_manager.logout(jwt_id, jwt_data.get(SESSION_ID_CLAIM))
            if jwt_id:
                # The SSE session (and a token stored by a version before sessions kept claims only).
                # Best effort: one opened with another token of the sign-in is refused by its claims.
                try:
                    deleted_count = redis_client.delete(f"sse:{jwt_id}", f"jwt:{jwt_id}")
                    logger.debug("SSE session deleted from Redis" if deleted_count else f"No SSE session for token {jwt_id} in Redis")
                except Exception as ex:
                    logger.warning(f"Could not delete the SSE session of token {jwt_id}: {ex}")

            resp = make_response({}, HTTPStatus.OK)
            resp.delete_cookie("jwt_id", path="/sse")
            logger.debug("JWT cookie deleted")

        except Exception as ex:
            msg = "Logout failed"
            logger.exception(f"{msg}: {ex}")
            resp = make_response({"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR)
        # Also when the token could not be revoked: this browser at least forgets it.
        session_cookie.clear(resp)
        return resp


class LoginMethods(Resource):
    """A public resource listing the enabled login methods for the login page."""

    @no_auth
    def get(self) -> tuple[dict, HTTPStatus]:
        """List enabled auth providers (id, name, kind only - no config or secrets).

        Returns:
            dict: The available login methods.
        """
        return auth_manager.get_login_methods(), HTTPStatus.OK


def _is_safe_goto_url(goto_url: str) -> bool:
    r"""Tell whether a gotoUrl is a same-origin destination we may redirect to.

    The login flows redirect the browser to ``gotoUrl`` and plant the one-time
    redemption cookie right before doing so. Without this check that turns the
    endpoint into an open redirect (phishing, and the handle landing on an
    attacker's host). Only two shapes are accepted:

    - a relative path (``/dashboard``), rejecting protocol-relative (``//host``)
      and backslash (``/\host``) forms browsers may normalize to another origin;
    - an absolute http(s) URL whose host matches the current request host.

    Args:
        goto_url (str): The candidate return URL.

    Returns:
        bool: True when the URL is safe to redirect to.
    """
    if not goto_url:
        return False
    parsed = urllib.parse.urlparse(goto_url)
    if not parsed.scheme and not parsed.netloc:
        return goto_url.startswith("/") and goto_url[1:2] not in ("/", "\\")
    return parsed.scheme in ("http", "https") and parsed.netloc == request.host


def _safe_goto_url(goto_url: str | None) -> str:
    """Return ``goto_url`` when it is same-origin, otherwise the site root."""
    return goto_url if goto_url and _is_safe_goto_url(goto_url) else "/"


def _redirect_provider_goto_url(goto_url: str | None) -> str | None:
    """Accept only a same-origin target for a database redirect-provider login.

    Stricter than ``_safe_goto_url``: instead of falling back to the site root,
    an unusable target is rejected up front, and an absolute URL must also match
    the request scheme so an HTTPS login never lands the redemption on plain HTTP.
    """
    if not goto_url or not _is_safe_goto_url(goto_url):
        return None
    parsed = urllib.parse.urlparse(goto_url)
    if parsed.scheme and (parsed.scheme != request.scheme or parsed.netloc != request.host):
        return None
    return goto_url


def _invalid_redirect_provider_target() -> tuple[dict, HTTPStatus]:
    """Return a clear error for a redirect-login target that is not same-origin."""
    return {"error": "Redirect login requires a same-origin target"}, HTTPStatus.BAD_REQUEST


def _login_cookie_kwargs() -> dict:
    """Cookie flags for the one-time redirect-login redemption handle.

    ``Secure`` follows the request scheme (ProxyFix reflects the proxy's
    ``X-Forwarded-Proto``), so the cookie is protected over HTTPS in production
    without breaking plain-HTTP local/E2E runs. The handle is HttpOnly, restricted
    to the redemption endpoint, short-lived, and sent only on same-site requests.
    """
    return {
        "secure": request.is_secure,
        "httponly": True,
        "samesite": "Strict",
        "path": "/api/v1/auth/redeem",
        "max_age": REDIRECT_REDEMPTION_SECONDS,
    }


def _normalized_origin(value: str | None) -> str | None:
    """Reduce an origin to a comparable ``scheme://host[:port]``, or None if unusable.

    Args:
        value (str | None): An Origin header value or a configured origin.

    Returns:
        str | None: The normalized origin, or None when it is not a usable http(s) origin.
    """
    if not value:
        return None
    parsed = urllib.parse.urlparse(value.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.path not in ("", "/"):
        return None
    return f"{parsed.scheme}://{parsed.netloc}".lower()


def _is_same_origin_request() -> bool:
    """Reject browser redemption requests originating outside this exact origin.

    An origin the deployment explicitly allow-listed in TARANIS_NG_CORS_ORIGINS is
    accepted as well, and that branch is checked first: such a GUI (a Vite dev server
    on another port, the E2E stack) is genuinely cross-site, so ``Sec-Fetch-Site``
    below would otherwise reject it before its Origin is ever compared. Those origins
    already hold a credentialed CORS grant over the whole API (see ``create_app``), so
    this only stops redemption from being the one endpoint that ignores the opt-in. The
    list is empty in production, where GUI and API share an origin, and this reduces to
    the exact-origin comparison it has always been.

    Returns:
        bool: True when the request may redeem a redirect-login handle.
    """
    header = request.headers.get("Origin")
    origin = _normalized_origin(header)
    allowed = {normalized for normalized in (_normalized_origin(entry) for entry in Config.CORS_ORIGINS) if normalized}
    if origin and origin in allowed:
        return True
    fetch_site = request.headers.get("Sec-Fetch-Site")
    if fetch_site and fetch_site not in ("same-origin", "none"):
        return False
    if not header:
        return True
    return bool(origin) and origin == _normalized_origin(f"{request.scheme}://{request.host}")


def _oauth_redirect_uri(provider_slug: str, config: dict) -> str:
    """Build the OAuth callback URL for a provider.

    Uses the configured override when present, otherwise derives it from the
    request (requires correct X-Forwarded-* handling behind a reverse proxy). The
    slug (not the database id) keeps this URL stable across recreation.

    Args:
        provider_slug (str): The provider slug.
        config (dict): The provider configuration.

    Returns:
        str: The redirect URI registered at the IdP.
    """
    override = (config or {}).get("redirect_uri_override")
    if override:
        return override
    return f"{request.scheme}://{request.host}/api/v1/auth/oauth/{provider_slug}/callback"


def _login_error_redirect(goto_url: str, code: str) -> BaseResponse:
    """Redirect back to the GUI login page with a login_error query parameter.

    Every redirect-flow exit funnels through here, so the same-origin check
    belongs here rather than at the fifteen call sites: several of them read
    goto_url straight out of the stored auth transaction, and one that forgets to
    sanitize would be an open redirect off the back of a login attempt.
    ``_safe_goto_url`` is idempotent, so re-checking an already-checked URL is free.

    Args:
        goto_url (str): The GUI URL to return to.
        code (str): The machine-readable error code.

    Returns:
        Response: The redirect response.
    """
    goto_url = _safe_goto_url(goto_url)
    separator = "&" if "?" in goto_url else "?"
    return redirect(f"{goto_url}{separator}login_error={urllib.parse.quote(code.lower())}")


def _finish_redirect_login(goto_url: str, response: dict) -> BaseResponse:
    """Hand the login verdict to the GUI at the end of a redirect (OIDC/OAuth2/SAML) flow.

    The browser is mid-redirect, so there is no JSON body to answer with. Store
    the verdict server-side and set only an opaque one-time handle in an HttpOnly
    cookie. The GUI redeems it with a same-origin POST after arrival.

    Args:
        goto_url (str): The GUI URL to return to.
        response (dict): The login response from the auth manager.

    As in :func:`_login_error_redirect`, goto_url is re-checked here because this
    is the chokepoint every redirect flow passes through.

    Returns:
        Response: The redirect response.
    """
    goto_url = _safe_goto_url(goto_url)
    code = response.get("code", "auth_failed")

    redeemable = (
        "access_token" in response
        or (code == "MFA_REQUIRED" and response.get("mfa_token"))
        or (code == "MFA_ENROLLMENT_REQUIRED" and response.get("enroll_token"))
    )
    if not redeemable:
        return _login_error_redirect(goto_url, code)

    handle = auth_transaction_manager.create(
        AuthTransactionKind.REDIRECT_REDEMPTION,
        {"response": response},
        REDIRECT_REDEMPTION_SECONDS,
    )
    redirect_response = make_response(redirect(goto_url))
    redirect_response.set_cookie(REDIRECT_REDEMPTION_COOKIE, handle, **_login_cookie_kwargs())
    redirect_response.headers["Cache-Control"] = "no-store"
    return redirect_response


class AuthRedemption(Resource):
    """Redeem a redirect-login result exactly once from the same origin."""

    @no_auth
    def post(self) -> Response | tuple[dict, HTTPStatus]:
        """Consume the HttpOnly redemption handle and return the stored login result."""
        if not _is_same_origin_request():
            return {"error": "Cross-origin redemption is not allowed"}, HTTPStatus.FORBIDDEN

        handle = request.cookies.get(REDIRECT_REDEMPTION_COOKIE, "")
        transaction = auth_transaction_manager.consume(AuthTransactionKind.REDIRECT_REDEMPTION, handle)
        response_data = transaction.get("response") if transaction else None
        if not isinstance(response_data, dict):
            # Nothing to redeem is the *normal* state: the handle is HttpOnly, so
            # the GUI cannot tell whether one exists and has to ask on every visit
            # to the login page. Answering 401 made each of those visits log a
            # failed request in the browser console - a standing red herring for
            # anyone debugging a real login problem. 204 says "nothing here"
            # without claiming an authentication failure. A spent or forged
            # handle answers identically to no handle at all, which is the
            # non-disclosure the 401 was there for and is preserved here.
            response = make_response("", HTTPStatus.NO_CONTENT)
        else:
            # Only a browser gets here, so a token always goes into the cookie.
            response = make_response(session_cookie.hand_over((response_data, HTTPStatus.OK), as_cookie=True))
        response.delete_cookie(REDIRECT_REDEMPTION_COOKIE, path="/api/v1/auth/redeem")
        response.headers["Cache-Control"] = "no-store"
        return response


class OAuthLoginRedirect(Resource):
    """Start the authorization-code flow for a redirect-based (OIDC/OAuth2) provider."""

    @no_auth
    def get(self, provider_slug: str) -> BaseResponse | tuple[dict, HTTPStatus]:
        """Redirect the browser to the identity provider's authorization endpoint.

        Args:
            provider_slug (str): The auth provider to log in with.

        Returns:
            Response: A redirect to the IdP, or an error for unknown providers.
        """
        authenticator = auth_manager.get_oauth_authenticator(provider_slug)
        if not authenticator:
            return {"error": "Unknown login method"}, HTTPStatus.NOT_FOUND
        provider_id = authenticator.provider.id
        goto_url = _redirect_provider_goto_url(request.args.get("gotoUrl"))
        if not goto_url:
            return _invalid_redirect_provider_target()
        nonce = uuid.uuid4().hex
        # The browser receives only an opaque transaction handle. The verifier
        # and nonce remain server-side until the callback consumes the state.
        code_verifier = authenticator.generate_code_verifier() if authenticator.uses_pkce() else None
        state = auth_transaction_manager.create(
            AuthTransactionKind.OAUTH_STATE,
            {
                "provider_id": provider_id,
                "goto_url": goto_url,
                "nonce": nonce,
                "code_verifier": code_verifier,
                "pkce_method": authenticator.pkce_method(),
            },
            auth_manager.OAUTH_STATE_MINUTES * 60,
        )
        redirect_uri = _oauth_redirect_uri(provider_slug, authenticator.config)
        try:
            return redirect(authenticator.get_authorization_url(redirect_uri, state, nonce, code_verifier=code_verifier))
        except Exception as ex:
            logger.exception(f"Building the authorization URL failed: {ex}")
            return _login_error_redirect(goto_url, "auth_failed")


class OAuthCallback(Resource):
    """Handle the IdP redirect back: exchange the code and hand the JWT to the GUI."""

    @no_auth
    def get(self, provider_slug: str) -> BaseResponse | tuple[dict, HTTPStatus]:
        """Finish the authorization-code flow and redirect to the GUI.

        State is atomically consumed before the code exchange. The verdict is
        stored behind a second one-time handle for same-origin GUI redemption.

        Args:
            provider_slug (str): The auth provider the flow was started with.

        Returns:
            Response: A redirect response.
        """
        state = auth_transaction_manager.consume(AuthTransactionKind.OAUTH_STATE, request.args.get("state", ""))
        authenticator = auth_manager.get_oauth_authenticator(provider_slug)
        if not authenticator or not state or state.get("provider_id") != authenticator.provider.id:
            return {"error": "Invalid state"}, HTTPStatus.UNAUTHORIZED
        goto_url = _safe_goto_url(state.get("goto_url"))

        code = request.args.get("code")
        if not code:
            return _login_error_redirect(goto_url, "auth_failed")

        redirect_uri = _oauth_redirect_uri(provider_slug, authenticator.config)
        try:
            identity = authenticator.handle_callback(redirect_uri, code, state.get("nonce"), code_verifier=state.get("code_verifier"))
        except ProviderConfigurationError:
            # The identity provider refused this service's own credentials. Say so
            # rather than blaming the person logging in - they cannot fix it, and
            # an administrator reading "authentication failed" would not know to
            # look at the login method. The detail stays in the audit log.
            return _login_error_redirect(goto_url, "provider_misconfigured")
        if not identity:
            return _login_error_redirect(goto_url, "auth_failed")

        response, _status = auth_manager.provision_and_issue_jwt(authenticator.provider, identity)
        return _finish_redirect_login(goto_url, response)


def _saml_acs_url(provider_slug: str, config: dict) -> str:
    """Build the Assertion Consumer Service URL for a SAML provider.

    Uses the configured override when present, otherwise derives it from the
    request (requires correct X-Forwarded-* handling behind a reverse proxy).

    Args:
        provider_slug (str): The provider slug.
        config (dict): The provider configuration.

    Returns:
        str: The ACS URL registered at the identity provider.
    """
    override = (config or {}).get("acs_url_override")
    if override:
        return override
    return f"{request.scheme}://{request.host}/api/v1/auth/saml/{provider_slug}/acs"


def _saml_disco_url(provider_slug: str) -> str:
    """Build the DiscoveryResponse URL for a federation-mode SAML provider.

    Derived from the request (correct X-Forwarded-* handling required behind a
    proxy). Both the login redirect and the published metadata use this, so the
    ``return`` we hand the discovery service always matches the DiscoveryResponse
    the service validates it against.

    Args:
        provider_slug (str): The provider slug.

    Returns:
        str: The DiscoveryResponse endpoint URL.
    """
    return f"{request.scheme}://{request.host}/api/v1/auth/saml/{provider_slug}/disco"


class SamlLoginRedirect(Resource):
    """Start the SAML web browser SSO flow for a saml-kind provider."""

    @no_auth
    def get(self, provider_slug: str) -> BaseResponse | tuple[dict, HTTPStatus]:
        """Redirect the browser to the IdP, or to the discovery service in federation mode.

        Args:
            provider_slug (str): The auth provider to log in with.

        Returns:
            Response: A redirect to the IdP or WAYF, or an error for unknown providers.
        """
        authenticator = auth_manager.get_saml_authenticator(provider_slug)
        if not authenticator:
            return {"error": "Unknown login method"}, HTTPStatus.NOT_FOUND
        provider_id = authenticator.provider.id
        goto_url = _redirect_provider_goto_url(request.args.get("gotoUrl"))
        if not goto_url:
            return _invalid_redirect_provider_target()
        try:
            if authenticator.is_federation():
                # Send the user to the discovery service to pick their IdP. Our
                # state rides along in the return URL; the WAYF preserves that
                # query string and appends the chosen entityID to it.
                disco_state = auth_transaction_manager.create(
                    AuthTransactionKind.SAML_DISCOVERY,
                    {"provider_id": provider_id, "goto_url": goto_url},
                    auth_manager.OAUTH_STATE_MINUTES * 60,
                )
                return_url = f"{_saml_disco_url(provider_slug)}?state={urllib.parse.quote(disco_state)}"
                return redirect(authenticator.get_discovery_redirect_url(return_url))

            # xsd:ID values must not start with a digit; the AuthnRequest ID is
            # verified against the response's InResponseTo at the ACS.
            request_id = f"_{uuid.uuid4().hex}"
            acs_url = _saml_acs_url(provider_slug, authenticator.config)
            relay_state = auth_transaction_manager.create(
                AuthTransactionKind.SAML_STATE,
                {
                    "provider_id": provider_id,
                    "goto_url": goto_url,
                    "request_id": request_id,
                    "acs_url": acs_url,
                },
                auth_manager.OAUTH_STATE_MINUTES * 60,
            )
            return redirect(authenticator.get_login_redirect_url(acs_url, relay_state, request_id))
        except Exception as ex:
            logger.exception(f"Building the SAML request failed: {ex}")
            return _login_error_redirect(goto_url, "auth_failed")


class SamlDisco(Resource):
    """DiscoveryResponse endpoint: receive the IdP the user picked at the WAYF."""

    @no_auth
    def get(self, provider_slug: str) -> BaseResponse | tuple[dict, HTTPStatus]:
        """Turn the chosen IdP entityID into an AuthnRequest to that IdP.

        The discovery service sends the browser here with the chosen entityID; we
        resolve it against the verified federation metadata (an entity not in the
        federation is refused), then build and redirect to the AuthnRequest just
        as the single-IdP flow does.

        Args:
            provider_slug (str): The auth provider the flow was started with.

        Returns:
            Response: A redirect to the chosen IdP, or a login-error redirect.
        """
        authenticator = auth_manager.get_saml_authenticator(provider_slug)
        state = auth_transaction_manager.consume(AuthTransactionKind.SAML_DISCOVERY, request.args.get("state", ""))
        if not authenticator or not state or state.get("provider_id") != authenticator.provider.id:
            return {"error": "Invalid state"}, HTTPStatus.UNAUTHORIZED
        provider_id = authenticator.provider.id
        goto_url = state.get("goto_url") or "/"

        entity_id = request.args.get(saml_authenticator.DISCOVERY_RETURN_ID_PARAM)
        if not entity_id:
            # the user cancelled at the discovery service, or it returned nothing
            return _login_error_redirect(goto_url, "auth_cancelled")

        try:
            resolved = saml_federation.resolve_idp(authenticator.provider, entity_id)
            if not resolved:
                logger.warning(f"SAML discovery: '{entity_id}' is not an IdP in the federation for provider {provider_id}")
                return _login_error_redirect(goto_url, "auth_failed")
            request_id = f"_{uuid.uuid4().hex}"
            acs_url = _saml_acs_url(provider_slug, authenticator.config)
            relay_state = auth_transaction_manager.create(
                AuthTransactionKind.SAML_STATE,
                {
                    "provider_id": provider_id,
                    "goto_url": goto_url,
                    "request_id": request_id,
                    "acs_url": acs_url,
                    "idp_entity_id": entity_id,
                },
                auth_manager.OAUTH_STATE_MINUTES * 60,
            )
            return redirect(authenticator.get_authn_request_url(resolved.sso_url, acs_url, relay_state, request_id))
        except Exception as ex:
            logger.exception(f"Building the SAML request after discovery failed: {ex}")
            return _login_error_redirect(goto_url, "auth_failed")


class SamlMetadata(Resource):
    """Publish the SP metadata an identity provider needs to register this service."""

    @no_auth
    def get(self, provider_slug: str) -> Response | tuple[dict, HTTPStatus]:
        """Serve the SAML SP metadata document.

        Args:
            provider_slug (str): The auth provider to describe.

        Returns:
            Response: The metadata XML, or an error for unknown providers.
        """
        authenticator = auth_manager.get_saml_authenticator(provider_slug)
        if not authenticator:
            return {"error": "Unknown login method"}, HTTPStatus.NOT_FOUND
        acs_url = _saml_acs_url(provider_slug, authenticator.config)
        disco_url = _saml_disco_url(provider_slug)
        metadata = authenticator.get_metadata_xml(acs_url, disco_url)
        return Response(metadata, mimetype="application/samlmetadata+xml")


class SamlAcs(Resource):
    """Assertion Consumer Service: validate the posted SAMLResponse and log in."""

    @no_auth
    def post(self, provider_slug: str) -> BaseResponse | tuple[dict, HTTPStatus]:
        """Finish the SAML flow and redirect to the GUI.

        The state and final verdict are opaque one-time Redis transactions. On
        failure the GUI login page receives a login_error query parameter.

        Args:
            provider_slug (str): The auth provider the flow was started with.

        Returns:
            Response: A redirect response.
        """
        request.max_content_length = saml_authenticator.MAX_SAML_FORM_BYTES
        if request.content_length is not None and request.content_length > saml_authenticator.MAX_SAML_FORM_BYTES:
            return {"error": "SAML response is too large"}, HTTPStatus.REQUEST_ENTITY_TOO_LARGE

        authenticator = auth_manager.get_saml_authenticator(provider_slug)
        relay_state = auth_transaction_manager.consume(AuthTransactionKind.SAML_STATE, request.form.get("RelayState", ""))
        if not authenticator or not relay_state or relay_state.get("provider_id") != authenticator.provider.id:
            return {"error": "Invalid state"}, HTTPStatus.UNAUTHORIZED
        goto_url = relay_state.get("goto_url") or "/"

        saml_response = request.form.get("SAMLResponse")
        if not saml_response:
            return _login_error_redirect(goto_url, "auth_failed")

        try:
            identity = authenticator.handle_response(
                saml_response,
                relay_state.get("request_id"),
                relay_state.get("acs_url"),
                relay_state.get("idp_entity_id"),
            )
        except saml_authenticator.ScopeMismatchError:
            return _login_error_redirect(goto_url, "scope_mismatch")
        if not identity:
            return _login_error_redirect(goto_url, "auth_failed")

        response, _status = auth_manager.provision_and_issue_jwt(authenticator.provider, identity)
        return _finish_redirect_login(goto_url, response)


class MfaTotp(Resource):
    """Second login step: verify a TOTP code."""

    @no_auth
    def post(self) -> Response | tuple[dict, HTTPStatus]:
        """Verify the TOTP code and issue the access token.

        Returns:
            dict: The login response.
        """
        data = request.json or {}
        result = auth_manager.complete_mfa_totp(data.get("mfa_token", ""), data.get("code", ""))
        return session_cookie.hand_over(result, as_cookie=session_cookie.requested())


class MfaTotpEnroll(Resource):
    """Forced TOTP enrollment during login (provider requires MFA)."""

    @no_auth
    def post(self) -> Response | tuple[dict, HTTPStatus]:
        """Begin (no code) or confirm (with code) the TOTP enrollment.

        Returns:
            dict: The otpauth URI to render as QR code, or the login response.
        """
        data = request.json or {}
        result = auth_manager.complete_totp_enrollment(data.get("enroll_token", ""), data.get("code"))
        return session_cookie.hand_over(result, as_cookie=session_cookie.requested())


class MfaWebauthnEnroll(Resource):
    """Forced enrollment during login, satisfied with a passkey instead of TOTP."""

    @no_auth
    def post(self) -> Response | tuple[dict, HTTPStatus]:
        """Begin (no credential) or complete (with credential) a passkey enrollment.

        Returns:
            dict: The WebAuthn creation options, or the login response.
        """
        data = request.json or {}
        result = auth_manager.complete_passkey_enrollment(
            data.get("enroll_token", ""),
            data.get("challenge_id"),
            data.get("credential"),
            data.get("name", ""),
        )
        return session_cookie.hand_over(result, as_cookie=session_cookie.requested())


class MfaWebauthnBegin(Resource):
    """Second login step: start a passkey assertion for the challenged user."""

    @no_auth
    def post(self) -> tuple[dict, HTTPStatus]:
        """Return WebAuthn request options for the MFA passkey ceremony.

        Returns:
            dict: The options and challenge handle.
        """
        data = request.json or {}
        return auth_manager.begin_passkey_authentication(data.get("mfa_token", ""))


class MfaWebauthnFinish(Resource):
    """Second login step: verify the passkey assertion."""

    @no_auth
    def post(self) -> Response | tuple[dict, HTTPStatus]:
        """Verify the assertion and issue the access token.

        Returns:
            dict: The login response.
        """
        data = request.json or {}
        result = auth_manager.complete_mfa_passkey(data.get("mfa_token", ""), data.get("challenge_id", ""), data.get("credential") or {})
        return session_cookie.hand_over(result, as_cookie=session_cookie.requested())


class WebauthnLoginBegin(Resource):
    """Passwordless passkey login: start a discoverable-credential assertion."""

    @no_auth
    def post(self) -> tuple[dict, HTTPStatus]:
        """Return WebAuthn request options for passwordless login.

        Returns:
            dict: The options and challenge handle.
        """
        return auth_manager.begin_passkey_authentication(None)


class WebauthnLoginFinish(Resource):
    """Passwordless passkey login: verify the assertion and log the user in."""

    @no_auth
    def post(self) -> Response | tuple[dict, HTTPStatus]:
        """Verify the assertion and issue the access token.

        Returns:
            dict: The login response.
        """
        data = request.json or {}
        result = auth_manager.complete_passkey_login(data.get("challenge_id", ""), data.get("credential") or {})
        return session_cookie.hand_over(result, as_cookie=session_cookie.requested())


def initialize(api: Api) -> None:
    """Initialize the authentication routes for the given API.

    This function adds the following resources to the API:
    - Login: Endpoint for user login at "/api/v1/auth/login"
    - LoginMethods: Public list of enabled login methods at "/api/v1/auth/methods"
    - OAuth login/callback endpoints for redirect-based providers
    - MFA endpoints (TOTP, TOTP enrollment, passkey second factor)
    - Passwordless passkey login endpoints
    - Refresh: Endpoint for refreshing authentication tokens at "/api/v1/auth/refresh"
    - Session: The session of a browser that keeps its token in the cookie, at "/api/v1/auth/session"
    - Logout: Endpoint for user logout at "/api/v1/auth/logout"
    Args:
        api (flask_restful.Api): The Flask-RESTful API object to which the resources will be added.
    """
    api.add_resource(Login, "/api/v1/auth/login")
    api.add_resource(LoginMethods, "/api/v1/auth/methods")
    api.add_resource(AuthRedemption, "/api/v1/auth/redeem")
    api.add_resource(OAuthLoginRedirect, "/api/v1/auth/oauth/<string:provider_slug>/login")
    api.add_resource(OAuthCallback, "/api/v1/auth/oauth/<string:provider_slug>/callback")
    api.add_resource(SamlLoginRedirect, "/api/v1/auth/saml/<string:provider_slug>/login")
    api.add_resource(SamlDisco, "/api/v1/auth/saml/<string:provider_slug>/disco")
    api.add_resource(SamlAcs, "/api/v1/auth/saml/<string:provider_slug>/acs")
    api.add_resource(SamlMetadata, "/api/v1/auth/saml/<string:provider_slug>/metadata")
    api.add_resource(MfaTotp, "/api/v1/auth/mfa/totp")
    api.add_resource(MfaTotpEnroll, "/api/v1/auth/mfa/totp/enroll")
    api.add_resource(MfaWebauthnEnroll, "/api/v1/auth/mfa/webauthn/enroll")
    api.add_resource(MfaWebauthnBegin, "/api/v1/auth/mfa/webauthn/begin")
    api.add_resource(MfaWebauthnFinish, "/api/v1/auth/mfa/webauthn/finish")
    api.add_resource(WebauthnLoginBegin, "/api/v1/auth/webauthn/login/begin")
    api.add_resource(WebauthnLoginFinish, "/api/v1/auth/webauthn/login/finish")
    api.add_resource(Refresh, "/api/v1/auth/refresh")
    api.add_resource(Session, "/api/v1/auth/session")
    api.add_resource(Logout, "/api/v1/auth/logout")
