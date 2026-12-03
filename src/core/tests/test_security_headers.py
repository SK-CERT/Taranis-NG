"""Response headers the core API attaches to every reply.

The hardening pass added these but nothing pinned them, so a refactor could
drop a header (or the whole CSP branch for previews) without a test noticing.
"""

from __future__ import annotations

import pytest
from app import _install_security_headers
from flask import Flask, Response


@pytest.fixture
def client() -> Flask:
    """A minimal app carrying only the header hook and the routes it branches on."""
    app = Flask(__name__)

    @app.route("/api/v1/assess/news-items")
    def json_route() -> tuple[dict, int]:
        return {"ok": True}, 200

    @app.route("/api/v1/publish/products/preview/<token>")
    def preview_route(token: str) -> Response:
        mime = {"html": "text/html", "pdf": "application/pdf"}[token]
        return Response(b"body", mimetype=mime)

    _install_security_headers(app)
    return app.test_client()


def test_json_responses_carry_the_strict_policy(client: Flask) -> None:
    headers = client.get("/api/v1/assess/news-items").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert headers["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"


def test_html_preview_keeps_its_own_styling_and_runs_no_script(client: Flask) -> None:
    # The template owns its styling. It runs no script: the shipped templates carry none (the
    # charts of template_osint.html are SVG drawn by the presenter), so there is no script-src
    # and scripts fall back to default-src 'none'.
    csp = client.get("/api/v1/publish/products/preview/html").headers["Content-Security-Policy"]
    assert "style-src 'unsafe-inline' 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "default-src 'none'" in csp  # network loads stay blocked
    assert "script-src" not in csp


def test_html_preview_is_sandboxed_away_from_the_gui(client: Flask) -> None:
    # The preview is served from the GUI's origin, and the GUI keeps the session token in
    # localStorage. A value printed unescaped into a template's script ran as the viewer.
    # Sandboxed without allow-same-origin, the document gets an origin of its own: no storage
    # of the GUI, no API calls as the viewer.
    csp = client.get("/api/v1/publish/products/preview/html").headers["Content-Security-Policy"]
    sandbox = next(directive.split() for directive in csp.split(";") if directive.strip().startswith("sandbox"))
    assert "allow-same-origin" not in sandbox
    assert "allow-top-navigation" not in sandbox
    assert "allow-forms" not in sandbox
    # Nor does anything in it run or open a window of its own.
    assert "allow-scripts" not in sandbox
    assert "allow-popups" not in sandbox


def test_non_html_preview_gets_no_csp(client: Flask) -> None:
    # default-src 'none' also zeroes object-src, which can stop a browser's
    # built-in PDF viewer from rendering the response at all.
    response = client.get("/api/v1/publish/products/preview/pdf")
    assert "Content-Security-Policy" not in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"  # the rest still applies


def test_a_handler_set_policy_is_not_overwritten() -> None:
    # setdefault, not assignment: a route that knows better keeps its own policy
    app = Flask(__name__)

    @app.route("/api/v1/anything")
    def route() -> Response:
        return Response(b"{}", mimetype="application/json", headers={"Content-Security-Policy": "default-src 'self'"})

    _install_security_headers(app)
    assert app.test_client().get("/api/v1/anything").headers["Content-Security-Policy"] == "default-src 'self'"


def test_a_handler_set_frame_ancestors_gets_no_x_frame_options() -> None:
    # Beside frame-ancestors it is ignored, and Firefox says so in the framed page's console.
    app = Flask(__name__)

    @app.route("/api/v1/page")
    def route() -> Response:
        return Response(b"<p></p>", mimetype="text/html", headers={"Content-Security-Policy": "default-src 'none'; frame-ancestors 'self'"})

    _install_security_headers(app)
    headers = app.test_client().get("/api/v1/page").headers
    assert "X-Frame-Options" not in headers
    assert headers["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'self'"
