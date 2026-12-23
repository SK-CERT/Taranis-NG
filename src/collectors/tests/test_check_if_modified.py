"""The check whether a source changed since it was last collected asks in GMT.

``If-Modified-Since`` is an HTTP date, always in GMT. The time of the last collection is local
time. Written out as it was and labelled GMT, it named a moment an hour or two after the
collection wherever local time is ahead of UTC: a server answered "not modified" for what it
had changed in that time, and the change was not collected.
"""

from __future__ import annotations

import collections
import datetime as dt
import io
import types
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

import pytest
from collectors.base_collector import not_modified

from collectors import base_collector

if TYPE_CHECKING:
    import urllib.request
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


class Answer(io.BytesIO):
    """A response to the HEAD request."""

    def __init__(self, status: int, last_modified: str | None = None) -> None:
        """Keep the status and the Last-Modified header, when the server sends one."""
        super().__init__(b"")
        self.status = status
        self.headers = {"Last-Modified": last_modified} if last_modified else {}


def asked_with(monkeypatch: pytest.MonkeyPatch, zone: str, last_collected: dt.datetime, answer: Answer) -> tuple[bool, dict[str, str]]:
    """Run the check for a node in ``zone``; returns its verdict and the headers it sent."""
    monkeypatch.setattr(base_collector, "TZ", ZoneInfo(zone))
    sent: dict[str, str] = {}

    def opener(request: urllib.request.Request, **_kwargs: object) -> Answer:
        sent.update({name.lower(): value for name, value in request.header_items()})
        return answer

    source = types.SimpleNamespace(
        url="https://news.example.org/feed.xml",
        user_agent="",
        last_collected=last_collected,
        opener=opener,
        logger=RecordingLogger(),
    )
    return not_modified(source), sent


@pytest.mark.parametrize(
    ("zone", "last_collected", "header"),
    [
        # Core sends the time of the last collection without a zone: it is local time.
        ("UTC", dt.datetime(2026, 12, 14, 10, 0, 0), "Mon, 14 Dec 2026 10:00:00 GMT"),  # noqa: DTZ001 - as core sends it
        ("Europe/Prague", dt.datetime(2026, 12, 14, 10, 0, 0), "Mon, 14 Dec 2026 09:00:00 GMT"),  # noqa: DTZ001 - as core sends it
        ("Europe/Prague", dt.datetime(2026, 7, 1, 1, 30, 0), "Tue, 30 Jun 2026 23:30:00 GMT"),  # noqa: DTZ001 - as core sends it
        ("America/New_York", dt.datetime(2026, 12, 14, 22, 0, 0), "Tue, 15 Dec 2026 03:00:00 GMT"),  # noqa: DTZ001 - as core sends it
        ("Europe/Prague", dt.datetime(2026, 12, 14, 9, 0, 0, tzinfo=dt.UTC), "Mon, 14 Dec 2026 09:00:00 GMT"),
    ],
)
def test_the_last_collection_is_sent_in_gmt(monkeypatch: pytest.MonkeyPatch, zone: str, last_collected: dt.datetime, header: str) -> None:
    _verdict, sent = asked_with(monkeypatch, zone, last_collected, Answer(304))

    assert sent["if-modified-since"] == header


def test_a_change_within_the_hour_after_the_last_collection_is_collected(monkeypatch: pytest.MonkeyPatch) -> None:
    # Collected at 10:00 in Prague (09:00 GMT); the server changed the feed at 09:30 GMT.
    verdict, _sent = asked_with(
        monkeypatch,
        "Europe/Prague",
        dt.datetime(2026, 12, 14, 10, 0, 0),  # noqa: DTZ001 - as core sends it
        Answer(200, "Mon, 14 Dec 2026 09:30:00 GMT"),
    )

    assert verdict is False


def test_an_unchanged_source_is_still_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    verdict, _sent = asked_with(
        monkeypatch,
        "Europe/Prague",
        dt.datetime(2026, 12, 14, 10, 0, 0),  # noqa: DTZ001 - as core sends it
        Answer(200, "Mon, 14 Dec 2026 08:30:00 GMT"),
    )

    assert verdict is True
