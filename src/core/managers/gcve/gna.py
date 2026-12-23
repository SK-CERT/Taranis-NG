"""Names of the GCVE Numbering Authorities (GNAs), looked up by their number.

A GNA publishes GCVE identifiers of its own (GCVE-1-2026-20157 is CIRCL's, GNA 1) and the GCVE
instance serves them as the source ``gna-<number>``. The GCVE GNA directory maps those numbers to
the authority's short and full name and its website, which is what people recognise. Core
downloads it, checks its signature and keeps it in one place, :mod:`managers.gna_directory`, which
also confirms the organizations' own GNA numbers; the GCVE_GNA_DIRECTORY_URL setting says where it
comes from, and an empty URL turns the lookup off.

Every failure degrades instead of raising: without a directory a GNA is shown by its number.
"""

from __future__ import annotations

import re

from flask import g, has_app_context
from managers import gna_directory
from managers.log_manager import logger

GNA_SOURCE_RE = re.compile(r"^gna-(\d+)$", re.IGNORECASE)
GCVE_ID_RE = re.compile(r"^GCVE-(\d+)-\d{4}-\d+$", re.IGNORECASE)


def gna_number(value: str | None) -> int | None:
    """The GNA number of a source (``gna-1``) or a GCVE identifier (``GCVE-1-2026-20157``)."""
    text = (value or "").strip()
    match = GNA_SOURCE_RE.match(text) or GCVE_ID_RE.match(text)
    return int(match.group(1)) if match else None


def describe(value: str | None) -> dict | None:
    """The GNA a source or GCVE identifier belongs to: ``id``, ``short_name``, ``full_name``, ``url``.

    None when it names no GNA, the lookup is off, or the directory does not know it.
    """
    number = gna_number(value)
    if number is None:
        return None
    entry = _entries().get(str(number)) or {}
    short_name = entry.get("short_name")
    if not short_name:
        return None
    # The directory keeps only web addresses (see gna_directory.clean_entry).
    return {"id": number, "short_name": short_name, "full_name": entry.get("full_name") or short_name, "url": entry.get("gcve_url")}


def refresh_if_due() -> None:
    """Download the directory again when it is due (see :func:`managers.gna_directory.directory`)."""
    gna_directory.directory()


def _entries() -> dict[str, dict]:
    """The directory's entries by GNA number, read once per request."""
    if has_app_context() and "gcve_gna_entries" in g:
        return g.gcve_gna_entries
    try:
        entries = (gna_directory.directory() or {}).get("entries") or {}
    except Exception:
        logger.exception("GCVE: could not read the GNA directory")
        entries = {}
    if has_app_context():
        g.gcve_gna_entries = entries
    return entries
