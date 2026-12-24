"""One flat shape for the vulnerability records a GCVE (Vulnerability-Lookup) instance serves.

The instance mixes three formats:

- CVE 5 records (``cvelistv5``): ``cveMetadata`` plus the CNA and ADP containers
- GCVE-native records published by a GNA (``gna-<n>``): the same CVE 5 shape, identified by the
  ``vulnId`` of their ``x_gcve`` entry (GCVE-BCP-05: ``GCVE-1-2026-20157``), or by the deprecated
  ``cveMetadata.vulnId`` that older records carry (see :func:`gcve_vuln_id`), and sometimes
  carrying the CVE they were also published as (``cveMetadata.cveId``)
- OSV records (``github``, ``pysec``, ``osv_*``): ``id``, ``aliases``/``upstream``, CVSS
  vectors without a numeric score

With ``with_meta`` the instance adds ``vulnerability-lookup:meta``: EPSS, the CISA-ADP
vulnrichment (SSVC, KEV), vendor VEX summaries and the NVD record. Every function here is
pure: it reads a record, original or trimmed by :func:`trim`, and returns plain data.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from cvss import CVSS2, CVSS3, CVSS4

KIND_CVE = "CVE"
KIND_GCVE = "GCVE"
KIND_GHSA = "GHSA"
KIND_OSV = "OSV"

CVE_RE = re.compile(r"^CVE-\d{4}-\d{4,}$", re.IGNORECASE)
GCVE_RE = re.compile(r"^GCVE-\d+-\d{4}-\d+$", re.IGNORECASE)
GCVE0_RE = re.compile(r"^GCVE-0-(\d{4}-\d{4,})$", re.IGNORECASE)
GHSA_RE = re.compile(r"^GHSA(?:-[0-9a-z]{4}){3}$", re.IGNORECASE)
CWE_RE = re.compile(r"CWE-(\d+)", re.IGNORECASE)
BLANK_LINES_RE = re.compile(r"\n[ \t]*(?:\n[ \t]*){2,}")

META = "vulnerability-lookup:meta"
LINKED = "vulnerability-lookup:linked"

SEVERITIES = ("NONE", "LOW", "MEDIUM", "HIGH", "CRITICAL")
SSVC_EXPLOITATION_RANK = {"none": 0, "poc": 1, "public poc": 1, "active": 2}
# Red Hat writes Low/Moderate/Important/Critical; other vendors use the CVSS words.
VEX_SEVERITY_RANK = {"low": 1, "moderate": 2, "medium": 2, "important": 3, "high": 3, "critical": 4}
VEX_SEVERITY_LABEL = {1: "LOW", 2: "MODERATE", 3: "IMPORTANT", 4: "CRITICAL"}
# CVE 5 metric keys, best first.
CVE_METRIC_KEYS = (("cvssV4_0", "4.0"), ("cvssV3_1", "3.1"), ("cvssV3_0", "3.0"), ("cvssV2_0", "2.0"))
NVD_METRIC_KEYS = (("cvssMetricV40", "4.0"), ("cvssMetricV31", "3.1"), ("cvssMetricV30", "3.0"), ("cvssMetricV2", "2.0"))
VERSION_RANK = {"4.0": 4, "3.1": 3, "3.0": 2, "2.0": 1}

MAX_PRODUCTS = 200
MAX_VERSIONS = 30
MAX_REFERENCES = 300
# The width of the identifier columns (model.gcve). A longer identifier is not cut to fit: two
# of them could then share a key, so the record or alias carrying it is left out.
MAX_ID_LENGTH = 200


@dataclass
class CvssMetric:
    """One CVSS assessment of a record."""

    version: str
    score: float | None
    severity: str | None
    vector: str | None
    source: str  # cna | adp | nvd | osv
    provider: str | None = None

    def as_dict(self) -> dict:
        """The metric as JSON."""
        return {
            "version": self.version,
            "score": self.score,
            "severity": self.severity,
            "vector": self.vector,
            "source": self.source,
            "provider": self.provider,
        }


@dataclass
class Ssvc:
    """An SSVC decision (CISA coordinator or a supplier)."""

    exploitation: str | None = None
    automatable: str | None = None
    technical_impact: str | None = None
    role: str | None = None
    provider: str | None = None
    timestamp: str | None = None
    version: str | None = None

    def as_dict(self) -> dict:
        """The decision as JSON."""
        return dict(self.__dict__)


@dataclass
class VexSummary:
    """A vendor's VEX statement about a vulnerability, as summarised by the instance."""

    vendor: str
    source: str | None
    severity: str | None
    severity_rank: int
    status: str | None
    known_affected: int
    fixed: int
    known_not_affected: int
    url: str | None
    title: str | None
    updated: str | None

    def as_dict(self) -> dict:
        """The statement as JSON."""
        return dict(self.__dict__)


@dataclass
class AffectedProduct:
    """A product a record says is (or is not) affected."""

    vendor: str | None
    product: str
    versions: list[dict] = field(default_factory=list)
    default_status: str | None = None

    def as_dict(self) -> dict:
        """The product as JSON."""
        return {"vendor": self.vendor, "product": self.product, "versions": self.versions, "default_status": self.default_status}


@dataclass
class NormalizedRecord:
    """A record in the shape the feed works with."""

    record_id: str
    source: str
    kind: str
    state: str | None = None
    title: str | None = None
    description: str | None = None
    published: datetime | None = None
    updated: datetime | None = None
    reserved: datetime | None = None
    assigner: str | None = None
    aliases: list[str] = field(default_factory=list)
    cve_ids: list[str] = field(default_factory=list)
    related: list[str] = field(default_factory=list)
    cvss: list[CvssMetric] = field(default_factory=list)
    cwe_ids: list[str] = field(default_factory=list)
    cwe_names: dict[str, str] = field(default_factory=dict)
    products: list[AffectedProduct] = field(default_factory=list)
    ssvc: Ssvc | None = None
    kev_date_added: datetime | None = None
    kev_reference: str | None = None
    epss: float | None = None
    epss_percentile: float | None = None
    epss_date: str | None = None
    vex: list[VexSummary] = field(default_factory=list)
    references: list[dict] = field(default_factory=list)
    solutions: list[str] = field(default_factory=list)
    credits: list[dict] = field(default_factory=list)

    @property
    def key(self) -> str:
        """The identifier records are matched by (identifiers are case-insensitive)."""
        return record_key(self.record_id)

    @property
    def published_state(self) -> bool:
        """Whether the record is in force (not rejected, withdrawn or only reserved)."""
        return (self.state or "PUBLISHED").upper() == "PUBLISHED"


# --- identifiers -------------------------------------------------------------------------


def record_key(identifier: str) -> str:
    """The case-insensitive key of an identifier; a GCVE-0 identifier is its CVE."""
    value = (identifier or "").strip()
    match = GCVE0_RE.match(value)
    if match:
        value = f"CVE-{match.group(1)}"
    return value.lower()


def display_id(identifier: str) -> str:
    """An identifier spelled the way its issuer spells it."""
    value = (identifier or "").strip()
    match = GCVE0_RE.match(value)
    if match:
        return f"CVE-{match.group(1)}"
    if CVE_RE.match(value) or GCVE_RE.match(value):
        return value.upper()
    if GHSA_RE.match(value):
        return "GHSA-" + value[5:].lower()
    return value


def kind_of(identifier: str) -> str:
    """The kind of vulnerability an identifier names."""
    value = display_id(identifier)
    if CVE_RE.match(value):
        return KIND_CVE
    if GCVE_RE.match(value):
        return KIND_GCVE
    if GHSA_RE.match(value):
        return KIND_GHSA
    return KIND_OSV


def gcve0_id(cve_id: str | None) -> str | None:
    """The GCVE-0 spelling of a CVE identifier (GCVE-0 mirrors the CVE programme)."""
    if cve_id and CVE_RE.match(cve_id):
        return "GCVE-0-" + cve_id[4:].upper()
    return None


def gcve_vuln_id(raw: dict) -> str | None:
    """The GCVE identifier of a CVE 5 record (GCVE-BCP-05), None when it has none.

    It is the ``vulnId`` of the record's ``x_gcve`` entry: the ``advisory`` one, else the only
    entry (an ``update``, a ``deprecation``...). Records from before GCVE-BCP-05 said so have it in
    ``cveMetadata.vulnId`` instead.
    """
    containers = raw.get("containers") if isinstance(raw.get("containers"), dict) else {}
    cna = containers.get("cna") if isinstance(containers.get("cna"), dict) else {}
    entries = [entry for entry in cna.get("x_gcve") or [] if isinstance(entry, dict)] if isinstance(cna.get("x_gcve"), list) else []
    entry = next((entry for entry in entries if str(entry.get("recordType") or "").lower() == "advisory"), None)
    if entry is None and len(entries) == 1:
        entry = entries[0]
    found = _clean(entry.get("vulnId")) if entry is not None else None
    metadata = raw.get("cveMetadata") if isinstance(raw.get("cveMetadata"), dict) else {}
    return found or _clean(metadata.get("vulnId"))


def guess_source(raw: dict) -> str:
    """The source of a record that arrived without one (the bulk endpoint does not say)."""
    metadata = raw.get("cveMetadata")
    if isinstance(metadata, dict):
        vuln_id = gcve_vuln_id(raw) or ""
        match = re.match(r"^gcve-(\d+)-", vuln_id, re.IGNORECASE)
        if match and match.group(1) != "0":
            return f"gna-{match.group(1)}"
        return "cvelistv5"
    identifier = str(raw.get("id") or "").upper()
    prefixes = (("GHSA-", "github"), ("PYSEC-", "pysec"), ("RUSTSEC-", "osv_rustsec"), ("UBUNTU-", "osv_ubuntu"))
    for prefix, source in prefixes:
        if identifier.startswith(prefix):
            return source
    return "osv"


# --- small helpers -----------------------------------------------------------------------


def parse_datetime(value: object) -> datetime | None:
    """Parse the ISO 8601 dates of the feed; a date without zone is UTC, one that cannot be read is None."""
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        # 9999-12-31T23:59:59-01:00 is a date, but in UTC it lies past the last year there is.
        return parsed.astimezone(UTC)
    except (ValueError, OverflowError):
        return None


def severity_for(score: float | None) -> str | None:
    """The CVSS qualitative rating of a score (the bands the GUI colours by)."""
    if score is None:
        return None
    if score <= 0:
        return "NONE"
    if score < 4:  # noqa: PLR2004 - the CVSS rating bands
        return "LOW"
    if score < 7:  # noqa: PLR2004
        return "MEDIUM"
    if score < 9:  # noqa: PLR2004
        return "HIGH"
    return "CRITICAL"


def score_vector(vector: str) -> tuple[str, float | None]:
    """The CVSS version and base score of a vector string (OSV records give only vectors)."""
    text = (vector or "").strip()
    try:
        if text.startswith("CVSS:4.0/"):
            return "4.0", float(CVSS4(text).base_score)
        if text.startswith("CVSS:3."):
            return text[5:8], float(CVSS3(text).scores()[0])
        return "2.0", float(CVSS2(text).scores()[0])
    except Exception:
        return ("4.0" if text.startswith("CVSS:4") else "3.1" if text.startswith("CVSS:3") else "2.0"), None


def _float(value: object) -> float | None:
    """A number, None for anything else: "NaN" and "inf" are floats to Python, but no score."""
    try:
        number = float(value) if value is not None and value != "" else None
    except (TypeError, ValueError):
        return None
    return number if number is not None and math.isfinite(number) else None


def _int(value: object) -> int:
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return 0


def _finite(text: str) -> float | None:
    number = float(text)
    return number if math.isfinite(number) else None


def load_json(text: str | bytes) -> Any:  # noqa: ANN401 - JSON
    """Parse JSON, reading the numbers JSON itself cannot carry (NaN, Infinity, 1e999) as null.

    Python reads and writes them, but Postgres refuses a record holding one, and a browser the
    answer that passes one on.
    """
    return json.loads(text, parse_float=_finite, parse_constant=lambda _name: None)


def _json(value: object) -> Any:  # noqa: ANN401 - the instance nests JSON documents as strings
    if isinstance(value, str):
        try:
            return load_json(value)
        except ValueError:
            return None
    return value


def _dict(value: object) -> dict:
    """A JSON object as it is; an empty one in place of anything else found where one belongs."""
    return value if isinstance(value, dict) else {}


def _list(value: object) -> list:
    """A JSON array as it is; an empty one in place of anything else found where one belongs."""
    return value if isinstance(value, list) else []


def _english(entries: object) -> str | None:
    """The English text of a list of {lang, value}, else the first one."""
    if not isinstance(entries, list):
        return None
    texts = [entry for entry in entries if isinstance(entry, dict) and entry.get("value")]
    for entry in texts:
        if str(entry.get("lang", "")).lower().startswith("en"):
            return _tidy(entry["value"])
    return _tidy(texts[0]["value"]) if texts else None


def _tidy(text: object) -> str | None:
    """A text without the runs of empty lines editors leave behind (CNA descriptions have five)."""
    value = BLANK_LINES_RE.sub("\n\n", str(text or "").replace("\r\n", "\n")).strip()
    return value or None


def _clean(value: object) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result = []
    for value in values:
        key = value.lower()
        if value and key not in seen:
            seen.add(key)
            result.append(value)
    return result


def _cwe_id(text: object) -> str | None:
    match = CWE_RE.search(str(text or ""))
    return f"CWE-{match.group(1)}" if match else None


# --- metrics -----------------------------------------------------------------------------


def _cve_metrics(metrics: object, source: str, provider: str | None) -> list[CvssMetric]:
    result = []
    for metric in metrics if isinstance(metrics, list) else []:
        if not isinstance(metric, dict):
            continue
        for key, key_version in CVE_METRIC_KEYS:
            data = metric.get(key)
            if not isinstance(data, dict):
                continue
            version = key_version
            vector = _clean(data.get("vectorString"))
            score = _float(data.get("baseScore"))
            if score is None and vector:
                version, score = score_vector(vector)
            severity = _clean(data.get("baseSeverity"))
            result.append(CvssMetric(version, score, (severity or severity_for(score) or "").upper() or None, vector, source, provider))
    return result


def _nvd_metrics(nvd: object) -> list[CvssMetric]:
    document = _json(nvd)
    if not isinstance(document, dict):
        return []
    cve = document.get("cve") if isinstance(document.get("cve"), dict) else document
    metrics = cve.get("metrics")
    if not isinstance(metrics, dict):
        return []
    result = []
    for key, version in NVD_METRIC_KEYS:
        entries = [entry for entry in _list(metrics.get(key)) if isinstance(entry, dict)]
        # NVD's own assessment first, then whatever the CNA filed with NVD.
        entries.sort(key=lambda entry: entry.get("type") != "Primary")
        for entry in entries[:1]:
            data = _dict(entry.get("cvssData"))
            score = _float(data.get("baseScore"))
            severity = _clean(data.get("baseSeverity") or entry.get("baseSeverity"))
            result.append(
                CvssMetric(
                    version,
                    score,
                    (severity or severity_for(score) or "").upper() or None,
                    _clean(data.get("vectorString")),
                    "nvd",
                    entry.get("source"),
                ),
            )
    return result


def _osv_metrics(severity: object, source: str) -> list[CvssMetric]:
    result = []
    for entry in severity if isinstance(severity, list) else []:
        if not isinstance(entry, dict) or not str(entry.get("type", "")).upper().startswith("CVSS"):
            continue
        vector = _clean(entry.get("score"))
        if not vector:
            continue
        version, score = score_vector(vector)
        result.append(CvssMetric(version, score, severity_for(score), vector, "osv", source))
    return result


def best_cvss(metrics: list[CvssMetric]) -> CvssMetric | None:
    """The CVSS a vulnerability is shown with.

    The CNA's own assessment wins, then CISA-ADP, then NVD, then the OSV vector; within one
    origin the newest CVSS version. Assessments without a score only count when nothing has one.
    """
    origin_rank = {"cna": 0, "adp": 1, "nvd": 2, "osv": 3}
    scored = [metric for metric in metrics if metric.score is not None] or metrics
    if not scored:
        return None
    return min(scored, key=lambda metric: (origin_rank.get(metric.source, 9), -VERSION_RANK.get(metric.version, 0)))


# --- SSVC, KEV, VEX ----------------------------------------------------------------------


def _ssvc_from_options(options: object, **extra: str | None) -> Ssvc | None:
    if not isinstance(options, list):
        return None
    decision = Ssvc(**extra)
    for option in options:
        if not isinstance(option, dict):
            continue
        for name, value in option.items():
            normalized = re.sub(r"[\s_]", "", str(name)).lower()
            text = str(value).strip().lower() if value is not None else None
            if normalized == "exploitation":
                decision.exploitation = text
            elif normalized == "automatable":
                decision.automatable = text
            elif normalized == "technicalimpact":
                decision.technical_impact = text
    if decision.exploitation is None and decision.automatable is None and decision.technical_impact is None:
        return None
    return decision


def _adp_signals(adp: object) -> tuple[Ssvc | None, datetime | None, str | None]:
    """The SSVC decision and the KEV listing CISA-ADP files in the ADP containers."""
    ssvc = None
    kev_date = None
    kev_reference = None
    for container in adp if isinstance(adp, list) else []:
        if not isinstance(container, dict):
            continue
        provider = _dict(container.get("providerMetadata")).get("shortName")
        for metric in _list(container.get("metrics")):
            other = metric.get("other") if isinstance(metric, dict) else None
            if not isinstance(other, dict):
                continue
            content = _dict(other.get("content"))
            if other.get("type") == "ssvc" and ssvc is None:
                ssvc = _ssvc_from_options(
                    content.get("options"),
                    role=content.get("role"),
                    provider=provider,
                    timestamp=content.get("timestamp"),
                    version=content.get("version"),
                )
            elif other.get("type") == "kev" and kev_date is None:
                kev_date = parse_datetime(content.get("dateAdded")) or parse_datetime(str(content.get("dateAdded") or "") + "T00:00:00")
                kev_reference = _clean(content.get("reference"))
    return ssvc, kev_date, kev_reference


def _vex(meta: dict) -> list[VexSummary]:
    result = []
    for key, summary in sorted(meta.items()):
        if not key.endswith("_vex") or not isinstance(summary, dict):
            continue
        severity = _clean(summary.get("aggregate_severity"))
        result.append(
            VexSummary(
                vendor=key[: -len("_vex")],
                source=_clean(summary.get("source")),
                severity=severity,
                severity_rank=VEX_SEVERITY_RANK.get((severity or "").lower(), 0),
                status=_clean(summary.get("status")),
                known_affected=_int(summary.get("product_status:known_affected")),
                fixed=_int(summary.get("product_status:fixed")),
                known_not_affected=_int(summary.get("product_status:known_not_affected")),
                url=_clean(summary.get("url")),
                title=_clean(summary.get("title")),
                updated=_clean(summary.get("current_release_date")),
            ),
        )
    return result


def _gna_ssvc(cna: dict) -> Ssvc | None:
    """The supplier SSVC decision a GNA record may carry in its x_gcve extensions."""
    for entry in _list(cna.get("x_gcve")):
        if not isinstance(entry, dict):
            continue
        for extension in _dict(entry.get("extensions")).values():
            patch = extension.get("x_patch2vuln") if isinstance(extension, dict) else None
            ssvc = patch.get("ssvc") if isinstance(patch, dict) else None
            if isinstance(ssvc, dict):
                decision = _ssvc_from_options(
                    ssvc.get("options"),
                    role=ssvc.get("role"),
                    timestamp=ssvc.get("timestamp"),
                    version=ssvc.get("version"),
                )
                if decision:
                    return decision
    return None


# --- products ----------------------------------------------------------------------------


def _not_applicable(value: object) -> bool:
    return str(value or "").strip().lower() in {"", "n/a", "na", "-", "unknown", "*"}


def _cve_products(containers: list[dict]) -> list[AffectedProduct]:
    result: list[AffectedProduct] = []
    seen: set[tuple[str, str]] = set()
    for container in containers:
        for entry in _list(container.get("affected")):
            if not isinstance(entry, dict):
                continue
            product = entry.get("product") or entry.get("packageName")
            if _not_applicable(product):
                continue
            vendor = None if _not_applicable(entry.get("vendor")) else str(entry["vendor"]).strip()
            key = ((vendor or "").lower(), str(product).strip().lower())
            if key in seen:
                continue
            seen.add(key)
            versions = [
                {
                    name: version[name]
                    for name in ("status", "version", "lessThan", "lessThanOrEqual", "versionType")
                    if version.get(name) not in (None, "")
                }
                for version in _list(entry.get("versions"))[:MAX_VERSIONS]
                if isinstance(version, dict)
            ]
            result.append(AffectedProduct(vendor, str(product).strip(), versions, _clean(entry.get("defaultStatus"))))
            if len(result) >= MAX_PRODUCTS:
                return result
    return result


def _osv_products(affected: object) -> list[AffectedProduct]:
    result: list[AffectedProduct] = []
    seen: set[tuple[str, str]] = set()
    for entry in affected if isinstance(affected, list) else []:
        package = entry.get("package") if isinstance(entry, dict) else None
        if not isinstance(package, dict) or _not_applicable(package.get("name")):
            continue
        vendor = _clean(package.get("ecosystem"))
        product = str(package["name"]).strip()
        key = ((vendor or "").lower(), product.lower())
        if key in seen:
            continue
        seen.add(key)
        versions = []
        for range_ in _list(entry.get("ranges")):
            introduced = None
            for event in _list(_dict(range_).get("events")):
                if not isinstance(event, dict):
                    continue
                if "introduced" in event:
                    introduced = event["introduced"]
                elif "fixed" in event:
                    versions.append({"status": "affected", "version": introduced or "0", "lessThan": event["fixed"]})
                    introduced = None
                elif "last_affected" in event:
                    versions.append({"status": "affected", "version": introduced or "0", "lessThanOrEqual": event["last_affected"]})
                    introduced = None
            if introduced is not None:
                versions.append({"status": "affected", "version": introduced})
        result.append(AffectedProduct(vendor, product, versions[:MAX_VERSIONS], None))
        if len(result) >= MAX_PRODUCTS:
            break
    return result


# --- the formats -------------------------------------------------------------------------


def _references(entries: object, tags_key: str = "tags") -> list[dict]:
    result = []
    seen: set[str] = set()
    for entry in entries if isinstance(entries, list) else []:
        url = _clean(entry.get("url")) if isinstance(entry, dict) else None
        if not url or url in seen:
            continue
        seen.add(url)
        tags = entry.get(tags_key) or []
        if isinstance(tags, str):
            tags = [tags.lower()]
        result.append({"url": url, "tags": [str(tag) for tag in _list(tags)]})
        if len(result) >= MAX_REFERENCES:
            break
    return result


def _normalize_cve5(raw: dict, source: str) -> NormalizedRecord:
    metadata = _dict(raw.get("cveMetadata"))
    containers = _dict(raw.get("containers"))
    cna = _dict(containers.get("cna"))
    adp = [container for container in _list(containers.get("adp")) if isinstance(container, dict)]
    meta = _dict(raw.get(META))
    vuln_id = gcve_vuln_id(raw)
    cve_id = _clean(metadata.get("cveId"))
    is_gna = source.startswith("gna-") or bool(vuln_id and GCVE_RE.match(vuln_id) and not GCVE0_RE.match(vuln_id))
    record_id = display_id(vuln_id if is_gna and vuln_id else cve_id or vuln_id or "")
    record = NormalizedRecord(record_id=record_id, source=source, kind=KIND_GCVE if is_gna else KIND_CVE)
    record.state = _clean(metadata.get("state"))
    record.title = _clean(cna.get("title"))
    record.description = _english(cna.get("descriptions")) or _english(cna.get("rejectedReasons"))
    record.published = parse_datetime(metadata.get("datePublished"))
    record.updated = parse_datetime(metadata.get("dateUpdated")) or record.published
    record.reserved = parse_datetime(metadata.get("dateReserved"))
    record.assigner = (
        _clean(metadata.get("assignerShortName"))
        or _clean(_dict(cna.get("providerMetadata")).get("shortName"))
        or (source.upper() if source.startswith("gna-") else None)
    )
    # A GNA record without a GCVE identifier is filed under its CVE identifier, which is then
    # no other record to link to.
    if is_gna and cve_id and CVE_RE.match(cve_id) and record_key(cve_id) != record.key:
        record.cve_ids = [display_id(cve_id)]
        record.aliases = [display_id(cve_id)]
    for entry in _list(cna.get("x_gcve")):
        for relation in _list(entry.get("relationships")) if isinstance(entry, dict) else []:
            target = _clean(relation.get("destId")) if isinstance(relation, dict) else None
            if target and record_key(target) != record.key:
                record.related.append(display_id(target))
    record.related = _unique(record.related)

    record.cvss = _cve_metrics(cna.get("metrics"), "cna", record.assigner)
    for container in adp:
        provider = _dict(container.get("providerMetadata")).get("shortName")
        record.cvss += _cve_metrics(container.get("metrics"), "adp", provider)
    record.cvss += _nvd_metrics(meta.get("nvd"))

    cwe_ids: list[str] = []
    for container in [cna, *adp]:
        for problem in _list(container.get("problemTypes")):
            for description in _list(_dict(problem).get("descriptions")):
                if not isinstance(description, dict):
                    continue
                cwe = _cwe_id(description.get("cweId")) or _cwe_id(description.get("description"))
                if cwe:
                    cwe_ids.append(cwe)
                    name = re.sub(r"^\s*CWE-\d+\s*[:\-]?\s*", "", str(description.get("description") or "")).strip()
                    if name and cwe not in record.cwe_names:
                        record.cwe_names[cwe] = name
    nvd = _json(meta.get("nvd"))
    nvd_cve = nvd.get("cve") if isinstance(nvd, dict) and isinstance(nvd.get("cve"), dict) else {}
    for weakness in _list(nvd_cve.get("weaknesses")):
        for description in _list(_dict(weakness).get("description")):
            cwe = _cwe_id(description.get("value")) if isinstance(description, dict) else None
            if cwe:
                cwe_ids.append(cwe)
    record.cwe_ids = _unique(cwe_ids)

    record.products = _cve_products([cna, *adp])
    record.ssvc, record.kev_date_added, record.kev_reference = _adp_signals(adp)
    vulnrichment = _json(meta.get("vulnrichment"))
    if isinstance(vulnrichment, dict) and (record.ssvc is None or record.kev_date_added is None):
        enrichment_containers = _json(vulnrichment.get("containers")) or vulnrichment
        ssvc, kev_date, kev_reference = _adp_signals(_dict(enrichment_containers).get("adp"))
        record.ssvc = record.ssvc or ssvc
        if record.kev_date_added is None:
            record.kev_date_added, record.kev_reference = kev_date, kev_reference
    if record.ssvc is None:
        record.ssvc = _gna_ssvc(cna)

    epss = meta.get("epss")
    if isinstance(epss, dict):
        record.epss = _float(epss.get("epss"))
        record.epss_percentile = _float(epss.get("percentile"))
        record.epss_date = _clean(epss.get("date"))
    record.vex = _vex(meta)

    references = list(_list(cna.get("references")))
    for container in adp:
        references += _list(container.get("references"))
    record.references = _references(references)
    record.solutions = [text for text in (_english([entry]) for entry in _list(cna.get("solutions"))) if text]
    record.credits = [
        {"type": _clean(entry.get("type")), "value": _clean(entry.get("value"))}
        for entry in _list(cna.get("credits"))
        if isinstance(entry, dict) and entry.get("value")
    ]
    return record


def _normalize_osv(raw: dict, source: str) -> NormalizedRecord:
    record_id = display_id(str(raw.get("id") or ""))
    kind = KIND_GHSA if GHSA_RE.match(record_id) else KIND_OSV
    record = NormalizedRecord(record_id=record_id, source=source, kind=kind)
    record.state = "WITHDRAWN" if raw.get("withdrawn") else "PUBLISHED"
    record.title = _clean(raw.get("summary"))
    record.description = _tidy(raw.get("details"))
    record.published = parse_datetime(raw.get("published"))
    record.updated = parse_datetime(raw.get("modified")) or record.published
    if source == "github":
        record.assigner = "GitHub"
    others = [display_id(value) for value in [*_list(raw.get("aliases")), *_list(raw.get("upstream"))] if isinstance(value, str)]
    record.aliases = _unique([value for value in others if record_key(value) != record.key])
    record.cve_ids = [value for value in record.aliases if kind_of(value) == KIND_CVE]
    record.related = _unique(
        [display_id(value) for value in _list(raw.get("related")) if isinstance(value, str) and display_id(value) not in record.aliases],
    )
    record.cvss = _osv_metrics(raw.get("severity"), source)
    database = raw.get("database_specific") if isinstance(raw.get("database_specific"), dict) else {}
    record.cwe_ids = _unique([cwe for cwe in (_cwe_id(value) for value in _list(database.get("cwe_ids"))) if cwe])
    record.products = _osv_products(raw.get("affected"))
    record.references = _references(raw.get("references"), tags_key="type")
    record.credits = [
        {"type": _clean(entry.get("type")), "value": _clean(entry.get("name"))}
        for entry in _list(raw.get("credits"))
        if isinstance(entry, dict) and entry.get("name")
    ]
    meta = _dict(raw.get(META))
    epss = meta.get("epss")
    if isinstance(epss, dict):
        record.epss = _float(epss.get("epss"))
        record.epss_percentile = _float(epss.get("percentile"))
        record.epss_date = _clean(epss.get("date"))
    return record


def normalize(raw: dict, source: str | None = None) -> NormalizedRecord | None:
    """Read one record of the feed; ``None`` for something that is not a vulnerability record."""
    if not isinstance(raw, dict):
        return None
    source = source or guess_source(raw)
    if isinstance(raw.get("cveMetadata"), dict):
        record = _normalize_cve5(raw, source)
    elif raw.get("id"):
        record = _normalize_osv(raw, source)
    else:
        return None
    if not _storable(record.record_id):
        return None
    record.aliases = [alias for alias in record.aliases if _storable(alias)]
    record.cve_ids = [cve for cve in record.cve_ids if _storable(cve)]
    return record


def _storable(identifier: str) -> bool:
    """Whether an identifier can be a key: not empty, and fitting its column as it is."""
    return 0 < len(identifier) <= MAX_ID_LENGTH and "\x00" not in identifier


# --- linking -----------------------------------------------------------------------------

SKIP = "__skip__"


def link_target(record: NormalizedRecord) -> str | None:
    """The identifier of the vulnerability a record is another view of, if it is one.

    Only the claims records make about themselves count: OSV ``aliases`` and ``upstream`` and
    the GNA ``cveId``. References are no evidence (GHSA-47w9-6r3f-938g references a CVE that is
    a different advisory). A CVE record is a vulnerability of its own. A record naming exactly
    one CVE is that CVE; a GHSA or GCVE record naming several stays a vulnerability of its own;
    any other record naming several CVEs, or several records of any kind, is a distribution
    advisory bundling vulnerabilities the feed carries anyway, and is skipped (:data:`SKIP`).
    """
    if record.kind == KIND_CVE:
        return None
    cves = _unique(record.cve_ids)
    if len(cves) == 1:
        return cves[0]
    if len(cves) > 1:
        return None if record.kind in (KIND_GHSA, KIND_GCVE) else SKIP
    if record.kind == KIND_OSV:
        ghsas = [alias for alias in record.aliases if kind_of(alias) == KIND_GHSA]
        if len(ghsas) == 1:
            return ghsas[0]
        if len(record.aliases) > 1:
            # A security notice listing its distribution's own records (USN-8875-1 lists
            # UBUNTU-CVE-2022-3114, ...): another bundle of vulnerabilities the feed carries.
            return SKIP
    return None


def priority(record: NormalizedRecord) -> int:
    """Which record of a vulnerability is shown: a published CVE, then GCVE, GHSA, OSV."""
    if record.kind == KIND_CVE:
        return 0 if record.published_state else 5
    return {KIND_GCVE: 1, KIND_GHSA: 2}.get(record.kind, 3) + (0 if record.published_state else 3)


# --- storage -----------------------------------------------------------------------------


def _strip_supporting_media(entries: object) -> object:
    if isinstance(entries, list):
        return [
            {key: value for key, value in entry.items() if key != "supportingMedia"} if isinstance(entry, dict) else entry
            for entry in entries
        ]
    return entries


def trim(raw: dict) -> dict:
    """The part of a record worth keeping: no linked records, no HTML copies, no raw NVD.

    The result still reads through :func:`normalize` the same way the original does.
    """
    record = {key: value for key, value in raw.items() if not key.startswith("vulnerability-lookup:") or key == META}
    if isinstance(record.get("affected"), list):
        # OSV: the package and its ranges. The explicit version lists and per-package binaries are
        # most of a distribution's record (a Ubuntu kernel record: 0.7 MB of 0.7 MB) and unused.
        record["affected"] = [
            {key: entry[key] for key in ("package", "ranges") if key in entry} if isinstance(entry, dict) else entry
            for entry in record["affected"]
        ]
    containers = record.get("containers")
    if isinstance(containers, dict):
        containers = dict(containers)
        for name, container in list(containers.items()):
            if name == "cna" and isinstance(container, dict):
                cleaned = {key: value for key, value in container.items() if key not in ("x_generator", "x_legacyV4Record")}
                for key in ("descriptions", "solutions", "workarounds", "rejectedReasons", "exploits", "configurations"):
                    if key in cleaned:
                        cleaned[key] = _strip_supporting_media(cleaned[key])
                containers[name] = cleaned
        record["containers"] = containers
    meta = raw.get(META)
    if isinstance(meta, dict):
        kept: dict[str, Any] = {key: value for key, value in meta.items() if key == "epss" or key.endswith("_vex")}
        nvd = _json(meta.get("nvd"))
        if isinstance(nvd, dict):
            nvd_cve = nvd.get("cve") or nvd
            if isinstance(nvd_cve, dict):
                kept["nvd"] = {"cve": {"metrics": nvd_cve.get("metrics") or {}, "weaknesses": nvd_cve.get("weaknesses") or []}}
        vulnrichment = _json(meta.get("vulnrichment"))
        if isinstance(vulnrichment, dict):
            enrichment = _json(vulnrichment.get("containers")) or vulnrichment
            adp = [
                {"providerMetadata": container.get("providerMetadata"), "metrics": container.get("metrics") or []}
                for container in _list(_dict(enrichment).get("adp"))
                if isinstance(container, dict) and container.get("metrics")
            ]
            if adp:
                kept["vulnrichment"] = {"containers": {"adp": adp}}
        record[META] = kept
    return record


def upstream_updated(raw: dict) -> str | None:
    """The record's own last-update stamp, as written (used to tell whether it changed)."""
    metadata = raw.get("cveMetadata")
    if isinstance(metadata, dict):
        return _clean(metadata.get("dateUpdated") or metadata.get("datePublished"))
    return _clean(raw.get("modified") or raw.get("published"))
