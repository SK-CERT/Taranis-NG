"""The HTTP client of a GCVE instance: what it says when it fails, how long it waits, what it reads.

- A stored API key never shows in an error: the sync state and the provider list repeat errors.
- Waiting for another attempt is for the pull. A request somebody waits for asks once, and no
  attempt is followed by a wait that leads nowhere.
- ``Retry-After`` is the instance's say: it is not passed to ``time.sleep`` unchecked.
- An answer with numbers JSON does not have (NaN, Infinity) is read without them.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
import requests
from managers.gcve import client as client_module
from managers.gcve.client import GcveClient, GcveError, client_for

API = "https://db.example.org/api/"


class Response:
    """A streamed answer: a status, headers and a body."""

    def __init__(self, body: bytes = b"{}", status: int = 200, headers: dict | None = None) -> None:
        """Serve the body in chunks."""
        self.body = body
        self.status_code = status
        self.headers = headers or {}

    def __enter__(self) -> Response:  # noqa: PYI034 - a stand-in, never subclassed
        """Open the response."""
        return self

    def __exit__(self, *args: object) -> None:
        """Close it."""

    def iter_content(self, chunk_size: int) -> list[bytes]:
        """The body in chunks."""
        return [self.body[start : start + chunk_size] for start in range(0, len(self.body), chunk_size)]


@pytest.fixture
def slept(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The waits the client asked for, none of which is taken."""
    waits: list[float] = []
    monkeypatch.setattr(client_module.time, "sleep", waits.append)
    return waits


def answering(client: GcveClient, monkeypatch: pytest.MonkeyPatch, answers: list[object]) -> list[dict]:
    """Make the client's session give these answers in turn (an exception is raised); returns the requests sent."""
    sent: list[dict] = []

    def request(method: str, url: str, **kwargs: object) -> Response:
        sent.append({"method": method, "url": url, **kwargs})
        answer = answers[min(len(sent), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(client.session, "request", request)
    return sent


# --- the API key in errors ----------------------------------------------------------------


def test_an_api_key_with_a_line_break_is_not_quoted_in_the_error(slept: list[float]) -> None:
    # requests refuses the header and quotes its value in the error; nothing is sent.
    key = "first-half-of-the-key\nsecond-half-of-the-key"
    client = GcveClient(API, api_key=key)
    with pytest.raises(GcveError) as caught:
        client.sources()
    text = str(caught.value)
    assert "first-half" not in text
    assert "second-half" not in text
    assert "API key" in text
    # Neither as the cause: logging the error with its traceback would print it.
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ is True
    assert slept == []  # the next attempt would be refused the same way


def test_an_error_that_quotes_the_api_key_is_passed_on_without_it(monkeypatch: pytest.MonkeyPatch, slept: list[float]) -> None:
    client = GcveClient(API, api_key="the-stored-key")
    answering(client, monkeypatch, [requests.ConnectionError("refused, headers were {'X-API-KEY': 'the-stored-key'}")])
    with pytest.raises(GcveError) as caught:
        client.sources()
    assert "the-stored-key" not in str(caught.value)
    assert "***" in str(caught.value)
    assert len(slept) == client_module.RETRIES - 1


# --- waiting ------------------------------------------------------------------------------


def test_a_pull_waits_between_attempts_but_not_after_the_last(monkeypatch: pytest.MonkeyPatch, slept: list[float]) -> None:
    client = GcveClient(API)
    sent = answering(client, monkeypatch, [Response(status=503)])
    with pytest.raises(GcveError, match="HTTP 503"):
        client.sources()
    assert len(sent) == client_module.RETRIES
    assert slept == [2.0, 4.0]


@pytest.mark.parametrize(
    ("header", "waited"),
    [
        ("7", 8.0),  # whole seconds, rounded down by the instance
        ("0", 2.0),  # in less than a second, not at once
        ("100000", float(client_module.MAX_RETRY_AFTER)),
        ("inf", float(client_module.MAX_RETRY_AFTER)),
        ("-5", 2.0),  # time.sleep refuses a negative number
        ("nan", 2.0),  # and this one
        ("Wed, 21 Oct 2026 07:28:00 GMT", 2.0),
        ("", 2.0),
    ],
)
def test_retry_after_is_taken_only_when_it_is_a_time_to_wait(
    monkeypatch: pytest.MonkeyPatch,
    slept: list[float],
    header: str,
    waited: float,
) -> None:
    client = GcveClient(API)
    answering(client, monkeypatch, [Response(status=429, headers={"Retry-After": header}), Response(b'{"sources": []}')])
    assert client.sources() == []
    assert slept == [waited]


def test_a_request_somebody_waits_for_asks_once_and_does_not_wait(monkeypatch: pytest.MonkeyPatch, slept: list[float]) -> None:
    settings = SimpleNamespace(api_url=API, user_agent=None, api_key=None)
    client = client_for(settings, interactive=True)
    sent = answering(client, monkeypatch, [Response(status=429, headers={"Retry-After": "120"})])
    with pytest.raises(GcveError, match="HTTP 429"):
        client.timeline("CVE-2026-0001")
    assert len(sent) == 1
    assert slept == []
    assert sent[0]["timeout"] == client_module.INTERACTIVE_TIMEOUT

    sent = answering(client, monkeypatch, [requests.ConnectTimeout("timed out")])
    with pytest.raises(GcveError):
        client.vex("CVE-2026-0001")
    assert len(sent) == 1
    assert slept == []
    # The pull's client keeps its patience.
    assert (client_for(settings).retries, client_for(settings).timeout) == (client_module.RETRIES, client_module.TIMEOUT)


def test_a_search_lookup_does_not_wait_either(monkeypatch: pytest.MonkeyPatch, slept: list[float]) -> None:
    client = GcveClient(API)
    sent = answering(client, monkeypatch, [Response(status=503, headers={"Retry-After": "60"})])
    with pytest.raises(GcveError):
        client.record("RHSA-2026:10757")
    assert len(sent) == 1
    assert slept == []


# --- numbers JSON does not have -----------------------------------------------------------


def test_numbers_json_does_not_have_are_read_as_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    client = GcveClient(API)
    body = b'{"sources": [], "score": NaN, "low": -Infinity, "huge": 1e999, "epss": 0.25, "count": 3}'
    answering(client, monkeypatch, [Response(body)])
    payload = client._request("GET", "stats/vulnerability/sources")
    assert payload == {"sources": [], "score": None, "low": None, "huge": None, "epss": 0.25, "count": 3}
    json.dumps(payload, allow_nan=False)  # what was read can be passed on to a browser
