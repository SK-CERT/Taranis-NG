"""Records of the GCVE feed that are not what they should be.

The instance passes on what its sources publish, and one record used to be able to stop the
pull of its whole source: a ``null`` where a list of descriptions belongs, a date past the year
9999 in UTC, a state longer than its column. Reading a record now takes any value of the wrong
type for missing, a date that cannot be read is no date, and a number that is none (NaN,
Infinity) is no score. What is stored fits its column: texts are cut to it, and a record whose
identifier does not fit is not stored at all.
"""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from managers.gcve import compose
from managers.gcve import normalize as n
from model.gcve import GcveRecord, GcveSyncState, GcveVulnerability, GcveVulnerabilityProduct

if TYPE_CHECKING:
    from collections.abc import Iterator

RESOURCES = Path(__file__).parent / "resources" / "gcve"
RECORDS = (
    "cve_brotli.json",
    "cve_nvd_scored.json",
    "gna_record.json",
    "gna_with_cve.json",
    "ghsa_lxd.json",
    "alma_bundle.json",
    "ubuntu_kernel.json",
)
# One value of each wrong type, for every place in a record.
WRONG = (None, 5, "x", ["x"], [None], {"a": 1})


def _load(name: str) -> dict:
    return json.loads((RESOURCES / name).read_text(encoding="utf-8"))


def _paths(node: object, prefix: tuple = ()) -> Iterator[tuple]:
    """Every place in a record (the first two entries of each list)."""
    if prefix:
        yield prefix
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _paths(value, (*prefix, key))
    elif isinstance(node, list):
        for index, value in enumerate(node[:2]):
            yield from _paths(value, (*prefix, index))


def _read(raw: dict, source: str) -> None:
    """Everything a pull and the detail view do with a record before it is stored or shown."""
    trimmed = n.trim(raw)
    n.parse_datetime(n.upstream_updated(raw))
    record = n.normalize(trimmed, source)
    if record is not None:
        n.link_target(record)
        compose.compose([record])
        compose.detail([record], "https://db.example.org/vuln/")


@pytest.mark.parametrize("name", RECORDS)
def test_a_value_of_the_wrong_type_anywhere_in_a_record_does_not_stop_its_reading(name: str) -> None:
    base = _load(name)
    source = n.guess_source(base)
    failures = []
    for path in _paths(base):
        for wrong in WRONG:
            raw = copy.deepcopy(base)
            node = raw
            for part in path[:-1]:
                node = node[part]
            node[path[-1]] = wrong
            try:
                _read(raw, source)
            except Exception as error:  # whatever it is, it would have failed the pull
                failures.append((".".join(map(str, path)), wrong, repr(error)))
    assert failures == []


def test_the_rest_of_a_record_is_read_around_a_bad_part() -> None:
    raw = {
        "cveMetadata": {"cveId": "CVE-2026-0001", "state": "PUBLISHED", "dateUpdated": "2026-12-01T10:00:00Z"},
        "containers": {
            "cna": {
                "title": "A title",
                "problemTypes": [None, {"descriptions": [None, "CWE-20", {"cweId": "CWE-79", "description": "CWE-79 Cross-site Scripting"}]}],
                "affected": [None, {"vendor": "Example", "product": "Widget", "versions": "all"}],
                "references": [5, {"url": "https://example.org/advisory", "tags": 7}],
            },
            "adp": [None, {"providerMetadata": "an ADP", "metrics": [None, {"other": {"type": "ssvc", "content": "none"}}]}],
        },
        n.META: {"nvd": json.dumps({"cve": {"weaknesses": [None, {"description": [None, {"value": "CWE-787"}]}]}})},
    }
    record = n.normalize(n.trim(raw), "cvelistv5")
    assert record.title == "A title"
    assert record.cwe_ids == ["CWE-79", "CWE-787"]
    assert record.cwe_names == {"CWE-79": "Cross-site Scripting"}
    assert [(product.vendor, product.product, product.versions) for product in record.products] == [("Example", "Widget", [])]
    assert record.references == [{"url": "https://example.org/advisory", "tags": []}]

    advisory = {
        "id": "GHSA-aaaa-bbbb-cccc",
        "modified": "2026-12-01T10:00:00Z",
        "aliases": "CVE-2026-0001",
        "affected": [
            {
                "package": {"ecosystem": "PyPI", "name": "example"},
                "ranges": [None, {"events": [None, {"introduced": "0"}, {"fixed": "1.2"}]}],
            },
        ],
    }
    record = n.normalize(n.trim(advisory), "github")
    assert record.aliases == []
    assert record.products[0].versions == [{"status": "affected", "version": "0", "lessThan": "1.2"}]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2026-12-13T10:00:00", datetime(2026, 12, 13, 10, 0, tzinfo=UTC)),
        ("9999-12-31T23:59:59Z", datetime(9999, 12, 31, 23, 59, 59, tzinfo=UTC)),
        ("9999-12-31T23:59:59-01:00", None),  # past the last year there is, in UTC
        ("0001-01-01T00:00:00+05:00", None),  # before the first
        ("0001-01-01T00:00:00", datetime(1, 1, 1, tzinfo=UTC)),
        ("not a date", None),
        (20261213, None),
    ],
)
def test_a_date_that_cannot_be_read_is_no_date(text: object, expected: datetime | None) -> None:
    assert n.parse_datetime(text) == expected


def test_a_record_dated_past_the_last_year_is_still_read() -> None:
    raw = {"cveMetadata": {"cveId": "CVE-2026-0002", "datePublished": "2026-12-01T10:00:00Z", "dateUpdated": "9999-12-31T23:59:59-01:00"}}
    record = n.normalize(raw, "cvelistv5")
    assert record.updated == record.published == datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


# --- numbers that are none ----------------------------------------------------------------


@pytest.mark.parametrize("score", ["NaN", "nan", "inf", "-Infinity", float("nan"), float("inf")])
def test_a_score_that_is_no_number_is_no_score(score: object) -> None:
    raw = {
        "cveMetadata": {"cveId": "CVE-2026-0003"},
        "containers": {"cna": {"metrics": [{"cvssV3_1": {"baseScore": score}}]}},
        n.META: {
            "epss": {"epss": score, "percentile": score},
            "nvd": {"cve": {"metrics": {"cvssMetricV31": [{"cvssData": {"baseScore": score}}]}}},
        },
    }
    record = n.normalize(n.trim(raw), "cvelistv5")
    assert [metric.score for metric in record.cvss] == [None, None]
    assert (record.epss, record.epss_percentile) == (None, None)
    composed = compose.compose([record])
    # What the list would answer with is JSON a browser reads.
    json.dumps([composed.cvss.score if composed.cvss else None, composed.epss, composed.epss_percentile], allow_nan=False)


def test_numbers_json_does_not_have_are_read_as_null() -> None:
    assert n.load_json('{"a": NaN, "b": Infinity, "c": -Infinity, "d": 1e999, "e": -1e999, "f": 0.5, "g": 7, "h": 1e3}') == {
        "a": None,
        "b": None,
        "c": None,
        "d": None,
        "e": None,
        "f": 0.5,
        "g": 7,
        "h": 1000.0,
    }
    # The NVD record the instance nests as a string is read the same way: it is stored as JSON.
    raw = {"cveMetadata": {"cveId": "CVE-2026-0004"}, n.META: {"nvd": '{"cve": {"metrics": {"cvssMetricV31": [{"impactScore": NaN}]}}}'}}
    json.dumps(n.trim(raw), allow_nan=False)


def test_a_stored_score_that_is_no_number_is_not_passed_on() -> None:
    item = GcveVulnerability("CVE-2026-0005")
    item.cvss_score, item.epss, item.epss_percentile = float("nan"), float("inf"), 0.5
    card = item.to_list_dict(None)
    assert (card["cvss_score"], card["epss"], card["epss_percentile"]) == (None, None, 0.5)
    json.dumps({key: card[key] for key in ("cvss_score", "epss", "epss_percentile")}, allow_nan=False)


# --- what the columns hold ----------------------------------------------------------------


def test_texts_are_cut_to_their_columns_where_they_are_written() -> None:
    item = GcveVulnerability("CVE-2026-0006")
    item.state = "PUBLISHED_WITH_ERRATA"
    item.cvss_severity = "informational"
    item.cvss_version = "3.1-draft"
    item.cvss_source = "contributor-x"
    item.epss_date = "2026-12-13T00:00:00+00:00"
    item.ssvc_exploitation = "public poc available"
    item.ssvc_automatable = "not automatable"
    item.ssvc_technical_impact = "partial (confidentiality)"
    item.canonical_source = "s" * 100
    item.kind = "SOMETHING"
    for name in ("state", "cvss_severity", "cvss_version", "cvss_source", "epss_date", "ssvc_exploitation", "ssvc_automatable"):
        column = GcveVulnerability.__table__.c[name]
        assert len(getattr(item, name)) == column.type.length, name
    assert (item.state, item.epss_date, item.kind, len(item.canonical_source)) == ("PUBLISHED_WITH_E", "2026-12-13", "SOMETHIN", 64)
    assert item.ssvc_technical_impact == "partial (confiden"[:16]

    record = GcveRecord("cve-2026-0006", "CVE-2026-0006", "s" * 100)
    record.upstream_updated = "2026-12-13T10:00:00.000000000+00:00 (corrected)"
    assert (len(record.source), len(record.upstream_updated)) == (64, 40)
    # Texts without a limit, numbers and missing values pass as they are.
    item.title = "t" * 5000
    item.description = None
    item.cvss_score = 9.8
    assert (len(item.title), item.description, item.cvss_score) == (5000, None, 9.8)


def test_no_text_keeps_a_nul_character() -> None:
    # Postgres stores none in a text column and refuses the row; a comment is user input.
    item = GcveVulnerability("CVE-2026-0007")
    item.title = "a\x00b"
    item.description = "\x00"
    item.comments = "<p>fine\x00</p>"
    product = GcveVulnerabilityProduct("Exam\x00ple", "Wid\x00get")
    state = GcveSyncState("cvelistv5")
    state.last_error = "it said \x00"
    assert (item.title, item.description, item.comments) == ("ab", "", "<p>fine</p>")
    assert (product.vendor, product.product, state.last_error) == ("Example", "Widget", "it said ")


def test_an_identifier_is_never_cut() -> None:
    # Two long identifiers could share their first 200 characters: such a record is left out instead.
    long_id = "X-" + "A" * 300
    assert n.MAX_ID_LENGTH == GcveRecord.key.type.length == GcveRecord.record_id.type.length == GcveVulnerability.canonical_id.type.length
    assert n.normalize({"id": long_id, "modified": "2026-12-01T10:00:00Z"}, "osv_example") is None
    assert n.normalize({"id": "X-" + "A" * 198, "modified": "2026-12-01T10:00:00Z"}, "osv_example") is not None
    assert n.normalize({"id": "X-\x001", "modified": "2026-12-01T10:00:00Z"}, "osv_example") is None
    record = n.normalize({"id": "GHSA-aaaa-bbbb-cccc", "aliases": ["CVE-2026-0008", "CVE-2026-" + "9" * 300, long_id]}, "github")
    assert record.aliases == record.cve_ids == ["CVE-2026-0008"]
    # The models leave an identifier as it is given, so that a lookup by it finds the row.
    assert GcveVulnerability(long_id).canonical_id == long_id
    assert GcveRecord(long_id.lower(), long_id).key == long_id.lower()


# --- a GNA record without a GCVE identifier -----------------------------------------------


def test_a_gna_record_filed_under_its_cve_identifier_does_not_link_to_itself() -> None:
    raw = _load("gna_with_cve.json")
    raw["cveMetadata"].pop("vulnId", None)
    raw["containers"]["cna"].pop("x_gcve", None)
    record = n.normalize(n.trim(raw), "gna-1")
    assert record.record_id == raw["cveMetadata"]["cveId"]
    assert (record.aliases, record.cve_ids) == ([], [])
    assert n.link_target(record) is None  # it used to name itself, and its own key was inserted twice
    # With a GCVE identifier of its own it still names the CVE it was also published as.
    assert n.link_target(n.normalize(n.trim(_load("gna_with_cve.json")), "gna-1")) == raw["cveMetadata"]["cveId"]
