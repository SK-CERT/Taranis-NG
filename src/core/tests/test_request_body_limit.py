"""A request body over the limit is refused with 413 before anything reads it.

Core had no limit at all: ``POST /api/v1/auth/login`` parsed whatever arrived, and so did the
request hook that looks at every JSON body. There is now an application-wide limit
(``MAX_CONTENT_LENGTH``) and a much smaller one for the sign-in endpoints, which anyone can
call. The SAML assertion consumer keeps the allowance it gives itself.
"""

from __future__ import annotations

import io
import json
from http import HTTPStatus
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from api import auth
from app import _install_body_limits
from flask import Flask, request
from managers import api_manager, auth_manager, auth_transaction_manager, log_manager

if TYPE_CHECKING:
    from collections.abc import Buffer

    from werkzeug.test import TestResponse

APP_LIMIT = 1024 * 1024
LOGIN = "/api/v1/auth/login"
ACS = "/api/v1/auth/saml/corporate/acs"
TOO_LARGE = {"error": "Request body is too large"}


class _Body(io.BytesIO):
    """A request body that counts what is read from it."""

    def __init__(self, data: bytes) -> None:
        super().__init__(data)
        self.bytes_read = 0

    def read(self, size: int | None = -1, /) -> bytes:
        chunk = super().read(size)
        self.bytes_read += len(chunk)
        return chunk

    def readinto(self, buffer: Buffer, /) -> int:
        count = super().readinto(buffer)
        self.bytes_read += count
        return count

    def readline(self, size: int | None = -1, /) -> bytes:
        line = super().readline(size)
        self.bytes_read += len(line)
        return line

    def close(self) -> None:
        """Stay readable: the test client closes the stream it was given."""


def _login_json(size: int) -> bytes:
    """A login body of exactly ``size`` bytes."""
    body = {"username": "alice", "password": "correct horse", "padding": ""}
    body["padding"] = "x" * (size - len(json.dumps(body)))
    return json.dumps(body).encode()


@pytest.fixture
def logins(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """The credentials that reached the authentication manager."""
    seen: list[dict] = []

    def authenticate(credentials: dict) -> tuple[dict, HTTPStatus]:
        seen.append(dict(credentials))
        return {"access_token": "jwt"}, HTTPStatus.OK

    monkeypatch.setattr(auth_manager, "authenticate", authenticate)
    return seen


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch, logins: list[dict]) -> Flask:  # noqa: ARG001 - the login endpoint needs its stub
    """The sign-in routes and one ordinary endpoint, behind the hooks in the order create_app installs them."""
    application = Flask(__name__)
    application.config["MAX_CONTENT_LENGTH"] = APP_LIMIT
    _install_body_limits(application)
    application.before_request(api_manager._reject_scalar_json_body)
    auth.initialize(api_manager.SafeErrorApi(application))

    @application.post("/api/v1/import")
    def take_import() -> dict:
        return {"bytes": len(request.get_data())}

    # The access log of a public endpoint reads the body, as log_manager.store_record does.
    monkeypatch.setattr(auth_manager.log_manager, "store_activity", lambda *_args, **_kwargs: request.data)
    monkeypatch.setattr(auth_manager, "get_saml_authenticator", lambda _slug: None)
    monkeypatch.setattr(auth_transaction_manager, "consume", lambda _kind, _handle: None)
    return application


def _post(app: Flask, path: str, body: bytes, content_type: str = "application/json", **kwargs: object) -> tuple[TestResponse, _Body]:
    stream = _Body(body)
    response = app.test_client().post(path, input_stream=stream, content_type=content_type, **kwargs)
    return response, stream


def test_a_login_within_the_limit_works(app: Flask, logins: list[dict]) -> None:
    response, _stream = _post(app, LOGIN, _login_json(auth.MAX_SIGN_IN_BODY_BYTES))

    assert (response.status_code, response.json) == (HTTPStatus.OK, {"access_token": "jwt"})
    assert [(login["username"], login["password"]) for login in logins] == [("alice", "correct horse")]


def test_a_login_over_the_limit_is_refused_unread(app: Flask, logins: list[dict]) -> None:
    response, stream = _post(app, LOGIN, _login_json(auth.MAX_SIGN_IN_BODY_BYTES + 1))

    assert (response.status_code, response.json) == (HTTPStatus.REQUEST_ENTITY_TOO_LARGE, TOO_LARGE)
    assert stream.bytes_read == 0
    assert logins == []


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/auth/mfa/totp",
        "/api/v1/auth/mfa/totp/enroll",
        "/api/v1/auth/mfa/webauthn/enroll",
        "/api/v1/auth/mfa/webauthn/begin",
        "/api/v1/auth/mfa/webauthn/finish",
        "/api/v1/auth/webauthn/login/begin",
        "/api/v1/auth/webauthn/login/finish",
        "/api/v1/auth/redeem",
        "/api/v1/auth/logout",
        "/api/v1/auth/no-such-endpoint",
    ],
)
def test_every_sign_in_endpoint_has_the_small_limit(app: Flask, path: str) -> None:
    response, stream = _post(app, path, _login_json(auth.MAX_SIGN_IN_BODY_BYTES + 1))

    assert (response.status_code, response.json) == (HTTPStatus.REQUEST_ENTITY_TOO_LARGE, TOO_LARGE)
    assert stream.bytes_read == 0


def _post_chunked(app: Flask, path: str, body: bytes, content_type: str = "application/json") -> tuple[TestResponse, _Body]:
    """Post a body that declares no length, as gunicorn hands on a chunked one."""
    return _post(
        app,
        path,
        body,
        content_type=content_type,
        headers={"Transfer-Encoding": "chunked"},
        environ_overrides={"wsgi.input_terminated": True},
    )


def test_a_login_without_a_declared_length_is_refused_once_it_proves_too_long(app: Flask, logins: list[dict]) -> None:
    response, stream = _post_chunked(app, LOGIN, _login_json(4 * auth.MAX_SIGN_IN_BODY_BYTES))

    assert (response.status_code, response.json) == (HTTPStatus.REQUEST_ENTITY_TOO_LARGE, TOO_LARGE)
    assert stream.bytes_read == auth.MAX_SIGN_IN_BODY_BYTES + 1  # the limit, and the one byte that proves there is more
    assert logins == []


def test_a_login_without_a_declared_length_works_up_to_the_limit(app: Flask, logins: list[dict]) -> None:
    response, _stream = _post_chunked(app, LOGIN, _login_json(auth.MAX_SIGN_IN_BODY_BYTES))

    assert (response.status_code, response.json) == (HTTPStatus.OK, {"access_token": "jwt"})
    assert [login["username"] for login in logins] == ["alice"]


def test_an_upload_without_a_declared_length_is_refused_not_cut_off(app: Flask) -> None:
    """Werkzeug alone would hand the handler the first ``MAX_CONTENT_LENGTH`` bytes as the whole upload."""
    response, stream = _post_chunked(app, "/api/v1/import", b"x" * (APP_LIMIT + 10), content_type="application/octet-stream")

    assert (response.status_code, response.json) == (HTTPStatus.REQUEST_ENTITY_TOO_LARGE, TOO_LARGE)
    assert stream.bytes_read == APP_LIMIT + 1

    response, _stream = _post_chunked(app, "/api/v1/import", b"x" * APP_LIMIT, content_type="application/octet-stream")

    assert (response.status_code, response.json) == (HTTPStatus.OK, {"bytes": APP_LIMIT})


def test_other_endpoints_take_what_the_application_limit_allows(app: Flask) -> None:
    body = b"x" * APP_LIMIT

    response, _stream = _post(app, "/api/v1/import", body, content_type="application/octet-stream")

    assert (response.status_code, response.json) == (HTTPStatus.OK, {"bytes": APP_LIMIT})


@pytest.mark.parametrize("content_type", ["application/json", "application/octet-stream", "multipart/form-data; boundary=x"])
def test_a_body_over_the_application_limit_is_refused_unread(app: Flask, content_type: str) -> None:
    response, stream = _post(app, "/api/v1/import", b"[" + b"1," * (APP_LIMIT // 2) + b"1]", content_type=content_type)

    assert (response.status_code, response.json) == (HTTPStatus.REQUEST_ENTITY_TOO_LARGE, TOO_LARGE)
    assert stream.bytes_read == 0


def test_the_saml_endpoint_keeps_its_own_allowance(app: Flask) -> None:
    """An assertion is far larger than a login; the form is read (by the access log first) and handled."""
    form = b"RelayState=state&SAMLResponse=" + b"A" * (4 * auth.MAX_SIGN_IN_BODY_BYTES)

    response, stream = _post(app, ACS, form, content_type="application/x-www-form-urlencoded")

    assert (response.status_code, response.json) == (HTTPStatus.UNAUTHORIZED, {"error": "Invalid state"})
    assert stream.bytes_read == len(form)


def test_the_saml_endpoint_refuses_more_than_its_allowance_unread(app: Flask, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth.saml_authenticator, "MAX_SAML_FORM_BYTES", 128 * 1024)
    form = b"RelayState=state&SAMLResponse=" + b"A" * (128 * 1024)

    response, stream = _post(app, ACS, form, content_type="application/x-www-form-urlencoded")

    assert (response.status_code, response.json) == (HTTPStatus.REQUEST_ENTITY_TOO_LARGE, TOO_LARGE)
    assert stream.bytes_read == 0


def test_a_sign_in_limit_never_exceeds_the_application_limit(app: Flask, logins: list[dict]) -> None:
    app.config["MAX_CONTENT_LENGTH"] = 512

    response, stream = _post(app, LOGIN, _login_json(513))

    assert response.status_code == HTTPStatus.REQUEST_ENTITY_TOO_LARGE
    assert stream.bytes_read == 0
    assert logins == []


@pytest.mark.parametrize(
    ("path", "limit"),
    [
        ("/api/v1/auth/login", auth.MAX_SIGN_IN_BODY_BYTES),
        ("/api/v1/auth/mfa/webauthn/enroll", auth.MAX_SIGN_IN_BODY_BYTES),
        ("/api/v1/auth/saml/corporate/acs", auth.saml_authenticator.MAX_SAML_FORM_BYTES),
        ("/api/v1/auth/saml/corporate/login", auth.MAX_SIGN_IN_BODY_BYTES),
        ("/api/v1/auth/oauth/acs", auth.MAX_SIGN_IN_BODY_BYTES),
        ("/api/v1/assess/news-items", None),
        ("/api/v1/authors", None),
    ],
)
def test_which_paths_are_sign_in_endpoints(path: str, limit: int | None) -> None:
    assert auth.sign_in_body_limit(path) == limit


def test_the_sign_in_limit_is_far_below_the_saml_allowance() -> None:
    assert auth.MAX_SIGN_IN_BODY_BYTES * 16 < auth.saml_authenticator.MAX_SAML_FORM_BYTES


# ── before the caller is known, only a short body is parsed or logged ──────────────


def _scalar_json(size: int) -> bytes:
    """A JSON body of exactly ``size`` bytes that is one bare string."""
    return json.dumps("x" * (size - 2)).encode()


def test_a_long_json_body_is_not_parsed_before_authentication(app: Flask) -> None:
    # The hook that refuses a bare string or number runs ahead of authentication, on every
    # endpoint: it used to parse whatever arrived, up to the application limit.
    with app.test_request_context(
        "/api/v1/import",
        method="POST",
        input_stream=(stream := _Body(_scalar_json(api_manager.PRE_AUTH_JSON_BYTES + 1))),
        content_type="application/json",
        content_length=api_manager.PRE_AUTH_JSON_BYTES + 1,
    ):
        assert api_manager._reject_scalar_json_body() is None
        assert stream.bytes_read == 0


def test_a_short_scalar_json_body_is_still_refused_before_authentication(app: Flask) -> None:
    response, _stream = _post(app, "/api/v1/import", _scalar_json(api_manager.PRE_AUTH_JSON_BYTES))

    assert (response.status_code, response.json) == (HTTPStatus.BAD_REQUEST, {"error": "The request body must be a JSON object"})


def test_a_json_body_sent_in_chunks_is_not_parsed_before_authentication(app: Flask) -> None:
    with app.test_request_context(
        "/api/v1/import",
        method="POST",
        input_stream=(stream := _Body(b'"text"')),
        content_type="application/json",
        headers={"Transfer-Encoding": "chunked"},
        environ_overrides={"wsgi.input_terminated": True},
    ):
        assert request.content_length is None
        assert api_manager._reject_scalar_json_body() is None
        assert stream.bytes_read == 0


@pytest.mark.parametrize(
    ("declared", "headers", "logged"),
    [
        (log_manager._LOGGED_BODY_BYTES + 1, {}, f"<application/json body, {log_manager._LOGGED_BODY_BYTES + 1} bytes>"),
        (None, {"Transfer-Encoding": "chunked"}, "<application/json body, sent in chunks>"),
    ],
)
def test_a_long_body_is_described_in_the_log_not_read(app: Flask, declared: int | None, headers: dict, logged: str) -> None:
    # The log keeps 4 kB of a body. It is written for refused requests too (a failed sign-in, a
    # bad token), so reading all of a long body for it is something anyone could ask for.
    with app.test_request_context(
        "/api/v1/import",
        method="POST",
        input_stream=(stream := _Body(_scalar_json(declared or 64))),
        content_type="application/json",
        content_length=declared,
        headers=headers,
        environ_overrides={"wsgi.input_terminated": True},
    ):
        assert log_manager._request_body_for_log() == logged
        assert stream.bytes_read == 0


def test_a_short_body_and_a_request_without_one_are_logged_as_before(app: Flask) -> None:
    body = b'{"title": "Advisory"}'
    with app.test_request_context("/api/v1/import", method="POST", data=body, content_type="application/json"):
        assert log_manager._request_body_for_log() == body
    with app.test_request_context("/api/v1/import", method="GET"):
        assert log_manager._request_body_for_log() == b""


# ── a long scalar body is refused once its sender is known ─────────────────────────


@pytest.fixture
def signed_in(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """A JWT request of an account holding ASSESS_UPDATE; returns the bodies that reached the endpoint."""
    role = SimpleNamespace(permissions=[SimpleNamespace(id="ASSESS_UPDATE")])
    account = SimpleNamespace(id=7, username="alice", permissions=[], roles=[role])
    monkeypatch.setattr(auth_manager, "uses_api_key", lambda: False)
    monkeypatch.setattr(auth_manager, "get_user_from_jwt_token", lambda: account)
    for name in ("store_user_activity", "store_user_auth_error_activity", "store_auth_error_activity"):
        monkeypatch.setattr(auth_manager.log_manager, name, lambda *_args, **_kwargs: None)
    return []


def _update(app: Flask, reached: list[object], method: str, body: bytes) -> tuple:
    @auth_manager.auth_required("ASSESS_UPDATE")
    def endpoint() -> tuple[str, HTTPStatus]:
        reached.append(request.json)
        return "saved", HTTPStatus.OK

    with app.test_request_context("/api/v1/import", method=method, data=body, content_type="application/json"):
        return endpoint()


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH"])
def test_a_long_scalar_json_body_is_refused_after_authentication(app: Flask, signed_in: list[object], method: str) -> None:
    # Too long for the check ahead of authentication, so it is made where the body is first
    # parsed for a known sender. The endpoint, which would call .get() on it, is not reached.
    answer = _update(app, signed_in, method, _scalar_json(api_manager.PRE_AUTH_JSON_BYTES + 1))

    assert answer == ({"error": "The request body must be a JSON object"}, HTTPStatus.BAD_REQUEST)
    assert signed_in == []


def test_a_long_json_object_reaches_the_endpoint(app: Flask, signed_in: list[object]) -> None:
    body = json.dumps({"review": "x" * api_manager.PRE_AUTH_JSON_BYTES}).encode()

    assert _update(app, signed_in, "PUT", body) == ("saved", HTTPStatus.OK)
    assert [list(reached) for reached in signed_in] == [["review"]]
