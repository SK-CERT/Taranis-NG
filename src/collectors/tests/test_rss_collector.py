"""The RSS collector reads what a server sends within limits, and writes dates in local time.

Sources are collected one after another on a single thread. An article request without a
timeout, a body without end or a few kB of gzip that unpack to gigabytes stopped collection for
every source of the node, not only for the feed that linked there.
"""

from __future__ import annotations

import collections
import gzip
import http.client
import io
import socket
import time
import types
from typing import TYPE_CHECKING, ClassVar
from zoneinfo import ZoneInfo

import pytest
from collectors.rss_collector import RSSCollector

from collectors import rss_collector
from shared import url_guard

if TYPE_CHECKING:
    from collections.abc import Callable

FEED = b"""<?xml version="1.0"?>
<rss version="2.0"><channel><title>Example news</title>
  <item><title>An advisory</title><link>https://news.example.org/advisories/1</link>
    <description>Summary of the advisory.</description><pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate></item>
  <item><title>Another advisory</title><link>https://news.example.org/advisories/2</link>
    <description>Summary of the other one.</description><pubDate>Wed, 01 Jul 2026 23:30:00 +0200</pubDate></item>
</channel></rss>"""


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
    """A response with a body, headers and the URL it came from."""

    headers: ClassVar[dict[str, str]] = {"Content-Type": "application/rss+xml"}

    def geturl(self) -> str:
        """The URL after redirects."""
        return "https://news.example.org/feed.xml"


class Dripping:
    """A response that hands out a few bytes for each read from the socket."""

    headers: ClassVar[dict[str, str]] = {}

    def __init__(self, body: bytes, piece: int = 10) -> None:
        """Keep the body and how much of it one read gives."""
        self.stream = io.BytesIO(body)
        self.piece = piece
        self.reads = 0

    def read1(self, _size: int = -1) -> bytes:
        """One read from the socket."""
        self.reads += 1
        return self.stream.read(self.piece)

    def read(self, _size: int = -1) -> bytes:
        """Reading to the end is what must not be relied on."""
        pytest.fail("the body must be read piece by piece")


@pytest.fixture(autouse=True)
def _dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resolve the made-up name and nothing else."""

    def getaddrinfo(host: str, port: int, *_args: object, **_kwargs: object) -> list[tuple]:
        if host != "news.example.org":
            raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(url_guard.socket, "getaddrinfo", getaddrinfo)


def rss_collector_with(monkeypatch: pytest.MonkeyPatch, opener: Callable[..., object], **parameters: str) -> RSSCollector:
    """An RSS collector whose source fetches with ``opener`` instead of the network."""
    monkeypatch.setattr(rss_collector, "build_guarded_opener", lambda *_handlers, **_kwargs: opener)
    collector = RSSCollector()
    collector.source = types.SimpleNamespace(
        id="source-1",
        name="a feed",
        url="https://news.example.org/feed.xml",
        user_agent="",
        proxy_handler=None,
        param_key_values=collections.defaultdict(str, parameters),
        logger=RecordingLogger(),
        last_collected=None,
        word_lists=[],
        allowed_private_targets="",
    )
    collector.source.opener = collector._RSSCollector__get_opener()
    return collector


# --- limits on what is read -------------------------------------------------------------------


def test_a_body_within_the_limit_is_read_whole() -> None:
    assert rss_collector.read_limited(io.BytesIO(b"x" * 1000), 1000) == b"x" * 1000


def test_a_body_over_the_limit_is_given_up_on_without_reading_it_all() -> None:
    response = Dripping(b"x" * 100_000, piece=1000)

    with pytest.raises(rss_collector.ResponseTooLargeError, match="is larger than 0 MB"):
        rss_collector.read_limited(response, 4096)
    assert response.reads <= 6  # stopped right past the limit, not at the end of the body


def test_a_body_that_trickles_in_is_given_up_on_after_the_time_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    # Every read from the socket "takes" 40 seconds: no single one runs into the socket timeout.
    clock = iter(range(0, 100_000, 40))
    monkeypatch.setattr(rss_collector.time, "monotonic", lambda: next(clock))
    response = Dripping(b"x" * 10_000, piece=10)

    with pytest.raises(TimeoutError, match="took longer than 300 seconds"):
        rss_collector.read_limited(response, 1_000_000)
    assert response.reads == 8  # 8 x 40 s is the first moment past 300 s


@pytest.mark.parametrize(("sent", "complete"), [(b"half of it", False), (b"half of it and the rest", True)])
def test_a_body_cut_off_by_the_server_is_not_taken_for_the_whole_one(sent: bytes, complete: bool) -> None:
    ours, theirs = socket.socketpair()
    with ours, theirs:
        theirs.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 23\r\n\r\n" + sent)
        theirs.shutdown(socket.SHUT_WR)
        response = http.client.HTTPResponse(ours)
        response.begin()
        if complete:
            assert rss_collector.read_limited(response, 1000) == sent
        else:
            with pytest.raises(http.client.IncompleteRead):
                rss_collector.read_limited(response, 1000)


def test_gzip_within_the_limit_is_unpacked() -> None:
    assert rss_collector.gunzip_limited(gzip.compress(FEED), len(FEED)) == FEED


def test_gzip_that_unpacks_to_more_than_the_limit_is_given_up_on() -> None:
    bomb = gzip.compress(b"\0" * 50_000_000)
    assert len(bomb) < 60_000  # 50 MB from under 60 kB

    started = time.perf_counter()
    with pytest.raises(rss_collector.ResponseTooLargeError, match="unpacks to more than 1 MB"):
        rss_collector.gunzip_limited(bomb, 1024 * 1024)
    assert time.perf_counter() - started < 5  # only the first megabyte was unpacked


def test_limits_are_set_and_sane() -> None:
    assert 0 < rss_collector.FEED_TIMEOUT <= 300
    assert 0 < rss_collector.ARTICLE_TIMEOUT <= 300
    assert 0 < rss_collector.MAX_DOWNLOAD_SECONDS <= 3600
    assert rss_collector.MAX_ARTICLE_BYTES <= rss_collector.MAX_FEED_BYTES <= 256 * 1024 * 1024


# --- the article a feed entry links to --------------------------------------------------------


def test_an_article_is_fetched_with_a_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[dict] = []

    def opener(request: object, **kwargs: object) -> Answer:
        asked.append({"url": request.full_url, **kwargs})
        return Answer(b"<html><body><p>The article.</p></body></html>")

    collector = rss_collector_with(monkeypatch, opener)

    content = collector._scrape_content("https://news.example.org/advisories/1", "An advisory", 1, {"entries": [{}]})

    assert content == "<p>The article.</p>"
    # Without one, a server that accepted the connection and went silent held the only thread.
    assert asked == [{"url": "https://news.example.org/advisories/1", "timeout": rss_collector.ARTICLE_TIMEOUT}]


def test_an_article_larger_than_the_limit_is_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rss_collector, "MAX_ARTICLE_BYTES", 1024 * 1024)
    collector = rss_collector_with(monkeypatch, lambda *_args, **_kwargs: Answer(b"<p>" + b"x" * (2 * 1024 * 1024) + b"</p>"))

    content = collector._scrape_content("https://news.example.org/advisories/1", "An advisory", 1, {"entries": [{}]})

    assert content == ""
    assert collector.source.logger.messages["warning"] == [
        "The article at https://news.example.org/advisories/1 is larger than 1 MB. Skipping getting article content.",
    ]
    assert collector.source.logger.messages["exception"] == []


def test_an_article_that_stops_arriving_is_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    class Silent(Answer):
        def read1(self, size: int | None = -1, /) -> bytes:  # noqa: ARG002 - the signature of BytesIO.read1
            message = "The read operation timed out"
            raise TimeoutError(message)

    collector = rss_collector_with(monkeypatch, lambda *_args, **_kwargs: Silent(b""))

    content = collector._scrape_content("https://news.example.org/advisories/1", "An advisory", 1, {"entries": [{}]})

    assert content == ""
    (warning,) = collector.source.logger.messages["warning"]
    assert "did not arrive in time (The read operation timed out)" in warning
    assert collector.source.logger.messages["exception"] == []


# --- the feed ---------------------------------------------------------------------------------


def test_a_feed_larger_than_the_limit_is_not_collected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rss_collector, "MAX_FEED_BYTES", 1024 * 1024)
    monkeypatch.setattr(rss_collector.feedparser, "parse", lambda *_args, **_kwargs: pytest.fail("nothing to parse"))
    collector = rss_collector_with(monkeypatch, lambda *_args, **_kwargs: Answer(FEED + b" " * (2 * 1024 * 1024)))

    assert collector._RSSCollector__fetch_feed() is None
    assert collector.source.logger.messages["error"] == ["The feed is larger than 1 MB. Skipping collection."]


def test_a_feed_that_unpacks_to_more_than_the_limit_is_not_collected(monkeypatch: pytest.MonkeyPatch) -> None:
    class Compressed(Answer):
        headers: ClassVar[dict[str, str]] = {"Content-Encoding": "gzip"}

    monkeypatch.setattr(rss_collector, "MAX_FEED_BYTES", 1024 * 1024)
    monkeypatch.setattr(rss_collector.feedparser, "parse", lambda *_args, **_kwargs: pytest.fail("nothing to parse"))
    collector = rss_collector_with(monkeypatch, lambda *_args, **_kwargs: Compressed(gzip.compress(b"\0" * 50_000_000)))

    assert collector._RSSCollector__fetch_feed() is None
    assert collector.source.logger.messages["error"] == ["The feed unpacks to more than 1 MB. Skipping collection."]


def test_a_compressed_feed_within_the_limit_is_still_collected(monkeypatch: pytest.MonkeyPatch) -> None:
    class Compressed(Answer):
        headers: ClassVar[dict[str, str]] = {"Content-Type": "application/rss+xml", "Content-Encoding": "gzip"}

    asked: list[dict] = []

    def opener(_request: object, **kwargs: object) -> Compressed:
        asked.append(kwargs)
        return Compressed(gzip.compress(FEED))

    collector = rss_collector_with(monkeypatch, opener)

    feed = collector._RSSCollector__fetch_feed()

    assert [entry["title"] for entry in feed["entries"]] == ["An advisory", "Another advisory"]
    assert asked == [{"timeout": rss_collector.FEED_TIMEOUT}]


# --- dates ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("zone", "expected"),
    [
        # 10:00 GMT in December, and 23:30 +02:00 on 1 July, which is 21:30 UTC.
        ("UTC", ["14.12.2026 - 10:00", "01.07.2026 - 21:30"]),
        ("Europe/Prague", ["14.12.2026 - 11:00", "01.07.2026 - 23:30"]),
        ("America/New_York", ["14.12.2026 - 05:00", "01.07.2026 - 17:30"]),
    ],
)
def test_published_is_written_in_local_time(monkeypatch: pytest.MonkeyPatch, zone: str, expected: list[str]) -> None:
    # feedparser hands the date out in UTC. Labelled local without converting, it read an hour
    # (in summer two) early in Prague - next to e-mail and CSAF items, which are in local time.
    monkeypatch.setattr(rss_collector, "TZ", ZoneInfo(zone))
    collector = rss_collector_with(monkeypatch, lambda *_args, **_kwargs: Answer(FEED))
    feed = collector._RSSCollector__fetch_feed()

    news_items = collector._process_feed_entries(feed, 0)

    assert [news_item.published for news_item in news_items] == expected


def test_the_updated_date_is_written_in_local_time_too(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rss_collector, "TZ", ZoneInfo("Europe/Prague"))
    collector = rss_collector_with(monkeypatch, lambda *_args, **_kwargs: Answer(FEED))
    updated = time.struct_time((2026, 12, 31, 23, 30, 0, 3, 365, 0))

    # Half past eleven at night in UTC is already the next day, and year, in Prague.
    assert collector._resolve_date(None, updated, "", "") == "01.01.2027 - 00:30"


def test_a_date_feedparser_could_not_read_is_kept_as_the_feed_wrote_it(monkeypatch: pytest.MonkeyPatch) -> None:
    collector = rss_collector_with(monkeypatch, lambda *_args, **_kwargs: Answer(FEED))

    assert collector._resolve_date(None, None, "yesterday evening", "") == "yesterday evening"
