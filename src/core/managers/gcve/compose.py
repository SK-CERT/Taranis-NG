"""What a vulnerability shows, composed from the records that describe it.

A vulnerability is shown through its main record, the one :func:`normalize.priority` ranks
first: a published CVE, then a GCVE-native record, then GHSA, then any other OSV record. What
the main record lacks is taken from the others in the same order (a CVE whose CNA gave no
CVSS shows NVD's, a GHSA without products shows the PYSEC record's). Every function here is
pure.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from managers.gcve.normalize import (
    KIND_CVE,
    SSVC_EXPLOITATION_RANK,
    VEX_SEVERITY_LABEL,
    AffectedProduct,
    CvssMetric,
    NormalizedRecord,
    VexSummary,
    best_cvss,
    gcve0_id,
    priority,
    record_key,
)

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
TITLE_FALLBACK_LENGTH = 140


@dataclass
class Composed:
    """The fields of a vulnerability, as the list and its filters use them."""

    canonical_id: str
    canonical_source: str
    kind: str
    state: str | None
    title: str | None
    description: str | None
    published: datetime | None
    updated: datetime | None
    assigner: str | None
    cvss: CvssMetric | None
    epss: float | None
    epss_percentile: float | None
    epss_date: str | None
    ssvc_exploitation: str | None
    ssvc_automatable: str | None
    ssvc_technical_impact: str | None
    kev_date: datetime | None
    vex: list[VexSummary] = field(default_factory=list)
    cwe_ids: list[str] = field(default_factory=list)
    products: list[AffectedProduct] = field(default_factory=list)

    @property
    def vex_vendors(self) -> str | None:
        """The vendors with a VEX statement, delimited for a LIKE match (",redhat,microsoft,")."""
        vendors = sorted({summary.vendor.lower() for summary in self.vex})
        return "," + ",".join(vendors) + "," if vendors else None

    @property
    def vex_severity_rank(self) -> int | None:
        """The most severe vendor VEX rating (1 low ... 4 critical)."""
        ranks = [summary.severity_rank for summary in self.vex if summary.severity_rank]
        return max(ranks) if ranks else None

    @property
    def vex_known_affected(self) -> int | None:
        """How many products the vendors list as known affected."""
        return sum(summary.known_affected for summary in self.vex) if self.vex else None


def ordered(records: list[NormalizedRecord]) -> list[NormalizedRecord]:
    """The records of a vulnerability, main record first."""
    return sorted(records, key=lambda record: (priority(record), -(record.updated or EPOCH).timestamp(), record.key))


def _first(records: list[NormalizedRecord], attribute: str) -> object:
    for record in records:
        value = getattr(record, attribute)
        if value not in (None, "", []):
            return value
    return None


def _title_from(description: str | None) -> str | None:
    if not description:
        return None
    text = " ".join(description.split())
    sentence = text.split(". ")[0]
    if len(sentence) <= TITLE_FALLBACK_LENGTH:
        return sentence.rstrip(".")
    return text[: TITLE_FALLBACK_LENGTH - 1].rstrip() + "…"


def state_of(records: list[NormalizedRecord]) -> str | None:
    """The state of a vulnerability: its main record's, unless that mirrors a rejected CVE.

    GitHub keeps a published advisory for CVEs their CNA rejected; the CVE's verdict wins.
    """
    main = records[0]
    rejected = {record.key for record in records if record.kind == KIND_CVE and (record.state or "").upper() == "REJECTED"}
    if main.kind != KIND_CVE and any(record_key(cve) in rejected for cve in main.cve_ids):
        return "REJECTED"
    return main.state


def compose(records: list[NormalizedRecord]) -> Composed:
    """Compose a vulnerability from its records (at least one)."""
    records = ordered(records)
    main = records[0]
    cvss = best_cvss(main.cvss)
    if cvss is None or cvss.score is None:
        for record in records[1:]:
            candidate = best_cvss(record.cvss)
            if candidate is not None and candidate.score is not None:
                cvss = candidate
                break
    ssvc = main.ssvc or _first(records, "ssvc")
    kev_dates = [record.kev_date_added for record in records if record.kev_date_added]
    description = main.description or _first(records, "description")
    title = main.title or _first(records, "title") or _title_from(description)
    cwe_ids: list[str] = []
    for record in records:
        cwe_ids += [cwe for cwe in record.cwe_ids if cwe not in cwe_ids]
    products = main.products or _first(records, "products") or []
    epss_record = next((record for record in records if record.epss is not None), None)
    return Composed(
        canonical_id=main.record_id,
        canonical_source=main.source,
        kind=main.kind,
        state=state_of(records),
        title=title,
        description=description,
        published=main.published or _first(records, "published"),
        updated=main.updated,
        assigner=main.assigner,
        cvss=cvss,
        epss=epss_record.epss if epss_record else None,
        epss_percentile=epss_record.epss_percentile if epss_record else None,
        epss_date=epss_record.epss_date if epss_record else None,
        ssvc_exploitation=ssvc.exploitation if ssvc else None,
        ssvc_automatable=ssvc.automatable if ssvc else None,
        ssvc_technical_impact=ssvc.technical_impact if ssvc else None,
        kev_date=min(kev_dates) if kev_dates else None,
        vex=main.vex or _first(records, "vex") or [],
        cwe_ids=cwe_ids,
        products=list(products),
    )


# --- significant change ------------------------------------------------------------------


def significance(cvss_severity: str | None, kev: bool, ssvc_exploitation: str | None, canonical_id: str) -> str:
    """The part of a vulnerability whose change makes it worth reading again."""
    rank = SSVC_EXPLOITATION_RANK.get((ssvc_exploitation or "").lower(), -1)
    return f"{cvss_severity or ''}|{int(bool(kev))}|{rank}|{record_key(canonical_id)}"


def is_significant_change(old: str | None, new: str) -> bool:
    """Whether an update is one a reader should see again.

    That is a change of the CVSS severity, a KEV listing appearing, the SSVC exploitation
    rising, or the vulnerability getting another main record (a CVE folded into a GHSA).
    Anything else - new references, NVD enrichment, another advisory - keeps it read.
    """
    if not old:
        return False
    old_severity, old_kev, old_rank, old_id = [*old.split("|"), "", "", "", ""][:4]
    new_severity, new_kev, new_rank, new_id = [*new.split("|"), "", "", "", ""][:4]
    try:
        rank_rose = int(new_rank or -1) > int(old_rank or -1)
    except ValueError:
        rank_rose = False
    return old_severity != new_severity or (old_kev != "1" and new_kev == "1") or rank_rose or old_id != new_id


# --- the detail view ---------------------------------------------------------------------


def _date(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def detail(records: list[NormalizedRecord], web_url: str | None) -> dict:
    """The detail of a vulnerability: everything its main record says, gaps filled.

    The other records only appear as identifiers, linked to the instance's own page.
    """
    records = ordered(records)
    main = records[0]
    composed = compose(records)
    metrics = list(main.cvss)
    if not any(metric.score is not None for metric in metrics):
        for record in records[1:]:
            if any(metric.score is not None for metric in record.cvss):
                metrics = list(record.cvss)
                break
    cwe_names: dict[str, str] = {}
    for record in records:
        for cwe, name in record.cwe_names.items():
            cwe_names.setdefault(cwe, name)
    ssvc = main.ssvc or _first(records, "ssvc")
    base = (web_url or "").rstrip("/")
    others = []
    seen = {main.key}
    for record in records[1:]:
        if record.key not in seen:
            seen.add(record.key)
            others.append({"id": record.record_id, "source": record.source, "kind": record.kind})
    for record in records:
        for alias in [*record.aliases, *record.related]:
            if record_key(alias) not in seen:
                seen.add(record_key(alias))
                others.append({"id": alias, "source": None, "kind": None, "related": alias in record.related})
    for entry in others:
        entry["url"] = f"{base}/{entry['id']}" if base else None
    severity_rank = composed.vex_severity_rank
    return {
        "canonical_id": main.record_id,
        "gcve0_id": gcve0_id(main.record_id) if main.kind == KIND_CVE else None,
        "kind": main.kind,
        "source": main.source,
        "state": composed.state,
        "title": composed.title,
        "description": composed.description,
        "published": _date(composed.published),
        "updated": _date(composed.updated),
        "reserved": _date(main.reserved),
        "assigner": main.assigner,
        "cvss": composed.cvss.as_dict() if composed.cvss else None,
        "cvss_metrics": [metric.as_dict() for metric in metrics],
        "epss": composed.epss,
        "epss_percentile": composed.epss_percentile,
        "epss_date": composed.epss_date,
        "ssvc": ssvc.as_dict() if ssvc else None,
        "kev_date": _date(composed.kev_date),
        "vex": [summary.as_dict() for summary in composed.vex],
        "vex_severity": VEX_SEVERITY_LABEL.get(severity_rank) if severity_rank else None,
        "cwes": [{"id": cwe, "name": cwe_names.get(cwe)} for cwe in composed.cwe_ids],
        "products": [product.as_dict() for product in composed.products],
        "references": main.references or _first(records, "references") or [],
        "solutions": main.solutions,
        "credits": main.credits,
        "other_ids": others,
        "web_url": f"{base}/{main.record_id}" if base else None,
    }
