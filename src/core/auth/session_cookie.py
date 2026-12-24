"""The session of a browser: its access token in an HttpOnly cookie, where no script can read it.

The GUI kept the token in localStorage. Any script that got into the page could read it there, send
it elsewhere and use it until the session ended. In the cookie it is out of reach: such a script can
still act while the page is open, but it cannot take the session with it. So a browser that asks for
the cookie never gets the token in a response, whichever endpoint issues it.

A browser adds its cookies to every request, also to one another site, a link in a news item or an
image made it send. The cookie alone therefore authenticates nothing, not even a read: the request
must repeat the value of a second, readable cookie in the ``X-CSRF-TOKEN`` header, which only a page
of this origin can do. That keeps what the ``Authorization`` header gave.

Scripts are not affected: they sign in as before and send ``Authorization: Bearer <token>``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from http import HTTPStatus

    from flask import Flask, Response

import hashlib
import hmac

from config import Config
from flask import make_response, request
from flask_jwt_extended import get_csrf_token, get_jwt_request_location

SESSION_COOKIE = "taranis_session"
# The GUI reads this one by its name (src/gui/src/services/api_service.ts).
CSRF_COOKIE = "taranis_csrf"
# Core's API only: the GUI's own files and the event stream do not need the token.
SESSION_COOKIE_PATH = "/api/"
# The claim flask-jwt-extended compares with the header.
CSRF_CLAIM = "csrf"


def configure(app: Flask) -> None:
    """Accept the token from the cookie as well as from the ``Authorization`` header, which goes first.

    Args:
        app (Flask): The application, before its ``JWTManager`` handles a request.
    """
    app.config.update(
        JWT_TOKEN_LOCATION=["headers", "cookies"],
        JWT_ACCESS_COOKIE_NAME=SESSION_COOKIE,
        JWT_COOKIE_CSRF_PROTECT=True,
        # Reads too: some GET endpoints change something, and downloads must not open from a link.
        JWT_CSRF_METHODS=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"],
    )


def csrf_token(session_id: str) -> str:
    """The CSRF value of a sign-in: the same for all its tokens.

    With one per token, a refresh in one tab would fail the requests another tab has under way.
    """
    return hmac.new(str(Config.JWT_SECRET_KEY).encode(), f"csrf:{session_id}".encode(), hashlib.sha256).hexdigest()


def requested() -> bool:
    """Whether a sign-in request asks for the cookie (``"session": "cookie"``) instead of the token."""
    body = request.get_json(silent=True)
    return isinstance(body, dict) and body.get("session") == "cookie"


def in_use() -> bool:
    """Whether this request was authenticated by the cookie."""
    return get_jwt_request_location() == "cookies"


def hand_over(result: tuple[dict, HTTPStatus], *, as_cookie: bool) -> Response | tuple[dict, HTTPStatus]:
    """Answer with an issued token the way the client keeps it.

    Args:
        result (tuple): The body and status of a sign-in step, a refresh or a renewal.
        as_cookie (bool): Move the token from the body into the cookie.

    Returns:
        Response | tuple: ``result`` as it is without a token, or for a client that keeps the token
            itself; otherwise the rest of the body, with the cookies.
    """
    body, status = result
    token = body.get("access_token")
    if not as_cookie or not token:
        return result
    response = make_response({key: value for key, value in body.items() if key != "access_token"}, status)
    lifetime = body["expires_in"]
    _set(response, SESSION_COOKIE, token, max_age=lifetime)
    _set(response, CSRF_COOKIE, get_csrf_token(token), max_age=lifetime)
    response.headers["Cache-Control"] = "no-store"
    return response


def clear(response: Response) -> None:
    """Make the browser forget its session."""
    _set(response, SESSION_COOKIE, "", max_age=0)
    _set(response, CSRF_COOKIE, "", max_age=0)


def _set(response: Response, name: str, value: str, *, max_age: int) -> None:
    """Set one of the two cookies.

    ``Secure`` follows the request (ProxyFix reflects the proxy's ``X-Forwarded-Proto``), so plain-HTTP
    local and end-to-end runs work too. ``SameSite=Strict``: no request that another site started
    carries them.
    """
    is_session = name == SESSION_COOKIE
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        secure=request.is_secure,
        httponly=is_session,
        samesite="Strict",
        path=SESSION_COOKIE_PATH if is_session else "/",
    )
