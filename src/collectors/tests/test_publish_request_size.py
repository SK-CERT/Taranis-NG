"""A run's news items go to core in requests small enough for core to take.

Core refuses a request body over its limit and stores nothing of it. The e-mail collector sends
all mails of a run at once, attachments included, so one large mailbox would have been refused
as a whole, on every run.
"""

from __future__ import annotations

import datetime as dt
import json
from http import HTTPStatus
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from collectors.base_collector import BaseCollector
from remote.core_api import CoreApi
from shared.schema.news_item import NewsItemAttribute, NewsItemData

if TYPE_CHECKING:
    from collections.abc import Callable

LIMIT = 10_000
REFUSED = HTTPStatus.REQUEST_ENTITY_TOO_LARGE
TIMED_OUT = ({"error": "Add news items timed out"}, HTTPStatus.GATEWAY_TIMEOUT)


def mail(title: str, attachment_size: int = 0) -> NewsItemData:
    """A collected mail, with an attachment of that many base64 characters."""
    attributes = [NewsItemAttribute("application/pdf", "report.pdf", "application/pdf", "A" * attachment_size)] if attachment_size else []
    now = dt.datetime(2026, 12, 22, 10, 0, tzinfo=dt.UTC)
    return NewsItemData(title, title, title, "", "", "", "", "", now, "", "source-id", attributes)


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[list[dict]]:
    """The items of each request sent to core, which takes them all."""
    requests: list[list[dict]] = []
    monkeypatch.setattr(CoreApi, "add_news_items", lambda items: requests.append(items) or HTTPStatus.OK)
    return requests


@pytest.fixture
def publish(monkeypatch: pytest.MonkeyPatch) -> Callable[[list[NewsItemData]], object]:
    """Publish as a collector does, with requests of at most LIMIT bytes."""
    monkeypatch.setattr(BaseCollector, "MAX_REQUEST_BYTES", LIMIT)
    monkeypatch.setattr(BaseCollector, "extract_attributes", lambda _self, items, _source: items)
    collector = BaseCollector()
    collector.source = SimpleNamespace(word_lists=[], logger=SimpleNamespace(debug=lambda _message: None))
    return collector.publish


def titles(requests: list[list[dict]]) -> list[list[str]]:
    return [[item["title"] for item in request] for request in requests]


def test_a_small_run_is_one_request(publish: Callable, sent: list[list[dict]]) -> None:
    assert publish([mail("a"), mail("b"), mail("c")]) == HTTPStatus.OK
    assert titles(sent) == [["a", "b", "c"]]


def test_a_run_without_items_is_one_request_as_before(publish: Callable, sent: list[list[dict]]) -> None:
    assert publish([]) == HTTPStatus.OK
    assert sent == [[]]


def test_a_large_run_is_split_in_order_and_every_request_fits(publish: Callable, sent: list[list[dict]]) -> None:
    names = [f"mail {number}" for number in range(20)]

    assert publish([mail(name, 2_500) for name in names]) == HTTPStatus.OK

    assert [title for request in titles(sent) for title in request] == names
    assert len(sent) > 1
    assert all(len(json.dumps(request)) <= LIMIT for request in sent)


def test_an_item_larger_than_a_request_is_sent_alone(publish: Callable, sent: list[list[dict]]) -> None:
    publish([mail("a"), mail("large", LIMIT * 2), mail("b"), mail("c")])

    assert titles(sent) == [["a"], ["large"], ["b", "c"]]


@pytest.mark.parametrize("failure", [REFUSED, TIMED_OUT])
def test_a_failed_request_is_reported_and_the_others_are_sent(
    monkeypatch: pytest.MonkeyPatch,
    publish: Callable,
    failure: object,
) -> None:
    requests: list[list[dict]] = []

    def add_news_items(items: list[dict]) -> object:
        requests.append(items)
        return failure if items[0]["title"] == "large" else HTTPStatus.OK

    monkeypatch.setattr(CoreApi, "add_news_items", add_news_items)

    assert publish([mail("a"), mail("large", LIMIT * 2), mail("b")]) == failure
    assert titles(requests) == [["a"], ["large"], ["b"]]


def test_the_default_size_is_far_below_the_limit_of_core() -> None:
    assert BaseCollector.MAX_REQUEST_BYTES <= 100 * 1024 * 1024 // 4
