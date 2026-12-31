"""Searching the vulnerabilities by an identifier of another database.

The feed stores CVE, GHSA, GCVE and OSV records, but people also search by the identifiers that
name the same vulnerabilities elsewhere: the EUVD identifier ENISA gives a CVE
(EUVD-2026-108169 is CVE-2026-111497), or an advisory covering one CVE or many (RHSA-2026:10757,
ALSA, USN, SSA...). Such a search is resolved to the CVEs and GHSAs it names, through ENISA for
an EUVD identifier and through the record the GCVE instance holds for anything else, and the list
matches those too. Resolving never breaks the search: ENISA or GCVE being away only costs it.

Resolving tells somebody else what was searched for. So only an identifier of a known advisory
family is sent, never a host name, a ticket number or a product with its version; only while the
feed is switched on; and only when the list found nothing under the text itself.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from managers.gcve import euvd, resolve
from managers.gcve.client import GcveError, GcveNotFoundError
from model.gcve import GcveRecord, GcveVulnerability
from sqlalchemy.dialects import postgresql
from werkzeug.datastructures import MultiDict

if TYPE_CHECKING:
    from collections.abc import Callable

SETTINGS = SimpleNamespace(cache_ttl_hours=24)
RHSA = {
    "document": {"tracking": {"id": "RHSA-2026:10757"}, "title": "Important: brotli security update"},
    "vulnerabilities": [{"cve": "CVE-2026-111497"}, {"cve": "cve-2026-48751"}, {"cve": "CVE-2026-111497"}],
    "references": [{"url": "https://github.com/advisories/GHSA-9v8h-qqgm-4m35"}],
}


@pytest.fixture
def uncached(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """No Redis: every resolution loads, and the parts it was cached under are listed."""
    parts: list[str] = []

    def cached(part: str, _identifier: str, _settings: object, load: Callable[[], object], **_kwargs: object) -> object:
        parts.append(part)
        return load()

    monkeypatch.setattr(resolve, "cached", cached)
    monkeypatch.setattr(GcveRecord, "find_by_keys", classmethod(lambda _cls, _keys: []))
    return parts


def _client(answer: object) -> Callable[[object], object]:
    def record(_identifier: str) -> object:
        if isinstance(answer, Exception):
            raise answer
        return answer

    return lambda _settings: SimpleNamespace(record=record)


@pytest.mark.parametrize(
    "text",
    ["EUVD-2026-108169", "RHSA-2026:10757", "ALSA-2026:95618", "USN-8875-1", "SSA-045512", "SUSE-SU-2026:4928-1", "GO-2026-4322"],
)
def test_identifiers_of_other_databases_are_resolved(text: str) -> None:
    assert resolve.looks_like_identifier(text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "brotli",
        "log4j-core",  # no numbered part
        "buffer overflow",
        "CVE-2026-111497",  # stored kinds match as text
        "GHSA-9v8h-qqgm-4m35",
        "GCVE-1-2026-20157",
        "EUVD-2026-108169 brotli",
        "RHSA-" + "1" * 80,
    ],
)
def test_words_and_stored_kinds_are_only_matched_as_text(text: str) -> None:
    assert not resolve.looks_like_identifier(text)


@pytest.mark.parametrize(
    "text",
    [
        "windows-10",
        "log4j-2.17.1",
        "fw-01.corp.example",  # a host name
        "INC-2026-0042",  # a ticket of our own
        "go-1.21.5",  # a known family's letters, but a version
        "usn-server-01.example.org",
        "RHSA-2026:10757; DROP",
        "XRHSA-2026:10757",
        "RHSAX-2026:10757",
    ],
)
def test_what_merely_looks_like_an_identifier_stays_here(text: str) -> None:
    assert not resolve.looks_like_identifier(text)


@pytest.mark.parametrize(
    "text",
    [
        "PYSEC-2026-4322",
        "RUSTSEC-2026-0672",
        "UBUNTU-CVE-2026-90099",
        "OPENSUSE-SU-2026:12232-1",
        "CERTFR-2026-AVI-1382",
        "CNVD-2026-42986",
        "ncsc-2026-0453",
    ],
)
def test_the_families_the_feed_stores_or_shows_as_related_are_known(text: str) -> None:
    assert resolve.looks_like_identifier(text)


def test_nothing_is_resolved_unless_the_feed_is_on_and_the_text_is_a_known_identifier(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def keys_for(identifier: str, _settings: object) -> list[str]:
        asked.append(identifier)
        return ["cve-2026-111497"]

    monkeypatch.setattr(resolve, "keys_for", keys_for)
    enabled = SimpleNamespace(enabled=True, cache_ttl_hours=24)
    disabled = SimpleNamespace(enabled=False, cache_ttl_hours=24)
    assert resolve.search_keys("RHSA-2026:10757", None) == []  # no provider
    assert resolve.search_keys("RHSA-2026:10757", disabled) == []  # switched off, its data may still be listed
    for text in ("fw-01.corp.example", "INC-2026-0042", "CVE-2026-111497", "", None):
        assert resolve.search_keys(text, enabled) == []
    assert asked == []
    assert resolve.search_keys("RHSA-2026:10757", enabled) == ["cve-2026-111497"]
    assert asked == ["RHSA-2026:10757"]


@pytest.mark.usefixtures("uncached")
def test_an_euvd_identifier_resolves_to_the_aliases_enisa_lists(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        euvd,
        "lookup_identifier",
        lambda identifier: {"id": identifier, "aliases": ["CVE-2026-111497", "GHSA-9v8h-qqgm-4m35", "OSV-2026-1", "junk"]},
    )
    monkeypatch.setattr(resolve, "client_for", lambda _settings: pytest.fail("GCVE is not asked about an EUVD identifier"))
    assert resolve.keys_for(" EUVD-2026-108169 ", SETTINGS) == ["cve-2026-111497", "ghsa-9v8h-qqgm-4m35"]


def test_an_advisory_resolves_to_the_cves_and_ghsas_its_record_names(monkeypatch: pytest.MonkeyPatch, uncached: list[str]) -> None:
    monkeypatch.setattr(resolve, "client_for", _client(RHSA))
    assert resolve.keys_for("RHSA-2026:10757", SETTINGS) == ["cve-2026-111497", "cve-2026-48751", "ghsa-9v8h-qqgm-4m35"]
    assert uncached == ["resolve"]


@pytest.mark.usefixtures("uncached")
@pytest.mark.parametrize("answer", [None, [], GcveNotFoundError("vulnerability/X: not found")])
def test_an_identifier_gcve_does_not_know_names_nothing(monkeypatch: pytest.MonkeyPatch, answer: object) -> None:
    monkeypatch.setattr(resolve, "client_for", _client(answer))
    assert resolve.keys_for("RHSA-2099:1", SETTINGS) == []


@pytest.mark.usefixtures("uncached")
def test_gcve_or_enisa_being_away_costs_only_the_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(resolve, "client_for", _client(GcveError("vulnerability/X: timed out")))
    assert resolve.keys_for("RHSA-2026:10757", SETTINGS) == []

    def away(_identifier: str) -> dict:
        msg = "EUVD lookup failed"
        raise euvd.EuvdError(msg)

    monkeypatch.setattr(euvd, "lookup_identifier", away)
    assert resolve.keys_for("EUVD-2026-108169", SETTINGS) == []


def test_an_identifier_the_feed_stores_is_not_resolved(monkeypatch: pytest.MonkeyPatch, uncached: list[str]) -> None:
    monkeypatch.setattr(GcveRecord, "find_by_keys", classmethod(lambda _cls, keys: ["stored"] if keys == ["pysec-2026-4322"] else []))
    monkeypatch.setattr(resolve, "client_for", lambda _settings: pytest.fail("a stored identifier is matched as text"))
    assert resolve.keys_for("PYSEC-2026-4322", SETTINGS) == []
    assert uncached == []


class RecordingQuery:
    """Stands in for ``GcveVulnerability.query``: keeps the conditions the list filters by."""

    conditions: list

    def __init__(self) -> None:
        """Start without conditions."""
        self.conditions = []

    def filter(self, *conditions: object) -> RecordingQuery:
        """Keep the conditions."""
        self.conditions.extend(conditions)
        return self


def _search_sql(filters: dict) -> str:
    query = RecordingQuery()
    # Not monkeypatch: reading the query property first needs an application.
    GcveVulnerability.query = query
    try:
        GcveVulnerability._filtered(filters)
    finally:
        del GcveVulnerability.query
    return str(query.conditions[0].compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))


def test_the_list_matches_the_records_a_search_was_resolved_to() -> None:
    filters = GcveVulnerability.parse_filters(MultiDict([("search", "EUVD-2026-108169")]))
    assert "IN (" not in _search_sql(filters)
    filters["search_keys"] = ["cve-2026-111497", "ghsa-9v8h-qqgm-4m35"]
    sql = _search_sql(filters)
    assert "gcve_record.key IN ('cve-2026-111497', 'ghsa-9v8h-qqgm-4m35')" in sql
    assert "LIKE '%%euvd-2026-108169%%'" in sql or "LIKE '%euvd-2026-108169%'" in sql
