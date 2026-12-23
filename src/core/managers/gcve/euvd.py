"""The EU Vulnerability Database (EUVD) entry of a vulnerability, from ENISA.

ENISA gives every CVE an identifier of its own (EUVD-2026-108169) and lists the advisories that
cover it (RHSA, SUSE-SU, SSA...). The GCVE instance does not carry it, so it comes from the EUVD
data provider of Configuration > Data Providers (api_url, web_url and user agent), looked up when
a vulnerability is opened and cached with the rest of its detail. Without that provider there is
no EUVD entry.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING

import requests
from managers.gcve.normalize import KIND_CVE, display_id, kind_of
from model.data_provider import DataProvider

if TYPE_CHECKING:
    from model.gcve import GcveVulnerability

API_TYPE = "EUVD"
TIMEOUT = (5, 30)
# An entry lists every advisory with its products; a much patched CVE runs to a few megabytes.
MAX_BYTES = 32 * 1024 * 1024
MAX_ADVISORIES = 1000
EUVD_RE = re.compile(r"^EUVD-\d{4}-\d+$", re.IGNORECASE)


class EuvdError(Exception):
    """ENISA could not be reached or answered with something unusable."""


def provider() -> DataProvider | None:
    """The EUVD data provider, if one is configured."""
    return DataProvider.find_by_type(API_TYPE)


def candidates(item: GcveVulnerability) -> list[str]:
    """The CVE identifiers to look a vulnerability up by: ENISA only knows CVEs."""
    identifiers = [item.canonical_id, *(row.record_id for row in item.records)]
    result = []
    for identifier in identifiers:
        value = display_id(identifier)
        if kind_of(value) == KIND_CVE and value not in result:
            result.append(value)
    return result


def lookup_for(item: GcveVulnerability) -> dict:
    """The EUVD entry of a vulnerability: ``id``, ``url`` and ``advisories``; empty when ENISA has none.

    Raises:
        EuvdError: When ENISA could not be asked; a missing entry is not an error.
    """
    source = provider()
    if source is None or not (source.api_url or "").strip():
        return {}
    for identifier in candidates(item)[:3]:
        payload = _fetch(source, identifier)
        if payload:
            return parse(payload, source.web_url)
    return {}


def lookup_identifier(identifier: str) -> dict:
    """The ENISA entry an EUVD identifier names, with the identifiers it is also known by; empty if none.

    Raises:
        EuvdError: When ENISA could not be asked.
    """
    source = provider()
    if source is None or not (source.api_url or "").strip() or not EUVD_RE.match(identifier.strip()):
        return {}
    payload = _fetch(source, identifier.strip())
    return parse(payload, source.web_url) if payload else {}


def _fetch(source: DataProvider, identifier: str) -> dict | None:
    url = source.api_url.rstrip("/") + "/enisaid"
    headers = {"Accept": "application/json"}
    if (source.user_agent or "").strip():
        headers["User-Agent"] = source.user_agent.strip()
    try:
        with requests.get(url, params={"id": identifier}, headers=headers, timeout=TIMEOUT, stream=True) as response:
            if response.status_code == requests.codes.not_found:
                return None
            response.raise_for_status()
            content = response.raw.read(MAX_BYTES + 1, decode_content=True)
    except requests.RequestException as error:
        msg = f"EUVD lookup of {identifier} failed: {error}"
        raise EuvdError(msg) from error
    if len(content) > MAX_BYTES:
        msg = f"EUVD entry of {identifier} is larger than {MAX_BYTES} bytes"
        raise EuvdError(msg)
    try:
        payload = json.loads(content)
    except ValueError as error:
        msg = f"EUVD entry of {identifier} is not JSON"
        raise EuvdError(msg) from error
    return payload if isinstance(payload, dict) else None


def parse(payload: dict, web_url: str | None) -> dict:
    """The parts of an ENISA entry the detail shows."""
    identifier = str(payload.get("id") or "").strip()
    if not EUVD_RE.match(identifier):
        return {}
    advisories = []
    for entry in payload.get("enisaIdAdvisory") or []:
        advisory = entry.get("advisory") if isinstance(entry, dict) else None
        value = str((advisory or {}).get("id") or "").strip()
        if value and value not in advisories:
            advisories.append(value)
        if len(advisories) >= MAX_ADVISORIES:
            break
    aliases = [value.strip() for value in str(payload.get("aliases") or "").splitlines() if value.strip()]
    base = (web_url or "").strip().rstrip("/")
    return {
        "id": identifier.upper(),
        "url": f"{base}/{identifier.upper()}" if base else None,
        "aliases": aliases[:MAX_ADVISORIES],
        "advisories": advisories,
    }
