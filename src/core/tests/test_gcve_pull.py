"""Pulling a source whose pages are too large to read at once.

Ubuntu's OSV records of kernel CVEs list every kernel flavour of every release with all its
versions and binaries: about 0.5 MB each, so a page of 100 runs to 50 MB and Ubuntu republishes
thousands in a day. A page over the limit is asked for again in smaller pages, which serve the rest
of the pull, and what is stored keeps only the packages and ranges the feed reads.

An instance may also limit how often it is asked (vulnerability.circl.lu: 20 requests a minute). It
then says how long to wait, in whole seconds rounded down, and the pull has to wait past that.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from managers.gcve import client as client_module
from managers.gcve import sync
from managers.gcve.client import GcveClient, GcveError, GcveTooLargeError
from managers.gcve.normalize import normalize, trim

RESOURCES = Path(__file__).parent / "resources" / "gcve"
SINCE = date(2026, 11, 4)


class PagedFeed:
    """A source of ``total`` records, numbered newest first; pages of more than ``max_page`` are too large."""

    def __init__(self, total: int, max_page: int, too_large: frozenset[int] = frozenset()) -> None:
        """Serve ``total`` records; ``too_large`` records cannot be read even alone."""
        self.total = total
        self.max_page = max_page
        self.too_large = too_large
        self.calls: list[tuple[int, int]] = []

    def list_updated(self, source: str, since: date, page: int, per_page: int) -> list[dict]:
        """One page, as the instance pages: ``per_page`` records from ``(page - 1) * per_page``."""
        assert (source, since) == ("osv_ubuntu", SINCE)
        self.calls.append((page, per_page))
        start = (page - 1) * per_page
        numbers = range(start, min(start + per_page, self.total))
        if per_page > self.max_page or any(number in self.too_large for number in numbers):
            msg = "vulnerability/: response larger than 16777216 bytes"
            raise GcveTooLargeError(msg)
        return [{"id": f"UBUNTU-{number}"} for number in numbers]


def _pull(feed: PagedFeed) -> tuple[list[str], list[bool]]:
    ids: list[str] = []
    lasts: list[bool] = []
    for records, last in sync.updated_pages(feed, "osv_ubuntu", SINCE):
        ids += [record["id"] for record in records]
        lasts.append(last)
    return ids, lasts


def test_pages_that_fit_are_read_a_hundred_at_a_time() -> None:
    feed = PagedFeed(total=250, max_page=100)
    ids, lasts = _pull(feed)
    assert ids == [f"UBUNTU-{number}" for number in range(250)]
    assert feed.calls == [(1, 100), (2, 100), (3, 100)]
    assert lasts == [False, False, True]


def test_a_page_too_large_is_read_again_in_smaller_pages_that_serve_the_rest() -> None:
    feed = PagedFeed(total=125, max_page=10)
    ids, lasts = _pull(feed)
    assert ids == [f"UBUNTU-{number}" for number in range(125)]  # nothing skipped, nothing twice
    assert feed.calls[0] == (1, 100)
    assert feed.calls[1:] == [(page, 10) for page in range(1, 14)]
    assert lasts[-1] is True
    assert lasts.count(True) == 1


def test_a_record_too_large_even_alone_is_skipped() -> None:
    feed = PagedFeed(total=12, max_page=100, too_large=frozenset({3}))
    ids, _lasts = _pull(feed)
    assert ids == [f"UBUNTU-{number}" for number in range(12) if number != 3]
    assert (1, 100) in feed.calls
    assert (1, 10) in feed.calls
    assert (4, 1) in feed.calls


def test_a_pull_stops_after_the_most_records_it_takes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sync, "MAX_RECORDS", 200)
    ids, lasts = _pull(PagedFeed(total=1000, max_page=100))
    assert len(ids) == 200
    assert True not in lasts  # the caller sees no last page and keeps the rest for later


class Response:
    """A streamed answer of some bytes."""

    def __init__(self, body: bytes, status: int = 200, headers: dict | None = None) -> None:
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


def test_a_feed_page_over_the_limit_is_refused_and_a_single_record_gets_more_room(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client_module, "LIST_MAX_BYTES", 1024)
    monkeypatch.setattr(client_module, "MAX_RESPONSE_BYTES", 4096)
    body = json.dumps([{"id": "UBUNTU-CVE-2026-90099", "details": "x" * 2000}]).encode()
    client = GcveClient("https://db.example.test/api/")
    sent: list[dict] = []

    def request(method: str, url: str, **kwargs: object) -> Response:
        sent.append({"method": method, "url": url, **kwargs})
        return Response(body)

    monkeypatch.setattr(client.session, "request", request)
    with pytest.raises(GcveTooLargeError):
        client.list_updated("osv_ubuntu", SINCE, 1)
    assert sent[0]["params"]["per_page"] == 100
    assert len(sent) == 1  # too large is not retried as if the instance had failed
    assert client.list_updated("osv_ubuntu", SINCE, 7, per_page=1)[0]["id"] == "UBUNTU-CVE-2026-90099"
    assert sent[1]["params"]["page"] == 7


class LimitedInstance:
    """An instance that answers ``limit`` requests in any 60 seconds, on a clock of its own."""

    def __init__(self, limit: int) -> None:
        """Start with nothing asked."""
        self.limit = limit
        self.now = 0.0
        self.answered: list[float] = []
        self.refused = 0

    def sleep(self, seconds: float) -> None:
        """Let the time pass."""
        self.now += seconds

    def request(self, _method: str, _url: str, **_kwargs: object) -> Response:
        """Answer, or refuse with the whole seconds until the oldest request no longer counts."""
        self.now += 0.13
        recent = [moment for moment in self.answered if moment > self.now - 60]
        if len(recent) >= self.limit:
            self.refused += 1
            return Response(b"", 429, {"Retry-After": str(int(recent[0] + 60 - self.now))})
        self.answered.append(self.now)
        return Response(b"[]")


def test_a_pull_gets_every_page_of_an_instance_that_limits_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    instance = LimitedInstance(limit=20)
    monkeypatch.setattr(client_module, "time", instance)
    client = GcveClient("https://db.example.test/api/")
    monkeypatch.setattr(client.session, "request", instance.request)
    for page in range(1, 101):
        client.list_updated("osv_ubuntu", SINCE, page)  # raises when the instance refuses for good
    assert len(instance.answered) == 100
    assert instance.refused > 0


@pytest.mark.parametrize(
    ("header", "waited"),
    [
        ("29", 30.0),  # rounded down by the instance: 29 can be 29.9
        ("0", 2.0),  # in less than a second, not at once
        ("100000", 120.0),
        ("-5", 2.0),  # time.sleep takes neither a negative number
        ("nan", 2.0),  # nor this one
        ("Wed, 21 Oct 2026 07:28:00 GMT", 2.0),
        ("", 2.0),
    ],
)
def test_a_refused_request_waits_past_the_time_the_instance_gives(monkeypatch: pytest.MonkeyPatch, header: str, waited: float) -> None:
    waits: list[float] = []
    monkeypatch.setattr(client_module, "time", SimpleNamespace(sleep=waits.append))
    answers = iter([Response(b"", 429, {"Retry-After": header}), Response(b"[]")])
    client = GcveClient("https://db.example.test/api/")
    monkeypatch.setattr(client.session, "request", lambda *_args, **_kwargs: next(answers))
    assert client.list_updated("osv_ubuntu", SINCE, 1) == []
    assert waits == [waited]


def test_there_is_no_wait_after_the_last_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    monkeypatch.setattr(client_module, "time", SimpleNamespace(sleep=waits.append))
    client = GcveClient("https://db.example.test/api/")
    monkeypatch.setattr(client.session, "request", lambda *_args, **_kwargs: Response(b"", 429, {"Retry-After": "0"}))
    with pytest.raises(GcveError, match="HTTP 429"):
        client.list_updated("osv_ubuntu", SINCE, 1)
    assert waits == [2.0, 4.0]
    waits.clear()
    with pytest.raises(GcveError, match="HTTP 429"):
        client.record("RHSA-2026:10757")  # asked once, while somebody waits for a search
    assert waits == []


def test_a_distribution_record_keeps_only_its_packages_and_ranges() -> None:
    raw = json.loads((RESOURCES / "ubuntu_kernel.json").read_text(encoding="utf-8"))
    trimmed = trim(raw)
    assert all(set(entry) <= {"package", "ranges"} for entry in trimmed["affected"])
    assert len(trimmed["affected"]) == len(raw["affected"])
    assert len(json.dumps(trimmed)) < len(json.dumps(raw))
    before = normalize(raw, "osv_ubuntu")
    after = normalize(trimmed, "osv_ubuntu")
    assert after.products == before.products
    assert [product.product for product in after.products] == ["linux", "linux-aws", "linux-azure"]
    assert after.cve_ids == before.cve_ids == ["CVE-2026-90099"]


def test_records_the_bulk_answer_leaves_out_for_size_are_fetched_one_by_one(monkeypatch: pytest.MonkeyPatch) -> None:
    # Vulnerability-Lookup 7.0 keeps a bulk answer within 16 MiB: what does not fit comes back
    # empty, marked "omitted", and is to be fetched on its own.
    client = GcveClient("https://db.example.test/api/")
    sent: list[dict] = []
    kernel = {"id": "UBUNTU-CVE-2026-90099", "details": "a large record"}
    answers = {
        "vulnerability/bulk": {
            "data": [
                {"id": "CVE-2026-1", "vulnerability": {"cveMetadata": {"cveId": "CVE-2026-1"}}},
                {"id": "UBUNTU-CVE-2026-90099", "vulnerability": None, "omitted": "size_limit"},
                {"id": "CVE-2026-404", "vulnerability": None},
            ],
            "metadata": {"requested": 3, "found": 2, "omitted": 1},
        },
        "vulnerability/UBUNTU-CVE-2026-90099": kernel,
    }

    def request(method: str, url: str, **kwargs: object) -> Response:
        sent.append({"method": method, "url": url, **kwargs})
        return Response(json.dumps(answers[url.removeprefix("https://db.example.test/api/")]).encode())

    monkeypatch.setattr(client.session, "request", request)
    found = client.bulk(["CVE-2026-1", "UBUNTU-CVE-2026-90099", "CVE-2026-404"])

    assert sorted(found) == ["CVE-2026-1", "UBUNTU-CVE-2026-90099"]
    assert found["UBUNTU-CVE-2026-90099"] == kernel
    assert sent[1]["method"] == "GET"
    assert sent[1]["params"] == {"with_meta": "true"}
    # An identifier the instance does not know is not asked for again.
    assert len(sent) == 2
