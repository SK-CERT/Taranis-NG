"""The records related to a vulnerability: the advisories GCVE links it to, and its EUVD entry.

The instance's linked records run to tens of megabytes for a much patched CVE, so the related
identifiers are read from its timeline, which dates every one of them (RHSA-2026:10757, ALSA...).
The EUVD identifier comes from ENISA through the EUVD data provider. Either may be missing.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

from managers.gcve import detail, euvd

if TYPE_CHECKING:
    import pytest

RESOURCES = Path(__file__).parent / "resources" / "gcve"


def _timeline() -> dict:
    return json.loads((RESOURCES / "timeline_brotli.json").read_text(encoding="utf-8"))


def test_the_timeline_lists_the_related_records_by_source() -> None:
    records = detail.trim_timeline(_timeline(), {"CVE-2026-111497"})["records"]
    assert "RHSA-2026:10757" in records["csaf_redhat"]
    assert records["csaf_redhat"] == sorted(set(records["csaf_redhat"]))  # each record once
    assert "ALSA-2026:10766" in records["osv_almalinux"]
    assert "GHSA-9v8h-qqgm-4m35" in records["github"]  # spelled as GitHub spells it
    # The vulnerability itself, KEV catalogs and sightings are not related records.
    assert all("CVE-2026-111497" not in ids for ids in records.values())
    assert not any("://" in source for source in records)


def test_an_euvd_entry_gives_its_identifier_link_and_advisories() -> None:
    payload = {
        "id": "EUVD-2026-108169",
        "aliases": "CVE-2026-111497\nGHSA-9v8h-qqgm-4m35\n",
        "enisaIdAdvisory": [
            {"advisory": {"id": "RHSA-2026:94459"}},
            {"advisory": {"id": "SUSE-SU-2026:4928-1"}},
            {"advisory": {"id": "RHSA-2026:94459"}},
            {"advisory": {}},
            "junk",
        ],
    }
    entry = euvd.parse(payload, "https://euvd.enisa.europa.eu/vulnerability/")
    assert entry == {
        "id": "EUVD-2026-108169",
        "url": "https://euvd.enisa.europa.eu/vulnerability/EUVD-2026-108169",
        "aliases": ["CVE-2026-111497", "GHSA-9v8h-qqgm-4m35"],
        "advisories": ["RHSA-2026:94459", "SUSE-SU-2026:4928-1"],
    }
    assert euvd.parse({"error": "EUVD not found"}, "https://euvd.enisa.europa.eu/vulnerability/") == {}


def test_only_cves_are_looked_up_at_enisa() -> None:
    item = SimpleNamespace(
        canonical_id="GHSA-47w9-6r3f-938g",
        records=[SimpleNamespace(record_id="GHSA-47w9-6r3f-938g"), SimpleNamespace(record_id="cve-2026-48751")],
    )
    assert euvd.candidates(item) == ["CVE-2026-48751"]


def test_related_merges_the_timeline_records_with_advisories_only_enisa_knows(monkeypatch: pytest.MonkeyPatch) -> None:
    item = SimpleNamespace(canonical_id="CVE-2026-111497", records=[SimpleNamespace(record_id="CVE-2026-111497")])
    settings = SimpleNamespace(web_url="https://db.gcve.eu/vuln/", cache_ttl_hours=24)
    monkeypatch.setattr(detail, "timeline", lambda *_args: {"records": {"csaf_redhat": ["RHSA-2026:10757"], "pysec": ["PYSEC-2026-4322"]}})
    entry = {
        "id": "EUVD-2026-108169",
        "url": "https://euvd.example/EUVD-2026-108169",
        "advisories": ["rhsa-2026:10757", "SUSE-SU-2026:4928-1"],
    }
    monkeypatch.setattr(detail, "cached", lambda _part, _id, _settings, _load, **_kwargs: entry)
    result = detail.related(item, settings, client=None)
    assert result["euvd"] == {"id": "EUVD-2026-108169", "url": "https://euvd.example/EUVD-2026-108169"}
    groups = {group["source"]: [entry["id"] for entry in group["ids"]] for group in result["groups"]}
    assert groups == {"csaf_redhat": ["RHSA-2026:10757"], "pysec": ["PYSEC-2026-4322"], "euvd": ["SUSE-SU-2026:4928-1"]}
    assert result["groups"][0]["ids"][0]["url"] == "https://db.gcve.eu/vuln/RHSA-2026:10757"


def test_related_survives_enisa_being_away(monkeypatch: pytest.MonkeyPatch) -> None:
    item = SimpleNamespace(canonical_id="CVE-2026-111497", records=[])
    settings = SimpleNamespace(web_url="https://db.gcve.eu/vuln/", cache_ttl_hours=24)
    monkeypatch.setattr(detail, "timeline", lambda *_args: {"records": {"csaf_redhat": ["RHSA-2026:10757"]}})

    def unreachable(*_args: object, **_kwargs: object) -> dict:
        msg = "ENISA is away"
        raise euvd.EuvdError(msg)

    monkeypatch.setattr(detail, "cached", unreachable)
    result = detail.related(item, settings, client=None)
    assert result["euvd"] is None
    assert result["groups"][0]["source"] == "csaf_redhat"
