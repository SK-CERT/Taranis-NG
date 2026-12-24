"""The GUI's session is a cookie no script can read, and that cookie alone authenticates nothing.

The GUI kept its token in localStorage, so any script that got into the page could take the session
away with it. A browser that asks for the cookie now never sees the token, and each of its requests
has to repeat the CSRF cookie's value in a header. Scripts keep signing in as before.
"""

from __future__ import annotations

import ast
from http import HTTPStatus
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from api import auth as auth_api
from api import config as config_api
from api import publish
from auth import base_authenticator, session_cookie
from auth.base_authenticator import BaseAuthenticator
from auth.session_cookie import CSRF_COOKIE, SESSION_COOKIE
from flask import Flask, jsonify
from flask_jwt_extended import decode_token
from managers import auth_manager
from managers.api_manager import SafeErrorApi
from managers.auth_transaction_manager import AuthTransactionKind
from model.security_settings import SecuritySettings
from model.token_blacklist import TokenBlacklist
from model.user import User

if TYPE_CHECKING:
    from flask.testing import FlaskClient
    from werkzeug.test import TestResponse

SECRET = "session-cookie-test-secret-with-sufficient-length"
AUTH = "/api/v1/auth"
ALICE = {"id": 7, "name": "Alice Example", "organization_name": "Example Org", "permissions": ["PUBLISH_ACCESS"]}
# More than any installation has: 130 permissions, of 24 characters on average, are 3 KB by themselves.
MANY_PERMISSIONS = [f"CONFIG_SOMETHING_LONG_ACCESS_{number}" for number in range(200)]


@pytest.fixture
def alice(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    account = SimpleNamespace(
        id=7,
        username="alice",
        name="Alice Example",
        password="hash-1",
        status="active",
        permissions=[SimpleNamespace(id="PUBLISH_ACCESS")],
        roles=[],
        touch_login=lambda: None,
        get_current_organization_name=lambda: "Example Org",
        get_permissions=lambda: ["PUBLISH_ACCESS"],
    )
    logged_out: set[str] = set()
    monkeypatch.setattr(User, "find", classmethod(lambda _cls, username: account if username == "alice" else None))
    monkeypatch.setattr(TokenBlacklist, "add", classmethod(lambda _cls, _jti, session_id=None: logged_out.add(session_id)))
    monkeypatch.setattr(TokenBlacklist, "is_blacklisted", classmethod(lambda _cls, _jti, session_id=None: session_id in logged_out))
    monkeypatch.setattr(SecuritySettings, "get_auth_generation", classmethod(lambda _cls: 1))
    monkeypatch.setattr(SecuritySettings, "get_session_max_hours", classmethod(lambda _cls: 24))
    monkeypatch.setattr(auth_manager.Config, "JWT_SECRET_KEY", SECRET)
    monkeypatch.setattr(auth_manager.db, "session", SimpleNamespace(is_active=True))
    monkeypatch.setattr(auth_manager, "authenticate", lambda _credentials: BaseAuthenticator.generate_jwt(account))
    monkeypatch.setattr(auth_api, "redis_client", SimpleNamespace(delete=lambda *_keys: 1))
    for name in (
        "store_activity",
        "store_auth_error_activity",
        "store_auth_warning_activity",
        "store_user_activity",
        "store_user_auth_error_activity",
    ):
        monkeypatch.setattr(auth_manager.log_manager, name, lambda *_args, **_kwargs: None)
    return account


@pytest.fixture
def app(alice: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> Flask:  # noqa: ARG001 - the account that signs in
    monkeypatch.delenv("TARANIS_NG_AUTHENTICATOR", raising=False)
    app = Flask(__name__)
    app.config.update(JWT_SECRET_KEY=SECRET, JWT_ACCESS_TOKEN_EXPIRES=14400)
    auth_manager.initialize(app)
    auth_api.initialize(SafeErrorApi(app))

    @app.route("/api/v1/me", methods=["GET", "POST"])
    @auth_manager.jwt_token_required
    def me():  # noqa: ANN202
        return jsonify(ok=True)

    @app.route("/api/v1/publish", methods=["GET", "POST"])
    @auth_manager.auth_required("PUBLISH_ACCESS")
    def publish_access():  # noqa: ANN202
        return jsonify(ok=True)

    return app


def _sign_in(client: FlaskClient, **options: object) -> TestResponse:
    body = {"username": "alice", "password": "correct horse", "session": "cookie"}
    response = client.post(f"{AUTH}/login", json=body, **options)
    assert response.status_code == HTTPStatus.OK
    return response


def _csrf(client: FlaskClient) -> dict[str, str]:
    cookie = client.get_cookie(CSRF_COOKIE)
    return {"X-CSRF-TOKEN": cookie.value} if cookie else {}


def _token(client: FlaskClient) -> str:
    return client.get_cookie(SESSION_COOKIE, path="/api/").value


# --- signing in -----------------------------------------------------------------------------------


@pytest.mark.parametrize("scheme", ["http", "https"])
def test_a_browser_gets_the_token_only_in_an_http_only_cookie(app: Flask, scheme: str) -> None:
    client = app.test_client()

    response = _sign_in(client, base_url=f"{scheme}://localhost")

    assert response.get_json() == {"expires_in": 14400, "user": ALICE}
    assert response.headers["Cache-Control"] == "no-store"
    cookies = {header.split("=", 1)[0]: header for header in response.headers.getlist("Set-Cookie")}
    session, csrf = cookies[SESSION_COOKIE], cookies[CSRF_COOKIE]
    assert "HttpOnly" in session
    assert "Path=/api/" in session
    assert "HttpOnly" not in csrf  # the GUI has to read it, on any of its pages
    assert csrf.endswith("Path=/; SameSite=Strict")
    for cookie in (session, csrf):
        assert "SameSite=Strict" in cookie
        assert "Max-Age=14400" in cookie
        assert ("Secure" in cookie) is (scheme == "https")


def test_a_script_signs_in_as_before(app: Flask) -> None:
    client = app.test_client()

    response = client.post(f"{AUTH}/login", json={"username": "alice", "password": "correct horse"})

    assert "Set-Cookie" not in response.headers
    bearer = {"Authorization": f"Bearer {response.get_json()['access_token']}"}
    assert client.get("/api/v1/me", headers=bearer).status_code == HTTPStatus.OK
    assert client.post("/api/v1/publish", headers=bearer).status_code == HTTPStatus.OK
    refreshed = client.get(f"{AUTH}/refresh", headers=bearer)
    assert refreshed.get_json()["access_token"]
    assert "Set-Cookie" not in refreshed.headers


def test_the_cookie_stays_below_what_a_browser_keeps(app: Flask, alice: SimpleNamespace) -> None:
    """Browsers drop a cookie over 4096 bytes without a word; the permissions alone can be longer."""
    alice.get_permissions = lambda: MANY_PERMISSIONS
    client = app.test_client()

    response = _sign_in(client)

    assert response.get_json()["user"]["permissions"] == MANY_PERMISSIONS
    assert len(SESSION_COOKIE) + len(_token(client)) < 1500


@pytest.mark.parametrize(
    ("path", "function", "body"),
    [
        ("mfa/totp", "complete_mfa_totp", {"mfa_token": "t", "code": "123456"}),
        ("mfa/totp/enroll", "complete_totp_enrollment", {"enroll_token": "t", "code": "123456"}),
        ("mfa/webauthn/enroll", "complete_passkey_enrollment", {"enroll_token": "t", "challenge_id": "c", "credential": {}}),
        ("mfa/webauthn/finish", "complete_mfa_passkey", {"mfa_token": "t", "challenge_id": "c", "credential": {}}),
        ("webauthn/login/finish", "complete_passkey_login", {"challenge_id": "c", "credential": {}}),
    ],
)
def test_every_step_that_completes_a_sign_in_can_set_the_cookie(
    app: Flask,
    alice: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    function: str,
    body: dict,
) -> None:
    monkeypatch.setattr(auth_manager, function, lambda *_args: BaseAuthenticator.generate_jwt(alice))
    client = app.test_client()

    assert client.post(f"{AUTH}/{path}", json=body).get_json()["access_token"]
    assert client.get_cookie(SESSION_COOKIE, path="/api/") is None
    response = client.post(f"{AUTH}/{path}", json={**body, "session": "cookie"})

    assert response.get_json() == {"expires_in": 14400, "user": ALICE}
    assert client.get("/api/v1/me", headers=_csrf(client)).status_code == HTTPStatus.OK


def test_a_sign_in_that_is_not_complete_sets_no_cookie(app: Flask, monkeypatch: pytest.MonkeyPatch) -> None:
    challenge = {"error": "Second factor required", "code": "MFA_REQUIRED", "mfa_token": "scoped"}
    monkeypatch.setattr(auth_manager, "authenticate", lambda _credentials: (challenge, HTTPStatus.FORBIDDEN))

    response = app.test_client().post(f"{AUTH}/login", json={"username": "alice", "session": "cookie"})

    assert (response.status_code, response.get_json()) == (HTTPStatus.FORBIDDEN, challenge)
    assert "Set-Cookie" not in response.headers


def test_a_redirect_login_is_always_redeemed_into_the_cookie(app: Flask, alice: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    with app.app_context():
        verdict, _status = BaseAuthenticator.generate_jwt(alice)

    def consume(kind: AuthTransactionKind, _handle: str) -> dict:
        assert kind is AuthTransactionKind.REDIRECT_REDEMPTION
        return {"response": verdict}

    monkeypatch.setattr(auth_api.auth_transaction_manager, "consume", consume)
    client = app.test_client()

    response = client.post(f"{AUTH}/redeem")

    assert response.get_json() == {"expires_in": 14400, "user": ALICE}
    assert _token(client) == verdict["access_token"]
    # The one-time handle goes at the same time.
    assert any(header.startswith(f"{auth_api.REDIRECT_REDEMPTION_COOKIE}=;") for header in response.headers.getlist("Set-Cookie"))


# --- using the session ----------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["/api/v1/me", "/api/v1/publish"])
@pytest.mark.parametrize("method", ["GET", "HEAD", "POST"])
def test_the_cookie_works_only_together_with_the_header(app: Flask, method: str, path: str) -> None:
    """A link, an image or another site's form sends the cookie, but it cannot send the header."""
    client = app.test_client()
    _sign_in(client)

    assert client.open(path, method=method, headers=_csrf(client)).status_code == HTTPStatus.OK
    assert client.open(path, method=method).status_code == HTTPStatus.UNAUTHORIZED
    assert client.open(path, method=method, headers={"X-CSRF-TOKEN": "guess"}).status_code == HTTPStatus.UNAUTHORIZED


def test_the_csrf_value_of_another_sign_in_does_not_fit(app: Flask) -> None:
    client, attacker = app.test_client(), app.test_client()
    _sign_in(client)
    _sign_in(attacker)

    assert client.post("/api/v1/me", headers=_csrf(attacker)).status_code == HTTPStatus.UNAUTHORIZED


def test_the_authorization_header_goes_before_the_cookie(app: Flask) -> None:
    client = app.test_client()
    _sign_in(client)

    response = client.get("/api/v1/me", headers={"Authorization": f"Bearer {_token(client)}"})

    assert response.status_code == HTTPStatus.OK  # and so no CSRF header is needed


@pytest.mark.parametrize("path", ["/api/v1/me", "/api/v1/publish"])
def test_a_browser_without_a_usable_cookie_is_told_to_sign_in_again(app: Flask, path: str) -> None:
    """Another tab may have signed out: this one then has no cookies, and must not stay on its page."""
    client = app.test_client()
    assert client.get(path).get_json()["code"] == "SESSION_INVALID"

    client.set_cookie(SESSION_COOKIE, "another.installation's.token", path="/api/")
    assert client.get(path, headers={"X-CSRF-TOKEN": "x"}).get_json()["code"] == "SESSION_INVALID"

    # A script's bad token is a plain refusal, as before.
    assert "code" not in client.get(path, headers={"Authorization": "Bearer nonsense"}).get_json()


# --- refresh, reload, sign-out --------------------------------------------------------------------


def test_a_refresh_renews_the_cookie_and_never_shows_the_token(app: Flask) -> None:
    client = app.test_client()
    _sign_in(client)
    token, csrf = _token(client), _csrf(client)

    response = client.get(f"{AUTH}/refresh", headers=csrf)

    assert response.get_json() == {"expires_in": 14400, "user": ALICE}
    assert _token(client) != token
    # The same CSRF value for the whole sign-in: requests another tab has under way still fit.
    assert _csrf(client) == csrf
    assert client.post("/api/v1/me", headers=csrf).status_code == HTTPStatus.OK


def test_a_refresh_at_the_end_of_the_session_forgets_it(app: Flask, monkeypatch: pytest.MonkeyPatch) -> None:
    client = app.test_client()
    _sign_in(client)
    monkeypatch.setattr(base_authenticator, "session_seconds_left", lambda _auth_time, _now: 60)

    response = client.get(f"{AUTH}/refresh", headers=_csrf(client))

    assert (response.status_code, response.get_json()["code"]) == (HTTPStatus.UNAUTHORIZED, "SESSION_EXPIRED")
    assert client.get_cookie(SESSION_COOKIE, path="/api/") is None
    assert client.get_cookie(CSRF_COOKIE) is None


def test_a_loaded_page_learns_of_its_session(app: Flask, alice: SimpleNamespace) -> None:
    client = app.test_client()
    assert client.get(f"{AUTH}/session").status_code == HTTPStatus.NO_CONTENT  # nobody signed in

    _sign_in(client)
    alice.get_permissions = lambda: ["PUBLISH_ACCESS", "ASSESS_ACCESS"]
    response = client.get(f"{AUTH}/session", headers=_csrf(client))

    body = response.get_json()
    assert 14390 <= body.pop("expires_in") <= 14400
    assert body == {"user": {**ALICE, "permissions": ["PUBLISH_ACCESS", "ASSESS_ACCESS"]}}  # as they are now
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("change", ["password", "disabled", "no header"])
def test_a_loaded_page_gets_no_session_that_does_not_hold(app: Flask, alice: SimpleNamespace, change: str) -> None:
    client = app.test_client()
    _sign_in(client)
    headers = {} if change == "no header" else _csrf(client)
    if change == "password":
        alice.password = "hash-2"
    elif change == "disabled":
        alice.status = "disabled"

    response = client.get(f"{AUTH}/session", headers=headers)

    assert (response.status_code, response.data) == (HTTPStatus.NO_CONTENT, b"")


@pytest.mark.parametrize("revoked", [True, False])
def test_signing_out_clears_the_cookies_even_when_the_token_cannot_be_revoked(
    app: Flask,
    monkeypatch: pytest.MonkeyPatch,
    revoked: bool,
) -> None:
    client = app.test_client()
    _sign_in(client)
    if not revoked:
        monkeypatch.setattr(TokenBlacklist, "add", classmethod(lambda *_args: 1 / 0))

    response = client.post(f"{AUTH}/logout", headers=_csrf(client))

    assert response.status_code == (HTTPStatus.OK if revoked else HTTPStatus.INTERNAL_SERVER_ERROR)
    assert client.get_cookie(SESSION_COOKIE, path="/api/") is None
    assert client.get_cookie(CSRF_COOKIE) is None


# --- other endpoints that hand out or take a token --------------------------------------------------


def test_changing_one_s_own_password_renews_the_cookie(app: Flask, alice: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    """The renewal must not become the way for a script to get at the token."""

    @app.put("/api/v1/own-account")
    @auth_manager.auth_required("PUBLISH_ACCESS")
    def change():  # noqa: ANN202
        before = config_api.session_credential(alice)
        alice.password = "hash-2"
        return config_api._own_session_renewed(alice, before)

    monkeypatch.setattr(config_api, "get_user_from_jwt", lambda: alice)
    client = app.test_client()
    _sign_in(client)
    earlier = _token(client)

    response = client.put("/api/v1/own-account", headers=_csrf(client))

    assert response.get_json() == {"expires_in": 14400, "user": ALICE}
    assert client.get("/api/v1/me", headers=_csrf(client)).status_code == HTTPStatus.OK
    with app.app_context():
        assert decode_token(_token(client))["sid"] == decode_token(earlier)["sid"]


def test_a_preview_is_requested_like_everything_else(app: Flask, monkeypatch: pytest.MonkeyPatch) -> None:
    """Its body used to carry the token, which the GUI no longer has."""
    monkeypatch.setattr(publish, "load_product", lambda _product, user, _token: ({"for": user.username}, HTTPStatus.IM_A_TEAPOT, None, None))
    SafeErrorApi(app).add_resource(publish.ProductSetPreview, "/api/v1/publish/products/preview-ticket")
    client = app.test_client()
    body = {"product": {"id": 1}}

    assert client.post("/api/v1/publish/products/preview-ticket", json=body).status_code == HTTPStatus.UNAUTHORIZED
    _sign_in(client)
    token = _token(client)
    assert client.post("/api/v1/publish/products/preview-ticket", json={**body, "jwt": token}).status_code == HTTPStatus.UNAUTHORIZED
    response = client.post("/api/v1/publish/products/preview-ticket", json=body, headers=_csrf(client))

    assert (response.status_code, response.get_json()) == (HTTPStatus.IM_A_TEAPOT, {"for": "alice"})


def test_no_endpoint_returns_an_issued_token_past_the_cookie() -> None:
    """Whatever ends in ``generate_jwt`` goes out through ``hand_over``: one that does not would show a browser its token."""
    api = Path(session_cookie.__file__).resolve().parents[1] / "api"
    issuing = ("authenticate(", "refresh(", "complete_", "generate_jwt(")
    for name in ("auth.py", "config.py"):
        tree = ast.parse((api / name).read_text())
        for function in (node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)):
            source = ast.unparse(function)
            if any(call in source for call in issuing):
                assert "session_cookie.hand_over(" in source, f"{name}: {function.name}"
