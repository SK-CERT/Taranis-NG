"""Searching by an identifier the feed only mentions: an EUVD identifier, an RHSA, an ALSA...

The list matches the identifiers of the records it stores (CVE, GHSA, GCVE, PYSEC...). Other
identifiers name the same vulnerabilities elsewhere: ENISA gives every CVE an EUVD identifier, and a
distribution advisory covers one CVE or many. A search that is such an identifier and matches
nothing here is resolved to the CVEs (and GHSAs) it names: an EUVD identifier through ENISA (the
EUVD data provider), anything else through the record the GCVE instance holds under it. The
answer is cached like the rest of the detail, an unknown identifier included.

Resolving sends the search text to another party, so it is kept to what is certainly a public
advisory identifier (:data:`KNOWN_FAMILIES`), to a feed that is switched on, and to searches the
list could not answer itself (:func:`search_keys`). A host name, a ticket number or a product
with its version looks like an identifier too, and stays here.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

from managers.gcve import euvd
from managers.gcve.client import GcveError, GcveNotFoundError, client_for
from managers.gcve.detail import cached
from managers.gcve.normalize import CVE_RE, GHSA_RE, record_key
from managers.log_manager import logger
from model.gcve import GcveRecord

if TYPE_CHECKING:
    from managers.gcve.settings import GcveSettings

# The advisory families whose identifiers are resolved. They are the ones this code base names:
# ENISA's (euvd.EUVD_RE); the advisories this module was written for and is tested with (RHSA,
# ALSA, USN, SSA, SUSE-SU, GO); the OSV families the feed stores besides CVE, GHSA and GCVE
# (normalize.guess_source), asked about only when the feed does not hold the record; and the
# families the related-records tab shows next to them (tests/resources/gcve/timeline_brotli.json).
# CVE, GHSA and GCVE identifiers are not here: the list matches them as text, see below.
KNOWN_FAMILIES = (
    "EUVD",
    "RHSA",
    "ALSA",
    "USN",
    "SSA",
    "SUSE-SU",
    "GO",
    "PYSEC",
    "RUSTSEC",
    "UBUNTU-CVE",
    "OPENSUSE-SU",
    "CERTFR",
    "CNVD",
    "NCSC",
)
# A known family, a number, and more parts joined by dashes or colons: EUVD-2026-108169,
# RHSA-2026:10757, USN-8875-1, SSA-045512, CERTFR-2026-AVI-1382. No dots, so no version or host.
IDENTIFIER_RE = re.compile(r"^(?:" + "|".join(re.escape(family) for family in KNOWN_FAMILIES) + r")-\d+(?:[-:][0-9A-Za-z]+)*$", re.IGNORECASE)
MAX_LENGTH = 80
MAX_KEYS = 1000
CVE_FIND_RE = re.compile(r"\bCVE-\d{4}-\d{4,}\b", re.IGNORECASE)
GHSA_FIND_RE = re.compile(r"\bGHSA(?:-[0-9a-z]{4}){3}\b", re.IGNORECASE)


def looks_like_identifier(text: str | None) -> bool:
    """Whether a search is one identifier of a known advisory family rather than words.

    CVE, GHSA and GCVE identifiers are what the feed stores: one it does not hold is not in it,
    so those are only matched as text. Anything else that merely has the shape of an identifier
    (``INC-2026-0042``, ``windows-10``, ``fw-01.corp.example``) is nobody else's business.
    """
    value = (text or "").strip()
    return 0 < len(value) <= MAX_LENGTH and bool(IDENTIFIER_RE.match(value))


def search_keys(text: str | None, settings: GcveSettings | None) -> list[str]:
    """The record keys a search the list could not answer stands for; empty when it is not resolved.

    To call only after the list found nothing under the text. Nothing is asked of anybody
    unless the feed is switched on and the text is an identifier of a known family.
    """
    if settings is None or not settings.enabled or not looks_like_identifier(text):
        return []
    return keys_for(str(text), settings)


def keys_for(identifier: str, settings: GcveSettings) -> list[str]:
    """The record keys an identifier stands for; empty when it is stored itself or names nothing."""
    identifier = identifier.strip()
    if GcveRecord.find_by_keys([record_key(identifier)]):
        return []
    try:
        return cached("resolve", identifier, settings, lambda: named_by(identifier, settings))
    except (GcveError, euvd.EuvdError) as error:
        logger.warning(f"GCVE: could not resolve {identifier}: {error}")
        return []


def named_by(identifier: str, settings: GcveSettings) -> list[str]:
    """The CVE and GHSA keys an identifier names, asked of ENISA or of the GCVE instance."""
    if euvd.EUVD_RE.match(identifier):
        return _keys(euvd.lookup_identifier(identifier).get("aliases") or [])
    try:
        record = client_for(settings).record(identifier)
    except GcveNotFoundError:
        return []
    if not record:
        return []
    text = json.dumps(record)
    return _keys(CVE_FIND_RE.findall(text) + GHSA_FIND_RE.findall(text))


def _keys(identifiers: list[str]) -> list[str]:
    keys: list[str] = []
    for identifier in identifiers:
        key = record_key(identifier)
        if (CVE_RE.match(key) or GHSA_RE.match(key)) and key not in keys:
            keys.append(key)
    return keys[:MAX_KEYS]
