"""Reading the GCVE feed: the record formats, which record is shown, and when a change matters.

The fixtures are real records from db.gcve.eu (November 2026), trimmed the way they are stored
(:func:`normalize.trim`). Everything tested here is pure; no database or network is involved.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from managers.gcve import compose, detail
from managers.gcve import normalize as n

RESOURCES = Path(__file__).parent / "resources" / "gcve"


def _load(name: str) -> dict:
    return json.loads((RESOURCES / name).read_text(encoding="utf-8"))


def _record(name: str, source: str) -> n.NormalizedRecord:
    record = n.normalize(_load(name), source)
    assert record is not None
    return record


# --- identifiers -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("identifier", "display", "kind"),
    [
        ("cve-2026-111497", "CVE-2026-111497", n.KIND_CVE),
        ("GCVE-0-2026-111497", "CVE-2026-111497", n.KIND_CVE),
        ("gcve-1-2026-20157", "GCVE-1-2026-20157", n.KIND_GCVE),
        ("ghsa-47W9-6R3F-938G", "GHSA-47w9-6r3f-938g", n.KIND_GHSA),
        ("PYSEC-2025-19", "PYSEC-2025-19", n.KIND_OSV),
        ("UBUNTU-CVE-2026-121958", "UBUNTU-CVE-2026-121958", n.KIND_OSV),
    ],
)
def test_identifiers_are_spelled_as_their_issuer_spells_them(identifier: str, display: str, kind: str) -> None:
    assert n.display_id(identifier) == display
    assert n.kind_of(identifier) == kind
    assert n.record_key(identifier) == display.lower()


def test_a_cve_has_a_gcve0_spelling() -> None:
    assert n.gcve0_id("CVE-2026-111497") == "GCVE-0-2026-111497"
    assert n.gcve0_id("GHSA-47w9-6r3f-938g") is None


def test_the_source_of_a_bulk_record_is_guessed_from_its_shape() -> None:
    assert n.guess_source(_load("cve_brotli.json")) == "cvelistv5"
    assert n.guess_source(_load("gna_with_cve.json")) == "gna-1"
    assert n.guess_source(_load("ghsa_lxd.json")) == "github"
    assert n.guess_source(_load("pysec_future.json")) == "pysec"


# --- the formats -------------------------------------------------------------------------


def test_a_cve_record_reads_with_its_cna_score_ssvc_epss_and_vex() -> None:
    record = _record("cve_brotli.json", "cvelistv5")
    assert record.record_id == "CVE-2026-111497"
    assert record.kind == n.KIND_CVE
    assert record.title == "Out-of-Bounds Write in Google Brotli Decoder"
    assert record.published == datetime(2026, 10, 22, 13, 35, 41, 975000, tzinfo=UTC)
    best = n.best_cvss(record.cvss)
    assert (best.source, best.version, best.score, best.severity) == ("cna", "4.0", 9.2, "CRITICAL")
    assert record.cwe_ids == ["CWE-787", "CWE-252"]
    assert record.cwe_names["CWE-787"] == "Out-of-bounds Write"
    assert (record.products[0].vendor, record.products[0].product) == ("Google", "Brotli")
    assert record.ssvc.exploitation == "active"
    assert record.ssvc.technical_impact == "total"
    assert record.ssvc.provider == "CISA-ADP"
    assert record.epss == pytest.approx(0.82641)
    vendors = {summary.vendor: summary for summary in record.vex}
    assert vendors["redhat"].severity == "Important"
    assert vendors["redhat"].severity_rank == 3
    assert vendors["redhat"].known_affected == 21


def test_a_cve_without_a_cna_score_shows_nvds() -> None:
    record = _record("cve_nvd_scored.json", "cvelistv5")
    best = n.best_cvss(record.cvss)
    assert best.source == "nvd"
    assert best.score == 4.7
    assert record.ssvc is not None
    assert record.ssvc.exploitation == "none"


def test_a_ghsa_is_scored_from_its_vector() -> None:
    record = _record("ghsa_lxd.json", "github")
    assert record.kind == n.KIND_GHSA
    assert record.record_id == "GHSA-47w9-6r3f-938g"
    best = n.best_cvss(record.cvss)
    assert (best.version, best.score, best.severity) == ("3.1", 9.9, "CRITICAL")
    assert record.cwe_ids == ["CWE-862"]
    assert (record.products[0].vendor, record.products[0].product) == ("Go", "github.com/canonical/lxd")
    # It references CVE-2026-48751 (a different advisory) but claims no alias.
    assert record.aliases == []


def test_a_gna_record_is_gcve_native_and_names_its_cve() -> None:
    record = _record("gna_with_cve.json", "gna-1")
    assert record.kind == n.KIND_GCVE
    assert record.record_id.startswith("GCVE-1-")
    assert record.cve_ids == ["CVE-2026-77812"]


def _bcp_05(raw: dict, entries: list[dict]) -> dict:
    """The record as GNAs following GCVE-BCP-05 publish it: the identifier in x_gcve only."""
    raw = json.loads(json.dumps(raw))
    raw["cveMetadata"].pop("vulnId", None)
    raw["containers"]["cna"]["x_gcve"] = entries
    return raw


def test_a_gna_record_is_identified_by_its_x_gcve_entry() -> None:
    raw = _load("gna_with_cve.json")
    identifier = n.gcve_vuln_id(raw)
    assert identifier is not None
    assert identifier.upper().startswith("GCVE-1-")

    advisory = _bcp_05(raw, [{"vulnId": "GCVE-1-2026-0042", "recordType": "advisory"}])
    assert n.gcve_vuln_id(advisory) == "GCVE-1-2026-0042"
    assert n.guess_source(advisory) == "gna-1"
    assert n.normalize(advisory, "gna-1").record_id == "GCVE-1-2026-0042"

    # An update names itself in its only entry; with several entries, the advisory one is the record's.
    update = _bcp_05(raw, [{"vulnId": "GCVE-1-2026-0043", "recordType": "update", "relationships": []}])
    assert n.gcve_vuln_id(update) == "GCVE-1-2026-0043"
    both = _bcp_05(raw, [{"vulnId": "GCVE-1-2026-0044", "recordType": "update"}, {"vulnId": "gcve-1-2026-0044", "recordType": "advisory"}])
    assert n.gcve_vuln_id(both) == "gcve-1-2026-0044"
    assert n.normalize(both, "gna-1").record_id == "GCVE-1-2026-0044"

    assert n.gcve_vuln_id(_bcp_05(raw, [])) is None


def test_trimmed_records_read_the_same_as_the_originals() -> None:
    raw = _load("cve_nvd_scored.json")
    assert n.normalize(n.trim(raw), "cvelistv5") == n.normalize(raw, "cvelistv5")


def test_trim_drops_linked_records_and_html_copies() -> None:
    raw = _load("cve_brotli.json")
    raw[n.LINKED] = {"csaf_redhat": [["rhsa-1", {"huge": True}]]}
    raw["containers"]["cna"]["descriptions"][0]["supportingMedia"] = [{"type": "text/html", "value": "<p>x</p>"}]
    trimmed = n.trim(raw)
    assert n.LINKED not in trimmed
    assert "supportingMedia" not in trimmed["containers"]["cna"]["descriptions"][0]


def test_dates_in_the_future_are_read_as_written() -> None:
    record = _record("pysec_future.json", "pysec")
    assert record.updated.year == 2027  # the sync, not the reader, refuses to believe it


# --- linking -----------------------------------------------------------------------------


def test_records_naming_one_cve_join_it() -> None:
    assert n.link_target(_record("ghsa_with_cve.json", "github")) == "CVE-2026-122001"
    assert n.link_target(_record("gna_with_cve.json", "gna-1")) == "CVE-2026-77812"
    assert n.link_target(_record("pysec_future.json", "pysec")) == "CVE-2025-1889"


def test_a_cve_and_a_ghsa_without_alias_stand_alone() -> None:
    assert n.link_target(_record("cve_brotli.json", "cvelistv5")) is None
    assert n.link_target(_record("ghsa_lxd.json", "github")) is None


def test_distribution_advisories_bundling_cves_are_skipped() -> None:
    assert n.link_target(_record("alma_bundle.json", "osv_almalinux")) == n.SKIP
    notice = n.NormalizedRecord(
        record_id="USN-8875-1",
        source="osv_ubuntu",
        kind=n.KIND_OSV,
        aliases=["UBUNTU-CVE-2022-3114", "UBUNTU-CVE-2023-54125"],
    )
    assert n.link_target(notice) == n.SKIP


def test_a_ghsa_naming_several_cves_stays_a_vulnerability() -> None:
    record = n.NormalizedRecord(record_id="GHSA-aaaa-bbbb-cccc", source="github", kind=n.KIND_GHSA, cve_ids=["CVE-2026-1", "CVE-2026-2"])
    assert n.link_target(record) is None


def test_an_osv_record_naming_one_ghsa_joins_it() -> None:
    record = n.NormalizedRecord(record_id="RUSTSEC-2026-0455", source="osv_rustsec", kind=n.KIND_OSV, aliases=["GHSA-7p9w-p5qm-5gc5"])
    assert n.link_target(record) == "GHSA-7p9w-p5qm-5gc5"


# --- composing ---------------------------------------------------------------------------


def test_a_published_cve_is_the_main_record() -> None:
    cve = _record("cve_brotli.json", "cvelistv5")
    ghsa = _record("ghsa_lxd.json", "github")
    gna = _record("gna_with_cve.json", "gna-1")
    assert [record.kind for record in compose.ordered([ghsa, gna, cve])] == [n.KIND_CVE, n.KIND_GCVE, n.KIND_GHSA]


def test_gaps_of_the_main_record_are_filled_from_the_others() -> None:
    cve = n.NormalizedRecord(record_id="CVE-2099-1", source="cvelistv5", kind=n.KIND_CVE, description="A flaw. More text.")
    ghsa = _record("ghsa_lxd.json", "github")
    composed = compose.compose([ghsa, cve])
    assert composed.canonical_id == "CVE-2099-1"
    assert composed.cvss.score == 9.9  # the CVE has none
    assert composed.title == "LXD has restricted project bypass leading to arbitrary command execution"
    assert composed.description == "A flaw. More text."
    assert [product.product for product in composed.products] == ["github.com/canonical/lxd"]


def test_a_ghsa_mirroring_a_rejected_cve_is_rejected() -> None:
    rejected = n.NormalizedRecord(record_id="CVE-2026-122001", source="cvelistv5", kind=n.KIND_CVE, state="REJECTED")
    mirror = _record("ghsa_with_cve.json", "github")
    composed = compose.compose([rejected, mirror])
    assert composed.canonical_id == mirror.record_id  # a rejected CVE ranks last
    assert composed.state == "REJECTED"


def test_the_vex_summary_feeds_the_filters() -> None:
    composed = compose.compose([_record("cve_brotli.json", "cvelistv5")])
    assert composed.vex_vendors == ",microsoft,redhat,"
    assert composed.vex_severity_rank == 3
    assert composed.vex_known_affected == 42


def test_the_detail_links_the_other_identifiers() -> None:
    result = compose.detail(
        [_record("ghsa_with_cve.json", "github"), n.NormalizedRecord(record_id="CVE-2026-122001", source="cvelistv5", kind=n.KIND_CVE)],
        "https://db.gcve.eu/vuln/",
    )
    assert result["canonical_id"] == "CVE-2026-122001"
    assert result["gcve0_id"] == "GCVE-0-2026-122001"
    assert result["web_url"] == "https://db.gcve.eu/vuln/CVE-2026-122001"
    assert result["other_ids"] == [
        {"id": "GHSA-x4q5-jc3v-xwpf", "source": "github", "kind": n.KIND_GHSA, "url": "https://db.gcve.eu/vuln/GHSA-x4q5-jc3v-xwpf"},
    ]


# --- significant change ------------------------------------------------------------------


def test_a_severity_change_kev_listing_rising_exploitation_or_new_main_record_matter() -> None:
    before = compose.significance("HIGH", kev=False, ssvc_exploitation="none", canonical_id="GHSA-x")
    assert compose.is_significant_change(before, compose.significance("CRITICAL", kev=False, ssvc_exploitation="none", canonical_id="GHSA-x"))
    assert compose.is_significant_change(before, compose.significance("HIGH", kev=True, ssvc_exploitation="none", canonical_id="GHSA-x"))
    assert compose.is_significant_change(before, compose.significance("HIGH", kev=False, ssvc_exploitation="poc", canonical_id="GHSA-x"))
    assert compose.is_significant_change(before, compose.significance("HIGH", kev=False, ssvc_exploitation="none", canonical_id="CVE-1"))


def test_other_changes_keep_a_vulnerability_read() -> None:
    before = compose.significance("HIGH", kev=True, ssvc_exploitation="active", canonical_id="CVE-1")
    assert not compose.is_significant_change(before, before)
    assert not compose.is_significant_change(before, compose.significance("HIGH", kev=True, ssvc_exploitation="poc", canonical_id="CVE-1"))
    assert not compose.is_significant_change(None, before)


# --- the lazily loaded parts -------------------------------------------------------------


def test_the_timeline_counts_sightings_per_day_and_marks_other_records_minor() -> None:
    result = detail.trim_timeline(_load("timeline_brotli.json"), {"CVE-2026-111497"})
    events = result["events"]
    assert result["total"] == 3636
    assert [event["timestamp"] for event in events] == sorted(event["timestamp"] for event in events)
    seen = [event for event in events if event["label"] == "Seen"]
    assert seen
    assert all("count" in event for event in seen)
    own_milestones = [event for event in events if event["kind"] == "milestone" and event["record"] == "CVE-2026-111497"]
    assert own_milestones
    assert not any(event["minor"] for event in own_milestones)
    foreign = [event for event in events if event["kind"] == "milestone" and event["record"] != "CVE-2026-111497"]
    assert foreign
    assert all(event["minor"] for event in foreign)
    assert any(event["kind"] == "kev" and not event["minor"] for event in events)


def test_the_timeline_is_capped_keeping_major_events_first() -> None:
    payload = {
        "data": [
            {"timestamp": f"2026-01-{day:02d}T00:00:00Z", "kind": "milestone", "label": "Published", "record": "OTHER-1"}
            for day in range(1, 29)
        ]
        + [{"timestamp": "2026-02-01T00:00:00Z", "kind": "kev", "label": "Asserted", "record": "CVE-1"}],
    }
    result = detail.trim_timeline(payload, {"CVE-1"}, limit=5)
    assert result["truncated"] is True
    assert len(result["events"]) == 5
    assert any(event["kind"] == "kev" for event in result["events"])
