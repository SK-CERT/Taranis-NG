"""Storing the records of the GCVE feed: what one bad record costs, and which record may write where.

The ingest runs here on its real models, without a database: a stand-in session keeps what is
added findable by key, and its savepoints undo what a failing record added. What Postgres itself
does with a savepoint is not tested here.

- One record that cannot be stored is left out, logged and counted; the pull goes on, and its
  watermark does not wait for that record for ever. The same for an entry of the KEV catalogs.
- A pull reads again what may have reached the instance late, a few pages at most, and writes
  only what changed - which includes new metadata under an unchanged stamp.
- A CVE identifier belongs to the CVE record: a record of another kind and source filed under it
  does not replace it. Two CVEs are never folded into one vulnerability.
- An advisory about a CVE that is not here is left out.
"""

from __future__ import annotations

import copy
import json
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from managers.gcve import sync
from managers.gcve.client import GcveError
from managers.gcve.normalize import META
from managers.gcve.settings import GcveSettings
from model.gcve import GcveRecord, GcveVulnerability
from sqlalchemy.dialects import postgresql

if TYPE_CHECKING:
    from collections.abc import Callable

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
WRITTEN = NOW + timedelta(minutes=40)  # what the clock says when a record is stored, well into the pull
SETTINGS = GcveSettings(enabled=True)


def stamp(minutes_before: float, base: datetime = NOW) -> str:
    return (base - timedelta(minutes=minutes_before)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def cve(cve_id: str, updated: str, **extra: object) -> dict:
    """A CVE record of ``cvelistv5``; ``extra``: title, state, score, epss."""
    raw = {
        "cveMetadata": {"cveId": cve_id, "state": extra.get("state", "PUBLISHED"), "datePublished": updated, "dateUpdated": updated},
        "containers": {
            "cna": {"title": extra.get("title", f"Title of {cve_id}"), "descriptions": [{"lang": "en", "value": f"About {cve_id}"}]},
        },
    }
    if "score" in extra:
        raw["containers"]["cna"]["metrics"] = [{"cvssV3_1": {"baseScore": extra["score"], "baseSeverity": "CRITICAL"}}]
    if "epss" in extra:
        raw[META] = {"epss": {"epss": extra["epss"], "percentile": 0.5, "date": "2026-12-01"}}
    return raw


def ghsa(ghsa_id: str, modified: str, aliases: list[str]) -> dict:
    return {"id": ghsa_id, "modified": modified, "published": modified, "summary": f"Advisory {ghsa_id}", "aliases": aliases}


class Savepoint:
    """A savepoint of the stand-in session: failing inside it takes back the rows added since."""

    def __init__(self, session: Session) -> None:
        """Remember what the session held."""
        self.session = session
        self.rows = dict(session.rows)
        self.items = list(session.items)

    def __enter__(self) -> Savepoint:  # noqa: PYI034 - a stand-in, never subclassed
        """Open it."""
        return self

    def __exit__(self, kind: type[BaseException] | None, *_args: object) -> None:
        """Release it, or roll back to it when the work failed."""
        if kind is None:
            self.session.released += 1
            return
        self.session.rolled_back += 1
        self.session.rows.clear()
        self.session.rows.update(self.rows)
        self.session.items[:] = self.items


class Session:
    """Enough of a database session for the ingest."""

    def __init__(self) -> None:
        """Start empty."""
        self.rows: dict[str, GcveRecord] = {}
        self.items: list[GcveVulnerability] = []
        self.commits = 0
        self.released = 0
        self.rolled_back = 0

    def add(self, row: object) -> None:
        """Keep a record findable by its key; number a new vulnerability."""
        if isinstance(row, GcveRecord):
            self.rows[row.key] = row
        elif isinstance(row, GcveVulnerability) and row not in self.items:
            row.id = len(self.items) + 1
            self.items.append(row)

    def flush(self) -> None:
        """Nothing is written anywhere."""

    def commit(self) -> None:
        """Count the commits."""
        self.commits += 1

    def rollback(self) -> None:
        """Nothing to undo outside a savepoint."""

    def begin_nested(self) -> Savepoint:
        """A savepoint."""
        return Savepoint(self)

    def shown(self) -> dict[str, list[tuple[str, str | None]]]:
        """Each vulnerability that still has records, with its records and their sources."""
        result = {}
        for item in self.items:
            rows = sorted((row.record_id, row.source) for row in self.rows.values() if row.vulnerability is item)
            if rows:
                result[item.canonical_id] = rows
        return result


class Feed:
    """An instance serving sources newest first, a page at a time, and records by identifier."""

    def __init__(self, sources: dict[str, list[dict]] | None = None, records: dict[str, dict] | None = None) -> None:
        """Serve these sources and, by identifier, these records."""
        self.sources = sources or {}
        self.records = records or {}
        self.kev: list[dict] = []
        self.pages: list[tuple[int, date]] = []

    def list_updated(self, source: str, since: date, page: int, per_page: int = 100) -> list[dict]:
        """One page of a source."""
        self.pages.append((page, since))
        return copy.deepcopy(self.sources.get(source, [])[(page - 1) * per_page : page * per_page])

    def bulk(self, ids: list[str], size: int = 100) -> dict[str, dict]:  # noqa: ARG002
        """The records the instance has under these identifiers."""
        return {identifier: copy.deepcopy(self.records[identifier]) for identifier in ids if identifier in self.records}

    def kev_since(self, since: date, page: int) -> tuple[list[dict], int]:  # noqa: ARG002
        """The KEV entries, all on the first page."""
        return (copy.deepcopy(self.kev) if page == 1 else []), len(self.kev)


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """The ingest without a database: a stand-in session, sync states, cache and log."""
    session = Session()
    states: dict[str, SimpleNamespace] = {}
    forgotten: list[str] = []
    logged: list[str] = []

    def state_of(source: str) -> SimpleNamespace:
        return states.setdefault(source, SimpleNamespace(watermark=None, last_success_at=None, last_status=None, last_count=None))

    monkeypatch.setattr(sync.db, "session", session, raising=False)
    monkeypatch.setattr(
        GcveRecord,
        "find_by_keys",
        classmethod(lambda _cls, keys: [session.rows[key] for key in keys if key in session.rows]),
    )
    monkeypatch.setattr(sync, "GcveSyncState", SimpleNamespace(get=state_of))
    monkeypatch.setattr(sync, "forget", lambda *identifiers: forgotten.extend(identifiers))
    monkeypatch.setattr(sync, "now_utc", lambda: WRITTEN)
    monkeypatch.setattr(sync, "logger", SimpleNamespace(exception=logged.append, warning=logged.append, info=logged.append))
    return SimpleNamespace(session=session, states=states, forgotten=forgotten, logged=logged)


def breaking(unreadable: set[str] | None) -> Callable[[dict, str], object]:
    """``normalize``, except that the records with these identifiers cannot be read (``None``: no record can)."""
    real = sync.normalize

    def normalize(raw: dict, source: str) -> object:
        if unreadable is None or sync.label_of(raw) in unreadable:
            msg = "this record cannot be read"
            raise RuntimeError(msg)
        return real(raw, source)

    return normalize


# --- one record that cannot be stored ----------------------------------------------------


def test_a_record_that_cannot_be_stored_costs_only_itself(store: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sync, "normalize", breaking({"CVE-2026-0002"}))
    records = [cve("CVE-2026-0003", stamp(1)), cve("CVE-2026-0002", stamp(2)), cve("CVE-2026-0001", stamp(3))]
    stats = sync.pull_source("cvelistv5", SETTINGS, sync.Ingestor(Feed({"cvelistv5": records}), NOW))

    assert (stats.fetched, stats.stored, stats.skipped, stats.failed) == (3, 2, 0, 1)
    assert sorted(store.session.shown()) == ["CVE-2026-0001", "CVE-2026-0003"]
    assert store.session.rolled_back == 1
    assert any("CVE-2026-0002 of cvelistv5" in line for line in store.logged)  # named in the log
    state = store.states["cvelistv5"]
    assert (state.last_status, state.last_count) == ("ok", 2)
    assert state.watermark == NOW - timedelta(minutes=1)  # the pull went on to the end


def test_the_watermark_does_not_pass_a_newest_record_that_failed(store: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    unreadable = {"CVE-2026-0003"}
    monkeypatch.setattr(sync, "normalize", breaking(unreadable))
    records = [cve("CVE-2026-0003", stamp(1)), cve("CVE-2026-0002", stamp(2))]
    feed = Feed({"cvelistv5": records})
    stats = sync.pull_source("cvelistv5", SETTINGS, sync.Ingestor(feed, NOW))
    assert (stats.stored, stats.failed) == (1, 1)
    assert store.states["cvelistv5"].watermark == NOW - timedelta(minutes=2)

    # It is tried again by the next pull, and stored once it can be.
    stats = sync.pull_source("cvelistv5", SETTINGS, sync.Ingestor(feed, NOW + timedelta(minutes=30)))
    assert (stats.stored, stats.skipped, stats.failed) == (0, 1, 1)
    unreadable.clear()
    stats = sync.pull_source("cvelistv5", SETTINGS, sync.Ingestor(feed, NOW + timedelta(minutes=60)))
    assert (stats.stored, stats.skipped, stats.failed) == (1, 1, 0)
    assert store.states["cvelistv5"].watermark == NOW - timedelta(minutes=1)


def test_many_failures_in_a_row_fail_the_pull_and_keep_its_watermark(store: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sync, "normalize", breaking(None))
    monkeypatch.setattr(sync, "MAX_FAILURES_IN_A_ROW", 5)
    records = [cve(f"CVE-2026-{number:04}", stamp(number)) for number in range(1, 30)]
    with pytest.raises(GcveError, match="5 records in a row could not be stored"):
        sync.pull_source("cvelistv5", SETTINGS, sync.Ingestor(Feed({"cvelistv5": records}), NOW))
    assert store.states["cvelistv5"].watermark is None  # the caller records the failure, nothing was passed over
    assert store.session.rolled_back == 5


def test_a_cve_named_by_another_record_that_cannot_be_stored_leaves_the_others(
    store: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sync, "normalize", breaking({"CVE-2026-0011"}))
    advisories = [ghsa("GHSA-aaaa-bbbb-0001", stamp(1), ["CVE-2026-0011"]), ghsa("GHSA-aaaa-bbbb-0002", stamp(2), ["CVE-2026-0012"])]
    named = {"CVE-2026-0011": cve("CVE-2026-0011", stamp(9)), "CVE-2026-0012": cve("CVE-2026-0012", stamp(9))}
    stats = sync.pull_source("github", SETTINGS, sync.Ingestor(Feed({"github": advisories}, named), NOW))
    assert (stats.stored, stats.failed) == (3, 1)
    assert store.session.rows["cve-2026-0012"].source == "cvelistv5"
    assert store.session.rows["cve-2026-0011"].source is None  # still only named


def test_a_kev_entry_that_cannot_be_read_costs_only_itself(store: SimpleNamespace) -> None:
    feed = Feed({"cvelistv5": [cve("CVE-2026-0021", stamp(1))]}, {"CVE-2026-0023": cve("CVE-2026-0023", stamp(5))})
    ingestor = sync.Ingestor(feed, NOW)
    sync.pull_source("cvelistv5", SETTINGS, ingestor)
    seen = {"first_seen_at": stamp(60)}
    feed.kev = [
        {"vulnerability": "CVE-2026-0022", "status": {"exploited": True}},  # no object where one belongs
        {"vulnerability": {"vulnId": "CVE-2026-0021"}, "status": {"exploited": True}, "gcve": {"origin_uuid": "catalog"}, "timestamps": seen},
        {"vulnerability": {"vulnId": "CVE-2026-0023"}, "status": {"exploited": True}, "gcve": {"origin_uuid": "catalog"}, "timestamps": seen},
    ]
    stats = sync.pull_kev(SETTINGS, ingestor)

    assert (stats.fetched, stats.stored, stats.failed) == (3, 2, 1)
    assert {item.canonical_id: item.kev for item in store.session.items} == {"CVE-2026-0021": True, "CVE-2026-0023": True}
    assert any("the KEV entry" in line for line in store.logged)
    # The catalogs have no retention that would pass a bad entry: the pull has to get past it itself.
    assert (store.states["kev"].last_status, store.states["kev"].watermark) == ("ok", NOW)


def test_a_record_is_named_in_the_log_whatever_it_looks_like() -> None:
    assert sync.label_of(cve("CVE-2026-0001", stamp(1))) == "CVE-2026-0001"
    assert sync.label_of({"id": "GHSA-aaaa-bbbb-cccc"}) == "GHSA-aaaa-bbbb-cccc"
    assert sync.label_of({"id": "two\nlines " + "x" * 500}).startswith("two lines xxx")
    assert len(sync.label_of({"id": "x" * 500})) == 200
    for junk in (None, 5, [], {}, {"cveMetadata": 5}, {"id": None}):
        assert sync.label_of(junk) == "a record without an identifier"


# --- reading again what may have arrived late ---------------------------------------------


def test_a_record_that_reaches_the_instance_late_is_still_stored(store: SimpleNamespace) -> None:
    first = [cve("CVE-2026-0031", stamp(10)), cve("CVE-2026-0030", stamp(30))]
    feed = Feed({"cvelistv5": first})
    sync.pull_source("cvelistv5", SETTINGS, sync.Ingestor(feed, NOW))
    assert store.states["cvelistv5"].watermark == NOW - timedelta(minutes=10)

    # Stamped before the newest record the first pull saw, listed only after it.
    feed.sources["cvelistv5"] = [first[0], cve("CVE-2026-0032", stamp(20)), first[1]]
    stats = sync.pull_source("cvelistv5", SETTINGS, sync.Ingestor(feed, NOW + timedelta(minutes=30)))
    assert (stats.fetched, stats.stored, stats.skipped) == (3, 1, 2)  # the two it has cost a lookup, not a write
    assert "CVE-2026-0032" in store.session.shown()
    assert store.states["cvelistv5"].watermark == NOW - timedelta(minutes=10)


@pytest.mark.usefixtures("store")
def test_a_source_quiet_for_longer_than_records_arrive_late_is_read_from_its_watermark() -> None:
    records = [cve("CVE-2026-0041", stamp(10)), cve("CVE-2026-0040", stamp(30))]
    feed = Feed({"cvelistv5": records})
    sync.pull_source("cvelistv5", SETTINGS, sync.Ingestor(feed, NOW))
    later = NOW + sync.LATE_ARRIVAL
    stats = sync.pull_source("cvelistv5", SETTINGS, sync.Ingestor(feed, later))
    assert stats.skipped == 2  # the pull before was within LATE_ARRIVAL of these stamps
    stats = sync.pull_source("cvelistv5", SETTINGS, sync.Ingestor(feed, later + timedelta(minutes=30)))
    assert (stats.fetched, stats.stored, stats.skipped) == (2, 0, 0)  # nothing looked up any more


def test_looking_back_stops_after_a_few_pages(store: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sync, "PAGE_SIZE", 10)
    # A burst: 100 records under one stamp, as distributions republish them.
    burst = [cve(f"CVE-2026-{number:04}", stamp(40)) for number in range(100)]
    feed = Feed({"osv_example": burst})
    stats = sync.pull_source("osv_example", SETTINGS, sync.Ingestor(feed, NOW))
    assert stats.stored == 100

    feed.pages.clear()
    ingestor = sync.Ingestor(feed, NOW + timedelta(minutes=30))
    stats = sync.pull_source("osv_example", SETTINGS, ingestor)
    assert len(feed.pages) == sync.LOOK_BACK_PAGES
    assert (stats.fetched, stats.stored, stats.skipped) == (10 * sync.LOOK_BACK_PAGES, 0, 10 * sync.LOOK_BACK_PAGES)
    assert ingestor.changed == 0  # read again, not written again
    assert store.session.rolled_back == 0


def test_how_far_back_a_pull_reads() -> None:
    watermark = NOW - timedelta(minutes=10)
    never = SimpleNamespace(last_success_at=None)
    assert sync._look_back(never, watermark, SETTINGS, NOW) == watermark  # a first pull has nothing to read again
    recent = SimpleNamespace(last_success_at=NOW - timedelta(minutes=30))
    assert sync._look_back(recent, watermark, SETTINGS, NOW) == NOW - timedelta(minutes=30) - sync.LATE_ARRIVAL
    quiet = SimpleNamespace(last_success_at=NOW - timedelta(minutes=30))
    old = NOW - timedelta(days=2)
    assert sync._look_back(quiet, old, SETTINGS, NOW) == old  # never forward of the watermark
    # After a long stop the watermark was moved up to what the retention keeps; so is this.
    stopped = SimpleNamespace(last_success_at=NOW - timedelta(days=60))
    kept = NOW - timedelta(days=SETTINGS.full_retention_days)
    assert sync._look_back(stopped, kept, SETTINGS, NOW) == kept


# --- unchanged means the same data --------------------------------------------------------


def test_a_record_read_again_is_written_only_when_its_data_changed(store: SimpleNamespace) -> None:
    ingestor = sync.Ingestor(Feed(), NOW)
    record = cve("CVE-2026-0051", stamp(10), score=9.8, epss=0.1)
    assert ingestor.ingest(copy.deepcopy(record), "cvelistv5") is True
    assert ingestor.ingest(copy.deepcopy(record), "cvelistv5") is False
    assert ingestor.changed == 1

    # The instance has new metadata for it; the record's own stamp is what it was.
    record[META] = {
        "epss": {"epss": 0.93, "percentile": 0.99, "date": "2026-12-02"},
        "nvd": json.dumps({"cve": {"weaknesses": [{"description": [{"lang": "en", "value": "CWE-787"}]}]}}),
        "examplevendor_vex": {"aggregate_severity": "Important", "product_status:known_affected": 3},
    }
    assert ingestor.ingest(copy.deepcopy(record), "cvelistv5") is True
    item = store.session.items[0]
    assert (item.epss, item.cwe_ids, item.vex_vendors, item.vex_known_affected) == (0.93, ["CWE-787"], ",examplevendor,", 3)
    assert ingestor.ingest(copy.deepcopy(record), "cvelistv5") is False


def test_a_vulnerability_is_stamped_when_it_is_written_not_when_the_pull_began(store: SimpleNamespace) -> None:
    ingestor = sync.Ingestor(Feed(), NOW)
    ingestor.ingest(cve("CVE-2026-0061", stamp(10)), "cvelistv5")
    item = store.session.items[0]
    # Forty minutes into the pull: whoever looked at the vulnerability in between sees it changed.
    assert item.last_synced == WRITTEN
    assert item.last_synced > NOW + timedelta(minutes=20)


def test_what_is_cached_of_a_changed_vulnerability_is_dropped_after_the_commit(store: SimpleNamespace) -> None:
    feed = Feed({"github": [ghsa("GHSA-aaaa-bbbb-0071", stamp(5), [])]})
    sync.pull_source("github", SETTINGS, sync.Ingestor(feed, NOW))
    assert store.forgotten == ["GHSA-aaaa-bbbb-0071"]
    store.forgotten.clear()
    sync.pull_source("github", SETTINGS, sync.Ingestor(feed, NOW + timedelta(minutes=30)))
    assert store.forgotten == []  # nothing changed, nothing dropped

    # Under its old identifier and its new one, when another record becomes the one shown.
    ingestor = sync.Ingestor(Feed(), NOW)
    ingestor.ingest(ghsa("GHSA-aaaa-bbbb-0072", stamp(4), ["CVE-2026-0072"]), "github")
    ingestor.ingest(cve("CVE-2026-0072", stamp(3)), "cvelistv5")
    assert ingestor.stale == {"GHSA-aaaa-bbbb-0072", "CVE-2026-0072"}
    ingestor.forget_stale()
    assert sorted(store.forgotten) == ["CVE-2026-0072", "GHSA-aaaa-bbbb-0072"]
    assert ingestor.stale == set()


# --- which record may write where ---------------------------------------------------------


def test_a_record_of_another_source_does_not_take_over_a_cve(store: SimpleNamespace) -> None:
    ingestor = sync.Ingestor(Feed(), NOW)
    ingestor.ingest(cve("CVE-2026-0081", stamp(30), title="The CNA's title", score=9.8), "cvelistv5")
    item = store.session.items[0]

    def shown() -> tuple:
        return item.canonical_source, item.kind, item.state, item.title, item.cvss_score

    own = ("cvelistv5", "CVE", "PUBLISHED", "The CNA's title", 9.8)
    # A GNA record carrying the CVE identifier and no GCVE identifier of its own.
    assert ingestor.ingest(cve("CVE-2026-0081", stamp(5), title="Somebody else's", state="REJECTED"), "gna-77") is False
    assert shown() == own
    # The same with a GCVE-0 identifier, which is the CVE again.
    zero = cve("CVE-2026-0081", stamp(4), title="Somebody else's", state="REJECTED")
    zero["cveMetadata"]["vulnId"] = "GCVE-0-2026-0081"
    assert ingestor.ingest(zero, "gna-77") is False
    # An OSV record whose id is the CVE identifier.
    assert (
        ingestor.ingest({"id": "CVE-2026-0081", "modified": stamp(3), "summary": "Withdrawn", "withdrawn": stamp(3)}, "osv_example") is False
    )
    assert shown() == own
    assert store.session.rows["cve-2026-0081"].source == "cvelistv5"
    # The CVE record itself is updated as ever.
    assert ingestor.ingest(cve("CVE-2026-0081", stamp(2), title="The CNA's new title", score=9.8), "cvelistv5") is True
    assert item.title == "The CNA's new title"


def test_records_that_name_a_cve_still_join_it(store: SimpleNamespace) -> None:
    ingestor = sync.Ingestor(Feed(), NOW)
    ingestor.ingest(cve("CVE-2026-0091", stamp(30), title="The CNA's title", score=9.8), "cvelistv5")
    native = cve("CVE-2026-0091", stamp(5), title="The GNA's view")
    native["cveMetadata"]["vulnId"] = "GCVE-77-2026-0001"
    assert ingestor.ingest(native, "gna-77") is True
    assert ingestor.ingest(ghsa("GHSA-aaaa-bbbb-0091", stamp(4), ["CVE-2026-0091"]), "github") is True
    assert store.session.shown() == {
        "CVE-2026-0091": [("CVE-2026-0091", "cvelistv5"), ("GCVE-77-2026-0001", "gna-77"), ("GHSA-aaaa-bbbb-0091", "github")],
    }
    assert store.session.items[0].title == "The CNA's title"


# --- an advisory about a CVE that is not here ------------------------------------------------


def ubuntu(cve_id: str, modified: str, release: str = "26.04", fixed: str | None = None, **extra: object) -> dict:
    """Ubuntu's record of a CVE, naming one package in one release."""
    events = [{"introduced": "0"}, *([{"fixed": fixed}] if fixed else [])]
    package = {"ecosystem": f"Ubuntu:{release}:LTS", "name": "widget", "purl": "pkg:deb/ubuntu/widget"}
    record = {"id": f"UBUNTU-{cve_id}", "modified": modified, "published": modified, "upstream": [cve_id]}
    return {**record, "affected": [{"package": package, "ranges": [{"type": "ECOSYSTEM", "events": events}]}], **extra}


@pytest.mark.parametrize(
    "raw",
    [
        ubuntu("CVE-2026-0211", stamp(5)),
        {**ubuntu("CVE-2026-0211", stamp(5)), "upstream": ["CVE-2026-0211", "CVE-2026-0212"]},  # a bundle, as ever
        {"id": "PYSEC-2026-211", "modified": stamp(5), "aliases": ["CVE-2026-0211"], "affected": []},
    ],
)
def test_an_advisory_about_a_cve_that_is_not_here_is_left_out(store: SimpleNamespace, raw: dict) -> None:
    ingestor = sync.Ingestor(Feed(), NOW)
    assert ingestor.ingest(raw, "osv_example") is False
    assert (store.session.shown(), ingestor.missing) == ({}, {})


# --- whose identifier it is --------------------------------------------------------------


def test_a_record_filed_under_a_cve_identifier_is_kept_until_the_cve_record_comes(store: SimpleNamespace) -> None:
    ingestor = sync.Ingestor(Feed(), NOW)
    # Not a view of another record: it links to nothing, least of all to itself.
    assert ingestor.ingest(cve("CVE-2026-0101", stamp(9), title="Filed by a GNA"), "gna-77") is True
    assert store.session.shown() == {"CVE-2026-0101": [("CVE-2026-0101", "gna-77")]}
    assert ingestor.missing == {}
    assert ingestor.ingest(cve("CVE-2026-0101", stamp(8), title="Filed by a GNA, updated"), "gna-77") is True  # its own row
    assert ingestor.ingest(cve("CVE-2026-0101", stamp(7), title="Another GNA's"), "gna-78") is False
    assert ingestor.ingest(cve("CVE-2026-0101", stamp(6), title="The CVE record", score=7.5), "cvelistv5") is True
    item = store.session.items[0]
    assert (item.canonical_source, item.kind, item.title) == ("cvelistv5", "CVE", "The CVE record")
    assert ingestor.ingest(cve("CVE-2026-0101", stamp(5), title="Filed by a GNA, again"), "gna-77") is False


def test_what_makes_a_record_a_guest_under_a_cve_identifier() -> None:
    def record(raw: dict, source: str) -> object:
        return sync.normalize(raw, source)

    native = cve("CVE-2026-0111", stamp(1))
    native["cveMetadata"]["vulnId"] = "GCVE-77-2026-0002"
    assert not sync.is_guest(record(cve("CVE-2026-0111", stamp(1)), "cvelistv5"))
    assert not sync.is_guest(record(native, "gna-77"))  # filed under its own identifier
    assert not sync.is_guest(record(ghsa("GHSA-aaaa-bbbb-0111", stamp(1), ["CVE-2026-0111"]), "github"))
    assert not sync.is_guest(record({"id": "PYSEC-2026-111", "modified": stamp(1)}, "pysec"))
    assert sync.is_guest(record(cve("CVE-2026-0111", stamp(1)), "gna-77"))
    assert sync.is_guest(record({"id": "CVE-2026-0111", "modified": stamp(1)}, "osv_example"))


def test_an_advisory_naming_several_cves_does_not_fold_them_into_one(store: SimpleNamespace) -> None:
    ingestor = sync.Ingestor(Feed(), NOW)
    advisory = ghsa("GHSA-aaaa-bbbb-0121", stamp(5), ["CVE-2026-0121", "CVE-2026-0122", "PYSEC-2026-121"])
    ingestor.ingest(advisory, "github")
    # What it says is the same vulnerability is kept for later; the CVEs are vulnerabilities of their own.
    assert sorted(store.session.rows) == ["ghsa-aaaa-bbbb-0121", "pysec-2026-121"]
    ingestor.ingest(cve("CVE-2026-0122", stamp(3)), "cvelistv5")
    ingestor.ingest(cve("CVE-2026-0121", stamp(4)), "cvelistv5")
    assert store.session.shown() == {
        "GHSA-aaaa-bbbb-0121": [("GHSA-aaaa-bbbb-0121", "github"), ("PYSEC-2026-121", None)],
        "CVE-2026-0122": [("CVE-2026-0122", "cvelistv5")],
        "CVE-2026-0121": [("CVE-2026-0121", "cvelistv5")],
    }


def test_a_cve_record_does_not_join_another_cve_through_a_reference(store: SimpleNamespace) -> None:
    ingestor = sync.Ingestor(Feed(), NOW)
    ingestor.ingest(cve("CVE-2026-0131", stamp(9)), "cvelistv5")
    # A reference to a second CVE in the first one's vulnerability, as earlier pulls left them.
    reference = GcveRecord("cve-2026-0132", "CVE-2026-0132", None)
    reference.vulnerability = store.session.items[0]
    store.session.add(reference)
    ingestor.ingest(cve("CVE-2026-0132", stamp(3)), "cvelistv5")
    assert store.session.shown() == {
        "CVE-2026-0131": [("CVE-2026-0131", "cvelistv5")],
        "CVE-2026-0132": [("CVE-2026-0132", "cvelistv5")],
    }


# --- retention ----------------------------------------------------------------------------


def test_retention_locks_the_rows_it_judges() -> None:
    cutoff = NOW - timedelta(days=14)
    sql = str(sync.past_retention(cutoff, 500).compile(dialect=postgresql.dialect()))
    # Judged and then deleted by id: locked in between, so that a star or an update is not lost.
    assert sql.rstrip().endswith("FOR UPDATE")
    assert "gcve_vulnerability.last_synced <" in sql
    assert "gcve_vulnerability.id >" in sql
    assert "ORDER BY gcve_vulnerability.id" in sql
