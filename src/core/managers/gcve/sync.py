"""Pulling the GCVE feed into the database, merging its records, and forgetting old data.

**Pull.** Each source is read with ``since=`` (a day) newest-updated first, page by page, until
the records are older than what the last pull saw (its watermark), and then a little further:
records reach the instance some time after the stamp they carry, so what is stamped up to
:data:`LATE_ARRIVAL` before the previous pull is read again, at most :data:`LOOK_BACK_PAGES`
pages of it. A record read again is stored only when what would be stored differs from what is,
which is also the case when just the metadata the instance adds to it (EPSS, NVD, VEX) changed.
A record that cannot be stored is logged, counted and left out, and the pull goes on
(:meth:`Ingestor.contained`). The watermark never moves past now: some records carry dates in
the future.

**Merge.** A record that names exactly one CVE (an OSV alias, a GNA ``cveId``) is another view
of that CVE and joins its vulnerability (:func:`normalize.link_target`). The identifiers records
mention are kept as references, so a record arriving later finds its vulnerability, and two
vulnerabilities that turn out to be one are merged (the stars, votes and comments go along).
OSV advisories (PYSEC, RUSTSEC, distributions) only enrich vulnerabilities the feed carries: one
naming a CVE that is not here is skipped, and one bundling several CVEs always is. A GHSA or
GCVE record naming a CVE that is not here brings that CVE along. Two CVEs are never one
vulnerability. A CVE identifier belongs to the CVE record: a record of another kind that comes
under it (a GNA record with a ``cveId`` and no GCVE identifier, an OSV record whose id is a CVE)
never replaces what another source stored there (:func:`is_guest`).

**Retention.** After ``full_retention_days`` without an update a vulnerability somebody marked
(star, vote, comment) is slimmed - its records' data is dropped and downloaded again when it is
opened - and any other is deleted. It comes back if the instance updates it again.
"""

from __future__ import annotations

import fnmatch
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import sqlalchemy as sa
from managers.db_manager import db
from managers.gcve import compose as composer
from managers.gcve.client import PAGE_SIZE, GcveError, GcveTooLargeError
from managers.gcve.detail import forget
from managers.gcve.normalize import (
    KIND_CVE,
    KIND_OSV,
    MAX_ID_LENGTH,
    SKIP,
    NormalizedRecord,
    display_id,
    gcve_vuln_id,
    guess_source,
    kind_of,
    link_target,
    normalize,
    parse_datetime,
    priority,
    record_key,
    trim,
    upstream_updated,
)
from managers.log_manager import logger
from model.gcve import (
    SLIM_DESCRIPTION_LENGTH,
    GcveRecord,
    GcveSyncState,
    GcveVulnerability,
    GcveVulnerabilityProduct,
    GcveVulnerabilityVote,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from datetime import date

    from managers.gcve.client import GcveClient
    from managers.gcve.settings import GcveSettings

MAX_PAGES = 1000
MAX_RECORDS = MAX_PAGES * PAGE_SIZE
# Page sizes to fall back to, in turn, when a page is too large to read.
SMALLER_PAGES = (10, 1)
# Records updated this far in the future are believed only up to now.
FUTURE_TOLERANCE = timedelta(hours=1)
WATERMARK_OVERLAP = timedelta(minutes=5)
# A record reaches the instance some time after the stamp it carries (on db.gcve.eu the newest
# record of a source is half an hour to an hour old), and not in the order of the stamps: one
# stamped before the newest record a pull saw can arrive after that pull. So a pull reads again
# what is stamped up to this long before the pull before it; what it holds already costs a
# lookup, not a write.
LATE_ARRIVAL = timedelta(hours=2)
# ... but only so many pages of it. Sources republish in bursts (Ubuntu: thousands of records
# under one stamp, half a megabyte each), and every pull of the next hours would download the
# whole burst again.
LOOK_BACK_PAGES = 3
# So many records in a row that cannot be stored are not the records' fault (the database is
# away, a column is missing): the pull fails and its watermark stays.
MAX_FAILURES_IN_A_ROW = 20
RETENTION_BATCH = 500
MAX_ALIAS_REFERENCES = 50
MAX_PRODUCT_ROWS = 200
COMMENT_SEPARATOR = "<hr>"
SOURCE_ORDER = ("cvelistv5", "gna-", "github")


def now_utc() -> datetime:
    """The current time, in UTC."""
    return datetime.now(UTC)


# --- sources -----------------------------------------------------------------------------


def expand_sources(patterns: list[str], available: list[str]) -> list[str]:
    """The sources to pull: the configured names, with ``gna-*`` and ``osv_*`` expanded.

    CVE records go first, then GCVE-native ones, then GHSA, then the OSV advisories, so a record
    naming a CVE usually finds it already stored.
    """
    result: list[str] = []
    for pattern in patterns:
        if any(character in pattern for character in "*?["):
            matches = [name for name in available if fnmatch.fnmatchcase(name, pattern)]
        else:
            matches = [pattern]
        result += [name for name in matches if name not in result]

    def rank(name: str) -> tuple[int, str]:
        for index, prefix in enumerate(SOURCE_ORDER):
            if name == prefix or (prefix.endswith("-") and name.startswith(prefix)):
                return index, name
        return len(SOURCE_ORDER), name

    return sorted(result, key=rank)


# --- merging -----------------------------------------------------------------------------


def _row_priority(row: GcveRecord) -> int:
    """How a record without data would rank as main record, judged by its identifier."""
    return {KIND_CVE: 0, "GCVE": 1, "GHSA": 2}.get(kind_of(row.record_id), 3)


def _has_cve_record(item: GcveVulnerability) -> bool:
    return any(row.source and kind_of(row.record_id) == KIND_CVE for row in item.records)


def is_guest(record: NormalizedRecord) -> bool:
    """Whether a record comes under a CVE identifier without being the CVE record.

    A CVE identifier names the record of the CVE programme (``cvelistv5``, or a bulk answer in
    the same format). A GNA record that carries a ``cveId`` but no GCVE identifier, or a GCVE-0
    one, and an OSV record whose id is a CVE identifier end up under the same key. Such a guest
    is stored while nobody else holds the key, and gives way to the CVE record; it never
    replaces what another source stored (:meth:`Ingestor.ingest`).
    """
    return record.kind != KIND_CVE and kind_of(record.record_id) == KIND_CVE


def label_of(raw: object) -> str:
    """What to call a record in the log; never fails, whatever the record looks like."""
    identifier = None
    if isinstance(raw, dict):
        metadata = raw.get("cveMetadata") if isinstance(raw.get("cveMetadata"), dict) else {}
        identifier = gcve_vuln_id(raw) or metadata.get("cveId") or raw.get("id")
    return " ".join(str(identifier or "a record without an identifier").split())[:MAX_ID_LENGTH]


def merge_into(source: GcveVulnerability, target: GcveVulnerability) -> None:
    """Fold one vulnerability into another: records, team marks, comments and votes go along."""
    for row in list(source.records):
        row.vulnerability = target
    target.read = bool(target.read and source.read)
    target.important = bool(target.important or source.important)
    comments = [text for text in ((target.comments or "").strip(), (source.comments or "").strip()) if text]
    target.comments = COMMENT_SEPARATOR.join(comments)
    target.kev_catalogs = sorted(set(target.kev_catalogs or []) | set(source.kev_catalogs or [])) or None
    target.first_seen = min(filter(None, (target.first_seen, source.first_seen)), default=target.first_seen)
    taken = {vote.user_id for vote in GcveVulnerabilityVote.query.filter_by(vulnerability_id=target.id)}
    for vote in GcveVulnerabilityVote.query.filter_by(vulnerability_id=source.id).all():
        if vote.user_id in taken:
            db.session.delete(vote)
        else:
            vote.vulnerability_id = target.id
    db.session.flush()
    db.session.delete(source)
    db.session.flush()
    target.recount_votes()


def _set_products(item: GcveVulnerability, products: list) -> None:
    wanted = []
    seen: set[tuple[str, str]] = set()
    for product in products:
        key = ((product.vendor or "").lower(), product.product.lower())
        if key not in seen:
            seen.add(key)
            wanted.append((product.vendor, product.product))
        if len(wanted) >= MAX_PRODUCT_ROWS:
            break
    current = [(row.vendor, row.product) for row in item.products]
    if current == wanted:
        return
    item.products.clear()
    for vendor, product in wanted:
        item.products.append(GcveVulnerabilityProduct(vendor, product))


def _clamp(value: datetime | None, now: datetime) -> datetime | None:
    if value is None:
        return None
    return min(value, now)


def refresh_kev(item: GcveVulnerability) -> None:
    """Derive the KEV flag from what CISA-ADP and the KEV catalogs say."""
    item.kev = bool(item.kev_adp or item.kev_catalogs)


def update_significance(item: GcveVulnerability) -> None:
    """Remember what the reader saw; mark the vulnerability unread when that changed enough."""
    signature = composer.significance(item.cvss_severity, bool(item.kev), item.ssvc_exploitation, item.canonical_id)
    if item.read and composer.is_significant_change(item.significance, signature):
        item.read = False
    item.significance = signature


def recompute(item: GcveVulnerability, now: datetime) -> None:
    """Compose a vulnerability again from the data of its records."""
    rows = [row for row in item.records if row.source]
    records: list[NormalizedRecord] = []
    for row in rows:
        if row.raw is not None:
            record = normalize(row.raw, row.source)
            if record is not None:
                records.append(record)
    if not records:
        return
    composed = composer.compose(records)
    best = min(priority(record) for record in records)
    # A slimmed record that would be the main one: keep what the vulnerability shows and only
    # fill its gaps from the newer records.
    gaps_only = any(row.raw is None and _row_priority(row) < best for row in rows)

    def put(attribute: str, value: object) -> None:
        if not gaps_only or getattr(item, attribute) in (None, "", []):
            setattr(item, attribute, value)

    if not gaps_only:
        item.canonical_id = composed.canonical_id
        item.canonical_source = composed.canonical_source
        item.kind = composed.kind
        item.state = composed.state
        item.is_slim = False
    put("title", composed.title)
    put("description", composed.description)
    put("published", _clamp(composed.published, now))
    put("updated", _clamp(composed.updated, now))
    put("assigner", composed.assigner)
    if composed.cvss is not None and (not gaps_only or item.cvss_score is None):
        item.cvss_score = composed.cvss.score
        item.cvss_severity = composed.cvss.severity
        item.cvss_version = composed.cvss.version
        item.cvss_vector = composed.cvss.vector
        item.cvss_source = composed.cvss.source
    elif not gaps_only and composed.cvss is None:
        item.cvss_score = item.cvss_severity = item.cvss_version = item.cvss_vector = item.cvss_source = None
    if composed.epss is not None or not gaps_only:
        item.epss = composed.epss
        item.epss_percentile = composed.epss_percentile
        item.epss_date = composed.epss_date
    put("ssvc_exploitation", composed.ssvc_exploitation)
    put("ssvc_automatable", composed.ssvc_automatable)
    put("ssvc_technical_impact", composed.ssvc_technical_impact)
    item.kev_adp = bool(item.kev_adp and gaps_only) or composed.kev_date is not None
    if composed.kev_date and (item.kev_date is None or composed.kev_date < item.kev_date):
        item.kev_date = composed.kev_date
    refresh_kev(item)
    if composed.vex or not gaps_only:
        item.vex_vendors = composed.vex_vendors
        item.vex_severity_rank = composed.vex_severity_rank
        item.vex_known_affected = composed.vex_known_affected
    put("cwe_ids", composed.cwe_ids or None)
    if composed.products or not gaps_only:
        _set_products(item, composed.products)
    item.last_synced = now
    update_significance(item)


@dataclass
class IngestStats:
    """What a pull did; ``failed`` are the records (or KEV entries) that could not be stored."""

    fetched: int = 0
    stored: int = 0
    skipped: int = 0
    failed: int = 0


class Ingestor:
    """Stores records of the feed, merging them into vulnerabilities."""

    def __init__(self, client: GcveClient, now: datetime | None = None) -> None:
        """Create an ingestor; ``client`` fetches the CVEs records name but the feed lacks."""
        self.client = client
        self.now = now or now_utc()
        self.missing: dict[str, str] = {}  # CVE key -> display id, to fetch after the page
        self.changed = 0
        self.failed = 0  # what could not be stored and was left out
        self._failed_in_a_row = 0
        self.stale: set[str] = set()  # the vulnerabilities whose cached parts are out of date

    def contained(self, label: str, action: Callable[[], bool]) -> bool | None:
        """Do the work of one record so that its failure costs that record only.

        The work runs in a savepoint: what it wrote before failing is undone, what the pull
        stored before it stays, and the pull goes on. The failure is logged and counted.

        Args:
            label: What the log calls the record.
            action: The work; it returns whether anything changed.

        Returns:
            What the action returned, ``None`` when it failed.

        Raises:
            GcveError: When :data:`MAX_FAILURES_IN_A_ROW` records in a row failed.
        """
        # Outside the try: a session that cannot open a savepoint is no record's fault.
        savepoint = db.session.begin_nested()
        try:
            with savepoint:
                result = action()
        except Exception:
            logger.exception(f"GCVE: could not store {label}, leaving it out")
            self.failed += 1
            self._failed_in_a_row += 1
            if self._failed_in_a_row >= MAX_FAILURES_IN_A_ROW:
                msg = f"{self._failed_in_a_row} records in a row could not be stored, the last one {label}"
                raise GcveError(msg) from None
            return None
        self._failed_in_a_row = 0
        return result

    def ingest_safely(self, raw: dict, source: str) -> bool | None:
        """Store one record (:meth:`ingest`); ``None`` when it could not be stored (:meth:`contained`)."""
        return self.contained(f"{label_of(raw)} of {source}", lambda: self.ingest(raw, source))

    def forget_stale(self) -> None:
        """Drop what is cached of the vulnerabilities that changed; to call once they are committed."""
        if self.stale:
            forget(*self.stale)
            self.stale.clear()

    def _recompute(self, item: GcveVulnerability) -> None:
        """Compose a vulnerability again; what is cached under its old or its new identifier is out of date."""
        self.stale.add(item.canonical_id)
        # The time of the write, not of the pull's start: a pull runs for minutes, a backfill
        # for hours, and what is stamped earlier than it was stored looks older than it is, to
        # the retention and to whoever asks what changed since they last looked.
        recompute(item, now_utc())
        self.stale.add(item.canonical_id)

    def ingest(self, raw: dict, source: str) -> bool:
        """Store one record. Returns whether anything changed."""
        trimmed = trim(raw)
        record = normalize(trimmed, source)
        if record is None:
            return False
        target = link_target(record)
        if target == SKIP:
            return False
        own_key = record.key
        target_key = record_key(target) if target else None
        rows = {row.key: row for row in GcveRecord.find_by_keys([key for key in (own_key, target_key) if key])}
        own_row = rows.get(own_key)
        target_row = rows.get(target_key) if target_key else None
        stamp = upstream_updated(trimmed)

        if own_row is not None and own_row.source and own_row.source != source and is_guest(record):
            # Another source's row, and this is not the record its identifier names: no takeover.
            return False
        # Compared by content, not by the record's own stamp: the stamp stays when only the
        # metadata the instance adds changed (EPSS, NVD's score and CPEs, VEX).
        unchanged = own_row is not None and own_row.source and own_row.raw is not None and own_row.raw == trimmed
        if unchanged and (target_row is None or target_row.vulnerability_id == own_row.vulnerability_id):
            return False
        if target_key and target_row is None:
            if record.kind == KIND_OSV and own_row is None:
                # An advisory about a vulnerability the feed does not carry: nothing to enrich.
                return False
            if kind_of(target) == KIND_CVE:
                self.missing[target_key] = display_id(target)

        # Two CVEs never merge: a CVE record does not join the vulnerability of another CVE that
        # merely holds a reference to it (left by an advisory naming both), it gets its own.
        stray = own_row is not None and not own_row.source and record.kind == KIND_CVE and _has_cve_record(own_row.vulnerability)
        if (own_row is None and target_row is None) or stray:
            item = GcveVulnerability(record.record_id)
            db.session.add(item)
            db.session.flush()
        elif own_row is None:
            item = target_row.vulnerability
        elif target_row is None or target_row.vulnerability_id == own_row.vulnerability_id:
            item = own_row.vulnerability
        else:
            item = target_row.vulnerability
            previous = own_row.vulnerability
            if _has_cve_record(previous) and _has_cve_record(item):
                # Two CVEs never merge: the record only moves to the CVE it names now.
                own_row.vulnerability = item
                db.session.flush()
                self._recompute(previous)
            else:
                self.stale.add(previous.canonical_id)
                merge_into(previous, item)

        if own_row is None:
            own_row = GcveRecord(own_key, record.record_id, source)
            own_row.vulnerability = item
            db.session.add(own_row)
        own_row.record_id = record.record_id
        own_row.source = source
        own_row.raw = trimmed
        own_row.upstream_updated = stamp
        own_row.synced_at = self.now
        own_row.vulnerability = item
        if target_key and target_row is None:
            reference = GcveRecord(target_key, display_id(target), None)
            reference.vulnerability = item
            db.session.add(reference)
        self._add_references(item, record, {own_key, target_key})
        db.session.flush()
        self._recompute(item)
        db.session.flush()
        self.changed += 1
        return True

    def _add_references(self, item: GcveVulnerability, record: NormalizedRecord, known: set[str | None]) -> None:
        """Keep the identifiers a record says are the same vulnerability, unless taken.

        The CVEs of a record naming several are not: each is a vulnerability of its own, and a
        reference here would fold the CVE records that arrive later into this one.
        """
        aliases = record.aliases
        if len({record_key(cve) for cve in record.cve_ids}) > 1:
            aliases = [alias for alias in aliases if kind_of(alias) != KIND_CVE]
        wanted = {record_key(alias): alias for alias in aliases[:MAX_ALIAS_REFERENCES] if record_key(alias) not in known}
        if not wanted:
            return
        taken = {row.key for row in GcveRecord.find_by_keys(list(wanted))}
        for key, alias in wanted.items():
            if key not in taken:
                reference = GcveRecord(key, display_id(alias), None)
                reference.vulnerability = item
                db.session.add(reference)

    def fetch_missing(self) -> int:
        """Fetch the CVEs that GHSA or GCVE records named but the feed did not bring."""
        if not self.missing:
            return 0
        wanted = dict(self.missing)
        self.missing.clear()
        try:
            found = self.client.bulk(list(wanted.values()))
        except GcveError as error:
            logger.warning(f"GCVE: could not fetch {len(wanted)} CVEs named by other records: {error}")
            return 0
        stored = 0
        for raw in found.values():
            if self.ingest_safely(raw, guess_source(raw)):
                stored += 1
        self.missing.clear()
        db.session.commit()
        return stored


# --- pulling -----------------------------------------------------------------------------


def _start_watermark(state: GcveSyncState, settings: GcveSettings, now: datetime) -> datetime:
    watermark = state.watermark.astimezone(UTC) if state.watermark else now - timedelta(days=settings.backfill_days)
    # What is older than the retention would be forgotten again right away.
    return max(watermark, now - timedelta(days=settings.full_retention_days))


def _look_back(state: GcveSyncState, watermark: datetime, settings: GcveSettings, now: datetime) -> datetime:
    """The stamp down to which a pull reads: the watermark, or earlier while late records may still come.

    What is stamped more than :data:`LATE_ARRIVAL` before the previous pull has arrived by now,
    so a source that has been quiet that long is read from its watermark, as before.
    """
    if state.last_success_at is None:
        return watermark
    settled = state.last_success_at.astimezone(UTC) - LATE_ARRIVAL
    return min(watermark, max(settled, now - timedelta(days=settings.full_retention_days)))


def updated_pages(client: GcveClient, source: str, since: date) -> Iterator[tuple[list[dict], bool]]:
    """A source's records updated since a day, newest first, a page at a time, and whether it is the last.

    A page too large to read is asked for again in smaller pages, which then serve the rest of
    the pull. A single record too large even alone is skipped. Ends early, without a last page,
    after :data:`MAX_RECORDS`.
    """
    offset = 0
    size = PAGE_SIZE
    while offset < MAX_RECORDS:
        try:
            # Offsets stay multiples of the page size: each size divides the one before.
            records = client.list_updated(source, since, offset // size + 1, per_page=size)
        except GcveTooLargeError as error:
            smaller = [value for value in SMALLER_PAGES if value < size]
            if smaller:
                logger.info(f"GCVE: {source} pages of {size} are too large, asking for {smaller[0]} at a time")
                size = smaller[0]
            else:
                logger.warning(f"GCVE: skipping a {source} record too large to read: {error}")
                offset += 1
            continue
        last = len(records) < size
        yield records, last
        if last:
            return
        offset += size


def pull_source(source: str, settings: GcveSettings, ingestor: Ingestor, keep_alive: Callable[[], None] | None = None) -> IngestStats:
    """Pull one source from its watermark up to now, and what may have arrived late behind it."""
    now = ingestor.now
    state = GcveSyncState.get(source)
    db.session.add(state)
    watermark = _start_watermark(state, settings, now)
    oldest = _look_back(state, watermark, settings, now)
    since = (oldest - WATERMARK_OVERLAP).date()
    newest = watermark
    stats = IngestStats()
    failed = ingestor.failed
    behind = 0  # pages that held nothing newer than the watermark
    for records, last in updated_pages(ingestor.client, source, since):
        done = last
        ahead = False
        for raw in records:
            stats.fetched += 1
            stamp = parse_datetime(upstream_updated(raw))
            if stamp is not None and stamp <= oldest:
                done = True  # newest first: the rest of the source is older still
                continue
            ahead = ahead or stamp is None or stamp > watermark
            changed = ingestor.ingest_safely(raw, source)
            if changed is None:
                # Not stored, so the watermark does not move to it: the next pulls try it
                # again for as long as they read that far back.
                continue
            if changed:
                stats.stored += 1
            else:
                stats.skipped += 1
            if stamp is not None and newest < stamp <= now + FUTURE_TOLERANCE:
                newest = stamp
        db.session.commit()
        stats.stored += ingestor.fetch_missing()
        ingestor.forget_stale()
        if keep_alive:
            keep_alive()
        if not ahead:
            behind += 1
            done = done or behind >= LOOK_BACK_PAGES
        if done:
            break
    else:
        logger.warning(f"GCVE: {source} has more than {MAX_RECORDS} updates; the rest is skipped")
        newest = now
    stats.failed = ingestor.failed - failed
    state = GcveSyncState.get(source)
    db.session.add(state)
    state.watermark = min(newest, now)
    state.last_run_at = now
    state.last_success_at = now
    state.last_status = "ok"
    state.last_error = None
    state.last_count = stats.stored
    db.session.commit()
    return stats


def apply_kev_entry(item: GcveVulnerability, entry: dict) -> None:
    """Note what one KEV catalog says about a vulnerability."""
    origin = str(((entry.get("gcve") or {}).get("origin_uuid")) or (entry.get("uuid") or ""))
    exploited = bool((entry.get("status") or {}).get("exploited"))
    catalogs = set(item.kev_catalogs or [])
    if exploited:
        catalogs.add(origin)
        timestamps = entry.get("timestamps") or {}
        seen = parse_datetime(timestamps.get("first_seen_at")) or parse_datetime(timestamps.get("asserted_at"))
        if seen and (item.kev_date is None or seen < item.kev_date):
            item.kev_date = seen
    else:
        catalogs.discard(origin)
    item.kev_catalogs = sorted(catalogs) or None
    refresh_kev(item)
    update_significance(item)


def _kev_keys(entry: dict) -> list[str]:
    vulnerability = entry.get("vulnerability") or {}
    identifiers = [vulnerability.get("vulnId"), *(vulnerability.get("altId") or [])]
    return [record_key(identifier) for identifier in identifiers if isinstance(identifier, str) and identifier.strip()]


def _kev_label(entry: dict) -> str:
    """What to call a KEV entry in the log; never fails, whatever the entry looks like."""
    vulnerability = entry.get("vulnerability") if isinstance(entry.get("vulnerability"), dict) else {}
    name = vulnerability.get("vulnId") or entry.get("uuid") or "without an identifier"
    return "the KEV entry " + " ".join(str(name).split())[:MAX_ID_LENGTH]


def _apply_kev(entry: dict) -> bool:
    """Note a KEV entry on the stored vulnerability it names; False when the feed holds none."""
    rows = GcveRecord.find_by_keys(_kev_keys(entry))
    if not rows:
        return False
    apply_kev_entry(rows[0].vulnerability, entry)
    return True


def pull_kev(settings: GcveSettings, ingestor: Ingestor) -> IngestStats:
    """Pull the KEV catalogs: flag exploited vulnerabilities, fetching any the feed lacks.

    An entry or a fetched record that cannot be stored is left out like a record of a source is
    (:meth:`Ingestor.contained`): the catalogs have no retention that would ever pass it.

    Returns:
        The entries read (``fetched``), applied (``stored``) and left out (``failed``).
    """
    now = ingestor.now
    state = GcveSyncState.get("kev")
    db.session.add(state)
    watermark = state.watermark.astimezone(UTC) if state.watermark else now - timedelta(days=settings.backfill_days)
    since = (watermark - timedelta(days=1)).date()
    entries: list[dict] = []
    for page in range(1, MAX_PAGES + 1):
        batch, total = ingestor.client.kev_since(since, page)
        entries += batch
        if not batch or len(entries) >= total:
            break
    pending: list[dict] = []
    applied = 0
    failed = ingestor.failed

    def note(entry: dict) -> bool:
        """Apply an entry; an exploited vulnerability the feed lacks waits to be fetched."""
        if _apply_kev(entry):
            return True
        if (entry.get("status") or {}).get("exploited") and _kev_keys(entry):
            pending.append(entry)
        return False

    for entry in entries:
        if ingestor.contained(_kev_label(entry), lambda entry=entry: note(entry)):
            applied += 1
    db.session.commit()
    if pending:
        identifiers = sorted({str((entry.get("vulnerability") or {}).get("vulnId")) for entry in pending})
        try:
            found = ingestor.client.bulk(identifiers)
        except GcveError as error:
            logger.warning(f"GCVE: could not fetch {len(identifiers)} exploited vulnerabilities: {error}")
            found = {}
        for raw in found.values():
            ingestor.ingest_safely(raw, guess_source(raw))
        db.session.commit()
        for entry in pending:
            if ingestor.contained(_kev_label(entry), lambda entry=entry: _apply_kev(entry)):
                applied += 1
        db.session.commit()
        ingestor.forget_stale()
    state = GcveSyncState.get("kev")
    db.session.add(state)
    state.watermark = now
    state.last_run_at = now
    state.last_success_at = now
    state.last_status = "ok"
    state.last_error = None
    state.last_count = applied
    db.session.commit()
    return IngestStats(fetched=len(entries), stored=applied, failed=ingestor.failed - failed)


def record_failure(source: str, error: Exception, now: datetime) -> None:
    """Note that a pull failed; its watermark stays where it was."""
    db.session.rollback()
    state = GcveSyncState.get(source)
    db.session.add(state)
    state.last_run_at = now
    state.last_status = "error"
    state.last_error = str(error)[:500]
    db.session.commit()


# --- retention ---------------------------------------------------------------------------


def slim(item: GcveVulnerability) -> None:
    """Drop the records' data of a vulnerability; its scores, products and marks stay."""
    for row in item.records:
        row.raw = None
    if item.description and len(item.description) > SLIM_DESCRIPTION_LENGTH:
        item.description = item.description[: SLIM_DESCRIPTION_LENGTH - 1].rstrip() + "…"
    item.is_slim = True


def past_retention(cutoff: datetime, last_id: int) -> sa.Select:
    """A batch of the vulnerabilities not updated since the cutoff, locked until the batch is committed.

    Locked, because they are judged here and then deleted by id: a star given or an update
    stored in between would go with the row. Read under the lock, a row is as it is now, and
    one that was updated meanwhile is no longer in the batch.
    """
    return (
        sa.select(GcveVulnerability)
        .where(GcveVulnerability.last_synced < cutoff, GcveVulnerability.id > last_id)
        .order_by(GcveVulnerability.id)
        .limit(RETENTION_BATCH)
        .with_for_update()
    )


def retention(settings: GcveSettings, now: datetime | None = None, keep_alive: Callable[[], None] | None = None) -> tuple[int, int]:
    """Slim the marked vulnerabilities not updated for the retention period; delete the rest.

    The caller holds the pull's lock (``gcve_manager``), ``keep_alive`` renews it between batches.

    Returns:
        How many were slimmed and how many deleted.
    """
    now = now or now_utc()
    cutoff = now - timedelta(days=settings.full_retention_days)
    slimmed = deleted = 0
    last_id = 0
    while True:
        batch = db.session.scalars(past_retention(cutoff, last_id)).all()
        if not batch:
            break
        last_id = batch[-1].id
        doomed = []
        for item in batch:
            if not item.touched:
                doomed.append(item.id)
            elif not item.is_slim:
                slim(item)
                slimmed += 1
        if doomed:
            # The children go by ON DELETE CASCADE.
            GcveVulnerability.query.filter(GcveVulnerability.id.in_(doomed)).delete(synchronize_session=False)
            deleted += len(doomed)
        db.session.commit()
        db.session.expunge_all()
        if keep_alive:
            keep_alive()
    return slimmed, deleted


def describe(stats: dict[str, IngestStats]) -> str:
    """A log line about a sync."""
    return json.dumps({source: stat.__dict__ for source, stat in stats.items()})
