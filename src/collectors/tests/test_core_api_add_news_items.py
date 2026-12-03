"""CoreApi.add_news_items tells a timeout apart from a rejection, and says a rejection in the log.

Core keeps working after the collector stops waiting, and usually stores the items anyway,
so a timeout is reported with its own status rather than as a failure of core. Items core
answers but does not take are lost: most collectors do not look at the status, so the node's
log is where it has to be said.
"""

from http import HTTPStatus

import pytest
import requests
from remote import core_api
from remote.core_api import CoreApi


def _failing_post(error: Exception) -> object:
    def post(*_args: object, **_kwargs: object) -> None:
        raise error

    return post


@pytest.fixture
def configured_collector(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(core_api, "read_collector_config_id", lambda: ("test-collector-id", None))


def test_a_timeout_is_reported_as_one(monkeypatch: pytest.MonkeyPatch, configured_collector: None) -> None:  # noqa: ARG001
    monkeypatch.setattr(core_api.requests, "post", _failing_post(requests.exceptions.ReadTimeout("read timed out")))

    assert CoreApi.add_news_items([]) == ({"error": "Add news items timed out"}, HTTPStatus.GATEWAY_TIMEOUT)


def test_other_failures_stay_errors(monkeypatch: pytest.MonkeyPatch, configured_collector: None) -> None:  # noqa: ARG001
    monkeypatch.setattr(core_api.requests, "post", _failing_post(requests.exceptions.ConnectionError("refused")))

    assert CoreApi.add_news_items([]) == ({"error": "Add news items failed"}, HTTPStatus.INTERNAL_SERVER_ERROR)


class _Answer:
    """What core answered: a status and, for most refusals, a JSON body."""

    def __init__(self, status: int, body: object = None) -> None:
        self.status_code = status
        self._body = body

    def json(self) -> object:
        if self._body is None:
            msg = "no JSON in the answer"
            raise ValueError(msg)
        return self._body


@pytest.fixture
def logged(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The errors the node logs."""
    errors: list[str] = []
    monkeypatch.setattr(core_api.logger, "error", errors.append)
    return errors


def _answering(answer: _Answer) -> object:
    return lambda *_args, **_kwargs: answer


def test_items_core_stores_are_not_reported(monkeypatch: pytest.MonkeyPatch, configured_collector: None, logged: list[str]) -> None:  # noqa: ARG001
    monkeypatch.setattr(core_api.requests, "post", _answering(_Answer(HTTPStatus.OK)))

    assert CoreApi.add_news_items([{}, {}]) == HTTPStatus.OK
    assert logged == []


def test_items_core_does_not_take_are_said_in_the_log(monkeypatch: pytest.MonkeyPatch, configured_collector: None, logged: list[str]) -> None:  # noqa: ARG001
    refusal = _Answer(HTTPStatus.FORBIDDEN, {"error": "News items for OSINT sources this node does not collect"})
    monkeypatch.setattr(core_api.requests, "post", _answering(refusal))

    assert CoreApi.add_news_items([{}, {}]) == HTTPStatus.FORBIDDEN
    assert logged == ["Core did not take 2 news item(s): HTTP 403 (News items for OSINT sources this node does not collect)"]


@pytest.mark.parametrize(
    "answer",
    [
        # What core answers a path, or a method, it has no route for.
        _Answer(HTTPStatus.NOT_FOUND, {"message": "The requested URL was not found on the server."}),
        _Answer(HTTPStatus.METHOD_NOT_ALLOWED, {"message": "The method is not allowed for the requested URL."}),
        _Answer(HTTPStatus.NOT_FOUND),
    ],
)
def test_a_core_without_the_route_is_named_as_another_version(
    monkeypatch: pytest.MonkeyPatch,
    configured_collector: None,  # noqa: ARG001
    logged: list[str],
    answer: _Answer,
) -> None:
    monkeypatch.setattr(core_api.requests, "post", _answering(answer))

    assert CoreApi.add_news_items([{}]) == answer.status_code
    (error,) = logged
    assert error.startswith(f"Core did not take 1 news item(s): HTTP {int(answer.status_code)}")
    assert "core is of another version than this collectors node" in error


def test_a_refusal_with_a_reason_of_cores_own_is_not_blamed_on_the_version(
    monkeypatch: pytest.MonkeyPatch,
    configured_collector: None,  # noqa: ARG001
    logged: list[str],
) -> None:
    monkeypatch.setattr(core_api.requests, "post", _answering(_Answer(HTTPStatus.NOT_FOUND, {"error": "Collector not found"})))

    CoreApi.add_news_items([{}])

    assert logged == ["Core did not take 1 news item(s): HTTP 404 (Collector not found)"]
