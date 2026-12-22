"""The web collector keeps an article whose date it cannot read.

The date is whatever text the source's selector finds on the page: "yesterday", a month in
another language, an empty badge. What the date parser could not read raised, and the article
was dropped for it - on such a site, every article on every run.
"""

from __future__ import annotations

import collections
import socket
import types
from typing import TYPE_CHECKING

import pytest
from collectors.web_collector import WebCollector

from shared import url_guard

if TYPE_CHECKING:
    from collections.abc import Callable


class RecordingLogger:
    """Stand-in for the source logger: remembers what was logged at each level."""

    def __init__(self) -> None:
        """Start with nothing logged."""
        self.messages: dict[str, list[str]] = collections.defaultdict(list)

    def __getattr__(self, level: str) -> Callable[..., None]:
        """Any level is a method that records its message."""

        def record(message: str = "", *_args: object, **_kwargs: object) -> None:
            self.messages[level].append(str(message))

        return record


@pytest.fixture(autouse=True)
def _dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resolve the made-up name and nothing else."""

    def getaddrinfo(host: str, port: int, *_args: object, **_kwargs: object) -> list[tuple]:
        if host != "news.example.org":
            raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(url_guard.socket, "getaddrinfo", getaddrinfo)


def article_with_date(date_text: str) -> tuple[object, RecordingLogger]:
    """Process an article page whose date selector finds ``date_text``."""
    collector = WebCollector()
    collector.source = types.SimpleNamespace(
        id="source-1",
        name="a source",
        param_key_values=collections.defaultdict(
            str,
            {"WEB_URL": "https://news.example.org/a", "TITLE_SELECTOR": "css: h1", "PUBLISHED_SELECTOR": "css: .date"},
        ),
        logger=RecordingLogger(),
        last_collected=None,
        word_lists=[],
        allowed_private_targets="",
    )
    assert collector._WebCollector__parse_settings() is True
    found = {"css: h1": "Article title", "css: .date": date_text}
    collector._WebCollector__find_element_text_by = lambda _scope, selector: found.get(selector, "")
    collector._WebCollector__find_element_html_by = lambda _scope, _selector: "<p>Body</p>"
    browser = types.SimpleNamespace(current_url="https://news.example.org/article/1")
    return collector._WebCollector__process_article_page(browser, browser), collector.source.logger


def test_a_date_that_can_be_read_is_the_published_date() -> None:
    news_item, _logger = article_with_date("Published 14 December 2026, 10:30")

    assert news_item.published == "14.12.2026 - 10:30"


@pytest.mark.parametrize("date_text", ["yesterday evening", "14. prosince 2026", "n/a", "31.31.2026", "99999999999999999999"])
def test_an_article_whose_date_cannot_be_read_is_kept_with_the_time_of_collection(date_text: str) -> None:
    news_item, logger = article_with_date(date_text)

    assert news_item is not None
    assert news_item.title == "Article title"
    assert news_item.published == news_item.collected.strftime("%d.%m.%Y - %H:%M")
    assert logger.messages["debug"][-1] == f"Could not read '{date_text}' as a date, using the time of collection"
