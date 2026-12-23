"""The detail of a GCVE vulnerability and its lazily loaded parts, cached in Redis.

A vulnerability within the retention period is shown from its stored records. A slimmed one is
downloaded again (the bulk endpoint, with metadata) and kept in Redis for ``cache_ttl_hours``.
The timeline, the VEX statements and VLAI are never stored: they are fetched when a tab first
needs them and cached the same way. What is cached of a vulnerability is dropped when a pull
changes it (:func:`forget`). The scheduler empties the cache when it starts
(:func:`flush_cache`), so a restart of Taranis forgets everything downloaded.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import TYPE_CHECKING, Any

from managers.cache_manager import redis_client
from managers.gcve import compose as composer
from managers.gcve import euvd, gna
from managers.gcve.normalize import display_id, normalize, record_key, trim
from managers.log_manager import logger

if TYPE_CHECKING:
    from collections.abc import Callable

    from managers.gcve.client import GcveClient
    from managers.gcve.settings import GcveSettings
    from model.gcve import GcveVulnerability

CACHE_PREFIX = "gcve:cache:"
TIMELINE_LIMIT = 300
NOTE_LENGTH = 2000
MAX_RELATED_PER_SOURCE = 500
# The parts cached under a vulnerability's identifier. A resolved search ("resolve") is cached
# under its own identifier and says nothing about one vulnerability.
VULNERABILITY_PARTS = ("detail", "timeline", "euvd", "vex", "vlai")
# The CSAF product statuses, in the order the GUI lists them.
VEX_PRODUCT_STATUSES = ("known_affected", "fixed", "known_not_affected", "under_investigation")


def cache_key(part: str, identifier: str) -> str:
    """The Redis key of a cached part of a vulnerability."""
    return f"{CACHE_PREFIX}{part}:{record_key(identifier)}"


def cached(part: str, identifier: str, settings: GcveSettings, load: Callable[[], Any], *, keep_empty: bool = True) -> Any:  # noqa: ANN401 - whatever the part is
    """A cached part, loaded and stored when missing.

    Redis being away costs the cache, not the page: the part is then loaded every time.
    ``keep_empty=False`` does not cache an empty result (a detail that could not be built).
    """
    key = cache_key(part, identifier)
    try:
        raw = redis_client.get(key)
        if raw is not None:
            return json.loads(raw)
    except Exception:
        logger.exception("GCVE: could not read the cache")
    value = load()
    if not value and not keep_empty:
        return value
    try:
        redis_client.set(key, json.dumps(value, separators=(",", ":")), ex=settings.cache_ttl_hours * 3600)
    except Exception:
        logger.exception("GCVE: could not write the cache")
    return value


def flush_cache() -> int:
    """Forget everything downloaded on demand (the scheduler calls it when it starts)."""
    removed = 0
    batch = []
    for key in redis_client.scan_iter(match=f"{CACHE_PREFIX}*", count=500):
        batch.append(key)
        if len(batch) >= 500:  # noqa: PLR2004
            removed += redis_client.delete(*batch)
            batch = []
    if batch:
        removed += redis_client.delete(*batch)
    return removed


def forget(*identifiers: str) -> None:
    """Drop what is cached of some vulnerabilities (after a pull changed them)."""
    keys = [cache_key(part, identifier) for identifier in identifiers if identifier for part in VULNERABILITY_PARTS]
    try:
        for start in range(0, len(keys), 500):
            redis_client.delete(*keys[start : start + 500])
    except Exception:
        logger.exception("GCVE: could not clear the cache")


# --- the detail --------------------------------------------------------------------------


def _records_of(item: GcveVulnerability, client: GcveClient | None) -> list:
    rows = [row for row in item.records if row.source]
    records = [record for record in (normalize(row.raw, row.source) for row in rows if row.raw is not None) if record]
    slim = [row for row in rows if row.raw is None]
    if slim and client is not None:
        found = client.bulk([row.record_id for row in slim])
        by_key = {record_key(identifier): raw for identifier, raw in found.items()}
        for row in slim:
            raw = by_key.get(row.key)
            if raw is not None:
                record = normalize(trim(raw), row.source)
                if record:
                    records.append(record)
    return records


def vulnerability_detail(item: GcveVulnerability, settings: GcveSettings, client: GcveClient) -> dict:
    """The detail view of a vulnerability: from its records, or downloaded again when slimmed."""

    def build() -> dict:
        records = _records_of(item, client)
        if not records:
            return {}
        return composer.detail(records, settings.web_url)

    if not item.is_slim and all(row.raw is not None for row in item.records if row.source):
        result = build()
        result["downloaded"] = False
    else:
        result = dict(cached("detail", item.canonical_id, settings, build, keep_empty=False) or {})
        result["downloaded"] = True
    describe_gnas(result)
    # What the KEV catalogs say is only on the vulnerability, not in its records.
    result["kev"] = bool(item.kev)
    result["kev_date"] = item.kev_date.isoformat() if item.kev_date else result.get("kev_date")
    result["kev_catalogs"] = len(item.kev_catalogs or [])
    return result


def describe_gnas(result: dict) -> None:
    """Name the GNAs in a detail: the one the record comes from, and those of GCVE identifiers.

    A GNA record without an assigner of its own is assigned by its GNA (normalize writes "GNA-1").
    """
    source_gna = gna.describe(result.get("source"))
    result["source_gna"] = source_gna
    assigner = result.get("assigner")
    if source_gna and (not assigner or re.fullmatch(r"GNA-\d+", str(assigner), re.IGNORECASE)):
        result["assigner"] = source_gna["full_name"]
    for other in result.get("other_ids") or []:
        other["gna"] = gna.describe(other.get("id")) or gna.describe(other.get("source"))


# --- timeline ----------------------------------------------------------------------------


def trim_timeline(payload: dict, own_ids: set[str], limit: int = TIMELINE_LIMIT) -> dict:
    """The events worth a timeline: milestones, KEV, exploitation and PoC sightings.

    "Seen" sightings come by the hundred and are counted per day. Dates of other records (the
    advisories, distribution updates) are kept as minor events, which the GUI hides by default.
    """
    own = {record_key(identifier) for identifier in own_ids}
    events = []
    seen_per_day: Counter[str] = Counter()
    related: dict[str, dict[str, str]] = {}
    for event in (payload or {}).get("data") or []:
        if not isinstance(event, dict) or not event.get("timestamp"):
            continue
        kind = event.get("kind")
        label = event.get("label")
        record = record_key(str(event.get("record") or ""))
        _note_related(related, event, own)
        if kind == "sighting" and label == "Seen":
            seen_per_day[str(event["timestamp"])[:10]] += 1
            continue
        mine = record in own
        if kind in ("milestone", "other") and not mine:
            minor = True
        elif kind == "other":
            minor = label not in ("Updated", "Made public")
        else:
            minor = False
        entry = {
            "timestamp": event["timestamp"],
            "date_only": bool(event.get("date_only")),
            "kind": kind,
            "label": label,
            "source": event.get("source"),
            "record": event.get("record"),
            "minor": minor,
        }
        if event.get("url"):
            entry["url"] = event["url"]
        if isinstance(event.get("status"), dict):
            entry["exploited"] = bool(event["status"].get("exploited"))
        events.append(entry)
    for day, count in seen_per_day.items():
        events.append(
            {"timestamp": f"{day}T00:00:00Z", "date_only": True, "kind": "sighting", "label": "Seen", "count": count, "minor": False},
        )
    events.sort(key=lambda entry: entry["timestamp"])
    truncated = False
    if len(events) > limit:
        major = [event for event in events if not event["minor"]]
        minor = [event for event in events if event["minor"]]
        events = sorted(major[-limit:] + minor[-max(limit - len(major), 0) :], key=lambda entry: entry["timestamp"])
        truncated = True
    metadata = (payload or {}).get("metadata") or {}
    return {
        "events": events,
        "total": metadata.get("count", len(events)),
        "kinds": metadata.get("kinds") or {},
        "truncated": truncated,
        "records": {source: sorted(ids.values())[:MAX_RELATED_PER_SOURCE] for source, ids in sorted(related.items())},
    }


def _note_related(related: dict[str, dict[str, str]], event: dict, own: set[str]) -> None:
    """Remember a record the timeline dates: another vulnerability's view of this one (RHSA, ALSA...).

    The timeline is the one cheap list of them: the instance's linked records run to tens of
    megabytes. Sightings name a URL as their source and are not records.
    """
    record = str(event.get("record") or "").strip()
    source = str(event.get("source") or "").split(" ")[0].strip()
    if not record or not source or event.get("kind") == "sighting" or record_key(record) in own or "://" in source:
        return
    related.setdefault(source, {}).setdefault(record_key(record), display_id(record))


def timeline(item: GcveVulnerability, settings: GcveSettings, client: GcveClient) -> dict:
    """The timeline of a vulnerability."""
    own_ids = {row.record_id for row in item.records}
    return cached("timeline", item.canonical_id, settings, lambda: trim_timeline(client.timeline(item.canonical_id), own_ids))


def related(item: GcveVulnerability, settings: GcveSettings, client: GcveClient) -> dict:
    """The records related to a vulnerability, by source, and its entry in the EU Vulnerability Database.

    The related records (RHSA-2026:10757, ALSA-2026:95618...) come from the timeline, the EUVD
    identifier from ENISA (the EUVD data provider). Advisories only ENISA knows are added under
    ``euvd``. Either may be missing; the other is still shown.
    """
    base = settings.web_url.rstrip("/")
    groups: dict[str, dict[str, str]] = {}
    try:
        for source, records in (timeline(item, settings, client).get("records") or {}).items():
            groups[source] = {record_key(record): record for record in records}
    except Exception as error:
        logger.warning(f"GCVE: could not list the records related to {item.canonical_id}: {error}")
    entry = None
    try:
        entry = cached("euvd", item.canonical_id, settings, lambda: euvd.lookup_for(item))
    except Exception as error:
        logger.warning(f"GCVE: could not look up the EUVD entry of {item.canonical_id}: {error}")
    known = {key for records in groups.values() for key in records} | {record_key(row.record_id) for row in item.records}
    if entry:
        extra = {record_key(identifier): identifier for identifier in entry.get("advisories") or [] if record_key(identifier) not in known}
        if extra:
            groups["euvd"] = extra
    return {
        "euvd": {"id": entry["id"], "url": entry.get("url")} if entry and entry.get("id") else None,
        "groups": [
            {"source": source, "ids": [{"id": record, "url": f"{base}/{record}" if base else None} for record in sorted(records.values())]}
            for source, records in sorted(groups.items(), key=lambda pair: (-len(pair[1]), pair[0]))
        ],
    }


# --- VEX and VLAI ------------------------------------------------------------------------


def _vex_entry(entry: dict) -> dict:
    details = entry.get("details") if isinstance(entry.get("details"), dict) else {}
    notes = [
        {"title": note.get("title"), "text": str(note.get("text") or "")[:NOTE_LENGTH]}
        for note in details.get("notes") or []
        if isinstance(note, dict) and note.get("text") and note.get("category") in ("description", "other", "general")
    ]
    status = entry.get("product_status") if isinstance(entry.get("product_status"), dict) else {}
    return {
        "vendor": str(entry.get("meta_source") or "").removesuffix("_vex") or None,
        "source": entry.get("source"),
        "title": entry.get("title"),
        "severity": entry.get("aggregate_severity"),
        "status": entry.get("status"),
        "version": entry.get("version"),
        "url": entry.get("url"),
        "initial_release_date": entry.get("initial_release_date"),
        "current_release_date": entry.get("current_release_date"),
        "product_status": {
            key: int(value or 0)
            for key, value in status.items()
            if key in VEX_PRODUCT_STATUSES and isinstance(value, int | str) and str(value).isdigit()
        },
        "notes": notes[:5],
    }


def vex(item: GcveVulnerability, settings: GcveSettings, client: GcveClient) -> list[dict]:
    """The vendor VEX statements about a vulnerability."""
    return cached("vex", item.canonical_id, settings, lambda: [_vex_entry(entry) for entry in client.vex(item.canonical_id)])


def vlai(item: GcveVulnerability, description: str, settings: GcveSettings, client: GcveClient) -> dict:
    """The VLAI severity classification of a vulnerability's description."""

    def load() -> dict:
        result = client.vlai(description)
        return {key: result.get(key) for key in ("severity", "confidence", "model", "model_revision")}

    return cached("vlai", item.canonical_id, settings, load)
