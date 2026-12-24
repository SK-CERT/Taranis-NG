"""This module contains the main application factory function."""

import os
from http import HTTPStatus
from typing import IO

from api.auth import sign_in_body_limit
from flask import Flask, Response, request
from flask_cors import CORS
from managers import (
    api_manager,
    auth_manager,
    cache_manager,
    db_manager,
    remote_manager,
    run_state_cache,
    sse_manager,
    tagcloud_manager,
)
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.middleware.proxy_fix import ProxyFix

# What a request with a body over the limit is answered with (413).
BODY_TOO_LARGE = {"error": "Request body is too large"}


def create_app() -> Flask:
    """Create and configure the Flask application.

    Returns:
        Flask: The configured Flask application instance.

    """
    app = Flask(__name__)
    app.config.from_object("config.Config")

    _trust_proxies(app)

    # Before api_manager registers its own request hook, which reads a JSON body.
    _install_body_limits(app)

    with app.app_context():
        # credentials-capable CORS must never reflect arbitrary origins (that
        # would let any website make credentialed cross-site API calls). By
        # default CORS is therefore not enabled at all - the production
        # deployment serves the GUI and the API from the same origin. A
        # development GUI on another port opts in explicitly:
        #   TARANIS_NG_CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
        # The list is parsed once in config.Config so that this grant and the
        # same-origin check on /auth/redeem always agree on who is trusted.
        cors_origins = app.config.get("CORS_ORIGINS") or []
        if cors_origins:
            CORS(app, supports_credentials=True, origins=cors_origins)

        db_manager.initialize(app)
        db_manager.create_tables()

        cache_manager.initialize(app)
        # The cached run state describes collector nodes as they were before this restart. A
        # compose restart takes them down with core, so nothing would ever report those runs
        # finishing; the nodes re-report their schedule on their next heartbeat.
        run_state_cache.clear_all()
        auth_manager.initialize(app)
        api_manager.initialize(app)
        sse_manager.initialize(app)
        remote_manager.initialize(app)
        tagcloud_manager.initialize(app)

        _install_security_headers(app)

    return app


def _trust_proxies(app: Flask) -> None:
    """Honor the X-Forwarded-* headers of the reverse proxies in front of core.

    Traefik terminates TLS and forwards to core over plain HTTP. Without this, request.scheme
    resolves to "http" and request.host to the internal address, which breaks places that build
    absolute URLs from the request (e.g. the OAuth2 redirect_uri and SAML ACS URLs, and the
    Secure flag on the login cookie).

    Every proxy appends the address it was called from to X-Forwarded-For, so the client's is as
    many entries from the end as there are proxies. The scheme, host and prefix are not lists of
    hops: Traefik passes on the value of a proxy it trusts and adds none of its own. ProxyFix
    ignores a header with fewer values than it is told to count, so counting hops there too made
    every request look like plain HTTP behind a second proxy. The last value is the right one.

    SECURITY: this trusts exactly the last TRUSTED_PROXY_HOPS proxies to have set these headers.
    The default of 1 matches the bundled single-Traefik topology. If you add another reverse
    proxy / load balancer / CDN in front, raise it to the real number of trusted hops - and never
    expose core such that a client can reach it directly, or X-Forwarded-Host/-Proto become
    spoofable and poison every request-derived URL.
    """
    hops = int(os.getenv("TRUSTED_PROXY_HOPS", "1"))
    single = min(hops, 1)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=single, x_host=single, x_prefix=single)


def _install_body_limits(app: Flask) -> None:
    """Refuse a request body over the limit before anything reads it.

    ``MAX_CONTENT_LENGTH`` (see ``config.Config``) makes Werkzeug refuse an oversized body when
    it is first read, wherever that happens: inside a handler that catches its own errors, the
    refusal would come out as that handler's error instead of a 413. So the length a request
    declares is checked here, ahead of every other hook and handler, and answered in the API's
    own error shape with nothing read. A body sent without a declared length (chunked) is
    refused while it is read, as soon as it proves longer (see ``_UndeclaredBody``).

    The sign-in endpoints, which anyone can call, get a much smaller limit of their own
    (``api.auth.sign_in_body_limit``), never a larger one than the application's.
    """

    @app.before_request
    def limit_request_body() -> tuple[dict, HTTPStatus] | None:
        limit = request.max_content_length
        sign_in_limit = sign_in_body_limit(request.path)
        if sign_in_limit is not None:
            limit = sign_in_limit if limit is None else min(limit, sign_in_limit)
            request.max_content_length = limit
        if limit is None:
            return None
        declared = request.content_length
        if declared is None:
            # Only a server that ends the body itself (gunicorn does) lets Werkzeug read one
            # without a declared length; otherwise there is nothing to read.
            if "wsgi.input_terminated" in request.environ:
                request.environ["wsgi.input"] = _UndeclaredBody(request.environ["wsgi.input"], limit)
            return None
        if declared > limit:
            return dict(BODY_TOO_LARGE), HTTPStatus.REQUEST_ENTITY_TOO_LARGE
        return None

    @app.errorhandler(RequestEntityTooLarge)
    def body_too_large(_error: RequestEntityTooLarge) -> tuple[dict, HTTPStatus]:
        return dict(BODY_TOO_LARGE), HTTPStatus.REQUEST_ENTITY_TOO_LARGE


class _UndeclaredBody:
    """The body of a request that declares no length (chunked), refused once it proves too long.

    Werkzeug stops reading such a body at ``max_content_length`` and hands on what it has: a
    handler would take the first part of an oversized upload for all of it, and a cut-off JSON
    body would be answered as malformed. This reader looks one byte past the limit instead and
    answers 413 when there is one.
    """

    def __init__(self, stream: IO[bytes], limit: int) -> None:
        """Wrap the server's input stream.

        Args:
            stream (IO[bytes]): The ``wsgi.input`` of the request.
            limit (int): The most bytes the body may have.
        """
        self._stream = stream
        self._left = limit
        self._too_long = False

    def read(self, size: int | None = -1) -> bytes:
        """Read up to ``size`` bytes of the body, never past the limit.

        Args:
            size (int | None): The most bytes to return; all that the limit allows when negative or None.

        Returns:
            bytes: The bytes read; empty at the end of the body.

        Raises:
            RequestEntityTooLarge: When the body goes on after the limit.
        """
        if size is None or size < 0 or size > self._left:
            size = self._left
        data = self._stream.read(size) if size else b""
        self._left -= len(data)
        if self._left <= 0 and not self._too_long:
            self._too_long = bool(self._stream.read(1))
        if self._too_long:
            raise _BodyTooLarge
        return data


class _BodyTooLarge(RequestEntityTooLarge):
    """The 413 of a body that proved too long while it was read, in the API's own error shape."""

    @property
    def data(self) -> dict:
        """What flask-restful answers with, for an error raised in one of its resources: an exception's ``data``."""
        return dict(BODY_TOO_LARGE)


def _install_security_headers(app: Flask) -> None:
    """Attach conservative security headers to every API response.

    The API serves JSON (not documents), so the browser-facing hardeners that
    apply are: content-type sniffing off, framing off, referrer minimisation.
    CSP here is defense-in-depth for any HTML the API does return (error
    pages, JSON echoed in browsers): a restrictive default-src blocks script
    injection in them. Traefik appends HSTS at the TLS edge.

    Rendered product previews are the exception, and there are two of them:

    * HTML previews run the presenter's own template, which owns its styling
      but runs no script. The templates are written by administrators, but
      the values they print are typed in by analysts, and one value printed
      unescaped into a script once ran in the browser of whoever previewed the
      product. The shipped templates carry no script any more (the charts of
      template_osint.html are SVG drawn by the presenter), so the policy has
      no ``script-src`` and sandboxes the document without ``allow-scripts``:
      no script runs, the document gets an opaque origin of its own, cannot
      read the GUI's storage (the session token) and cannot call the API as
      the viewer, whatever a template lets through. A link cannot open a new
      tab either (no ``allow-popups``), and the policy still denies loading
      anything over the network, framing, and form submission. A template that
      still relies on a script - a customised one, or an old copy kept in the
      presenters' templates volume - previews without what the script drew.
    * Non-HTML previews (PDF above all) are handed to a browser's built-in
      viewer. ``default-src 'none'`` also zeroes ``object-src``, which has
      historically kept those viewers from rendering, so previews that are not
      HTML get no CSP rather than a policy that might silently blank them.
    """
    preview_prefix = "/api/v1/publish/products/preview/"

    @app.after_request
    def set_security_headers(response: Response) -> Response:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        # A handler that set its own frame-ancestors decides who may frame it; X-Frame-Options
        # beside it is ignored by browsers, and Firefox reports that in the framed page's console.
        if "frame-ancestors" not in response.headers.get("Content-Security-Policy", ""):
            response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")

        # One hook decides the CSP outright. Splitting this across two
        # after_request handlers worked only because Flask runs them in reverse
        # registration order, which is far too subtle a thing to rely on.
        if request.path.startswith(preview_prefix):
            if response.mimetype == "text/html":
                response.headers.setdefault(
                    "Content-Security-Policy",
                    "default-src 'none'; "
                    "style-src 'unsafe-inline' 'self'; "
                    "img-src data: 'self'; "
                    "font-src data: 'self'; "
                    "frame-ancestors 'none'; "
                    "form-action 'none'; "
                    "sandbox",
                )
            return response

        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'none'; frame-ancestors 'none'",
        )
        return response
