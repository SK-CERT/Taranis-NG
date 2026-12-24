"""What core believes of the X-Forwarded-* headers, by the number of proxies in front of it (app._trust_proxies)."""

from __future__ import annotations

import pytest
from app import _trust_proxies
from flask import Flask, request

CLIENT = "198.51.100.7"
FRONT_PROXY = "192.0.2.1"
TRAEFIK = "172.18.0.2"


def _seen(headers: dict[str, str]) -> dict[str, object]:
    """What a view sees of a request that Traefik forwards to core with these headers."""
    app = Flask(__name__)
    _trust_proxies(app)

    @app.get("/seen")
    def seen() -> dict:
        return {"ip": request.remote_addr, "url": f"{request.scheme}://{request.host}", "secure": request.is_secure}

    return app.test_client().get("/seen", headers={"Host": "core", **headers}, environ_base={"REMOTE_ADDR": TRAEFIK}).get_json()


@pytest.mark.parametrize(
    ("hops", "forwarded_for"),
    [
        (None, CLIENT),  # not set: the bundled Traefik alone
        ("1", CLIENT),
        ("2", f"{CLIENT}, {FRONT_PROXY}"),
        ("2", f"10.0.0.5, {CLIENT}, {FRONT_PROXY}"),  # the client sent an address of its own
    ],
)
def test_client_scheme_and_host_are_right_behind_one_proxy_and_behind_two(
    monkeypatch: pytest.MonkeyPatch,
    hops: str | None,
    forwarded_for: str,
) -> None:
    """Only the address is a list of hops: behind two proxies core took the scheme for http and the host for its own."""
    if hops is None:
        monkeypatch.delenv("TRUSTED_PROXY_HOPS", raising=False)
    else:
        monkeypatch.setenv("TRUSTED_PROXY_HOPS", hops)

    seen = _seen({"X-Forwarded-For": forwarded_for, "X-Forwarded-Proto": "https", "X-Forwarded-Host": "taranis.example.org"})

    assert seen == {"ip": CLIENT, "url": "https://taranis.example.org", "secure": True}


def test_the_last_value_counts_when_a_proxy_appends_to_what_the_client_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "2")

    seen = _seen(
        {
            "X-Forwarded-For": f"{CLIENT}, {FRONT_PROXY}",
            "X-Forwarded-Proto": "http, https",
            "X-Forwarded-Host": "evil.example, taranis.example.org",
        },
    )

    assert seen["url"] == "https://taranis.example.org"


def test_without_a_proxy_no_header_is_believed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "0")

    seen = _seen({"X-Forwarded-For": CLIENT, "X-Forwarded-Proto": "https", "X-Forwarded-Host": "evil.example"})

    assert seen == {"ip": TRAEFIK, "url": "http://core", "secure": False}
