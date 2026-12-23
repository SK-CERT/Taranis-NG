"""The GCVE Numbering Authorities are named from the GCVE GNA directory (managers.gna_directory).

A GNA record arrives as the source ``gna-1`` or with an identifier like ``GCVE-1-2026-20157``; the
directory says GNA 1 is CIRCL. The directory is the one core downloads, checks and keeps for the
organizations' own GNA numbers too; a directory that is missing or cannot be read costs the names,
never the page.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import pytest
from flask import Flask
from managers import gna_directory
from managers.gcve import gna

DIRECTORY = [
    {"id": 0, "short_name": "CVE", "full_name": "CVE Program"},
    {
        "id": 1,
        "short_name": "CIRCL",
        "full_name": "Computer Incident Response Center Luxembourg",
        "gcve_url": "https://vulnerability.circl.lu/",
    },
    {"id": 1988, "short_name": "VULNARCHIVE", "gcve_url": "javascript:alert(1)"},
    {"id": 7, "full_name": "Without a short name"},
]
MIGRATION = Path(__file__).parents[1] / "migrations" / "versions" / "f667d7376f7f_gcve.py"


@pytest.fixture
def directory(monkeypatch: pytest.MonkeyPatch) -> dict:
    """The directory as gna_directory keeps it, counting the reads."""
    state: dict[str, Any] = {"data": {"entries": gna_directory.parse(json.dumps(DIRECTORY).encode())}, "reads": 0}

    def read(force: bool = False) -> dict | None:  # noqa: ARG001
        state["reads"] += 1
        if isinstance(state["data"], Exception):
            raise state["data"]
        return state["data"]

    monkeypatch.setattr(gna_directory, "directory", read)
    return state


def test_gna_numbers_come_from_sources_and_gcve_identifiers() -> None:
    assert gna.gna_number("gna-1") == 1
    assert gna.gna_number("GNA-1988") == 1988
    assert gna.gna_number("GCVE-1-2026-20157") == 1
    assert gna.gna_number("gcve-0-2026-111497") == 0
    assert gna.gna_number("cvelistv5") is None
    assert gna.gna_number("GHSA-47w9-6r3f-938g") is None
    assert gna.gna_number(None) is None


@pytest.mark.usefixtures("directory")
def test_a_gna_is_described_from_the_directory() -> None:
    assert gna.describe("gna-1") == {
        "id": 1,
        "short_name": "CIRCL",
        "full_name": "Computer Incident Response Center Luxembourg",
        "url": "https://vulnerability.circl.lu/",
    }
    # Only web addresses are links; the short name stands in for a missing full name.
    assert gna.describe("GCVE-1988-2026-0551") == {"id": 1988, "short_name": "VULNARCHIVE", "full_name": "VULNARCHIVE", "url": None}
    assert gna.describe("gna-7") is None
    assert gna.describe("gna-42") is None
    assert gna.describe("github") is None


def test_the_directory_is_read_once_a_request(directory: dict) -> None:
    with Flask(__name__).app_context():
        described = [gna.describe("gna-1"), gna.describe("gna-0")]
    assert [entry and entry["short_name"] for entry in described] == ["CIRCL", "CVE"]
    assert directory["reads"] == 1


def test_without_a_directory_a_gna_has_no_name(directory: dict) -> None:
    directory["data"] = None  # the lookup is off, or nothing could be downloaded yet
    assert gna.describe("gna-1") is None
    directory["data"] = RuntimeError("Redis is down")
    assert gna.describe("gna-1") is None


def test_the_pull_refreshes_the_directory_when_due(directory: dict) -> None:
    gna.refresh_if_due()
    assert directory["reads"] == 1


def test_the_feed_leaves_the_directory_setting_to_the_gna_revision() -> None:
    # 6d1f0a9c3e25 adds GCVE_GNA_DIRECTORY_URL; downgrading the feed must not take it away.
    source = MIGRATION.read_text(encoding="utf-8")
    functions = {node.name: ast.unparse(node) for node in ast.parse(source).body if isinstance(node, ast.FunctionDef)}
    assert "settings" not in functions["upgrade"]
    assert "settings" not in functions["downgrade"]
