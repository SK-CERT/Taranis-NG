"""The WordPress publisher reports what WordPress answered.

It used to send the post and return success without looking at the answer, so a wrong
application password, a user who may not post, or a site that redirected the request all
showed the product as published. No WordPress site is asked here: ``requests.post`` is replaced.
"""

from __future__ import annotations

import base64
import types
from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from publishers.wordpress_publisher import WORDPRESSPublisher

from publishers import wordpress_publisher

if TYPE_CHECKING:
    from collections.abc import Callable


POSTS_URL = "https://blog.example.org/index.php/wp-json/wp/v2/posts"


def answer(status: int, reason: str, method: str = "POST", url: str = POSTS_URL) -> object:
    """What ``requests.post`` returns: the last response, and the request that got it."""
    request = types.SimpleNamespace(method=method)
    return types.SimpleNamespace(status_code=status, reason=reason, ok=status < HTTPStatus.BAD_REQUEST, url=url, request=request)


@pytest.fixture
def wordpress(monkeypatch: pytest.MonkeyPatch, publisher_input: Callable[..., object]) -> Callable[[object], tuple]:
    """Publish to a WordPress site that gives a set answer; returns the result and what was sent."""

    def _publish(response: object) -> tuple[dict, HTTPStatus, list[dict]]:
        sent: list[dict] = []

        def post(url: str, **kwargs: object) -> object:
            sent.append({"url": url, **kwargs})
            return response

        monkeypatch.setattr(wordpress_publisher.requests, "post", post)
        channel = publisher_input(WP_USER="editor", WP_PYTHON_APP_SECRET="app-secret-value", WP_URL="https://blog.example.org")
        body, status = WORDPRESSPublisher().publish(channel)
        return body, status, sent

    return _publish


def test_a_created_post_is_a_success(wordpress: Callable) -> None:
    body, status, sent = wordpress(answer(201, "Created"))

    assert (body, status) == ({}, HTTPStatus.OK)
    (request,) = sent
    assert request["url"] == POSTS_URL
    assert request["json"]["content"] == '{"report": "test"}'
    assert request["json"]["status"] == "publish"
    assert request["headers"] == {"Authorization": "Basic " + base64.b64encode(b"editor:app-secret-value").decode()}
    assert request["timeout"] == 30


@pytest.mark.parametrize(
    ("code", "reason"),
    [(401, "Unauthorized"), (403, "Forbidden"), (404, "Not Found"), (500, "Internal Server Error"), (503, "Service Unavailable")],
)
def test_a_refusal_is_reported_as_a_failure(wordpress: Callable, code: int, reason: str) -> None:
    body, status, _sent = wordpress(answer(code, reason))

    assert status == HTTPStatus.INTERNAL_SERVER_ERROR
    assert body == {"error": f"WordPress answered {code} {reason}"}
    assert "app-secret-value" not in repr(body)


def test_a_redirect_followed_without_the_post_is_reported_as_a_failure(wordpress: Callable) -> None:
    # http to https: requests follows it with a GET, which lists the posts and answers 200.
    redirected = answer(200, "OK", method="GET", url="https://www.blog.example.org/index.php/wp-json/wp/v2/posts")

    body, status, _sent = wordpress(redirected)

    assert status == HTTPStatus.INTERNAL_SERVER_ERROR
    assert body == {
        "error": (
            "WordPress redirected the request to https://www.blog.example.org/index.php/wp-json/wp/v2/posts "
            "and no post was created; set WP_URL to the address the site answers at"
        ),
    }


def test_a_site_that_cannot_be_reached_is_still_a_failure(monkeypatch: pytest.MonkeyPatch, publisher_input: Callable[..., object]) -> None:
    def post(*_args: object, **_kwargs: object) -> None:
        message = "connection refused"
        raise wordpress_publisher.requests.ConnectionError(message)

    monkeypatch.setattr(wordpress_publisher.requests, "post", post)
    channel = publisher_input(WP_USER="editor", WP_PYTHON_APP_SECRET="app-secret-value", WP_URL="https://blog.example.org")

    body, status = WORDPRESSPublisher().publish(channel)

    assert (body, status) == ({"error": "connection refused"}, HTTPStatus.INTERNAL_SERVER_ERROR)
