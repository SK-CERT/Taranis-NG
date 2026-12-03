"""Edits of a report whose GCVE record is published: what is refused, and what repairs a record.

A published record stays valid through every edit of its report: an edit that would break it is
rolled back. A record that is invalid already (published under an earlier rule, or left with
nothing to relate to) must still take the edits that repair it, one by one - the row that will
hold the missing value starts empty. No database: the reports are built in memory as the GCVE
record tests build them, and the session is a stand-in.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

for _module in sorted((Path(__file__).parents[1] / "model").glob("*.py")):
    if _module.stem != "__init__":
        importlib.import_module(f"model.{_module.stem}")

from managers import gcve_publication  # noqa: E402 - after every mapper is registered
from model import report_item as report_item_module  # noqa: E402
from model.report_item import ReportItem  # noqa: E402
from model.report_item_type import AttributeGroupItem  # noqa: E402
from model.user import User  # noqa: E402
from test_gcve_record import _of_type, _value  # noqa: E402

USER = User(-1, "analyst", "Ann Analyst")
USER.id = 5
RELATES_TO_NOTHING = "Related records: a record of type 'deprecation' must relate to another record"
RELATED = {"destId": "GCVE-65535-2026-0002", "type": "related"}
RELATED_RECORDS_FIELD = 31


def _published(record_type: str, *extra: SimpleNamespace) -> SimpleNamespace:
    """A saved CVD Report of a record type whose GCVE record is published."""
    report = _of_type(record_type, *extra)
    report.id = 7
    report.is_cvd = True
    report.cve_assignment = None
    report.gna_short_name = "TEST-GNA"
    report.update_cpes = lambda: None
    report.ensure_link_keys = lambda: None
    report.touched = []
    report.gcve_assignment.touch = lambda: report.touched.append(True)
    return report


@pytest.fixture
def session(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """The session of ``session.report``: it counts commits and rollbacks, and knows one field of the report type."""
    state = SimpleNamespace(report=None, commits=0, rollbacks=0)
    field = SimpleNamespace(id=RELATED_RECORDS_FIELD, attribute=SimpleNamespace(default_value=None))

    def get(cls: type, _id: int) -> object:
        return field if cls is AttributeGroupItem else state.report

    def commit() -> None:
        state.commits += 1

    def rollback() -> None:
        state.rollbacks += 1

    monkeypatch.setattr(report_item_module.db, "session", SimpleNamespace(get=get, commit=commit, rollback=rollback))
    return state


# -- what an edit adds ---------------------------------------------------------------------------


def test_a_problem_is_added_when_its_field_had_none() -> None:
    before = [RELATES_TO_NOTHING]
    after = ["Description: required", "Related records: a record of type 'update' must relate to another record"]

    # The reason reads differently (the record type changed), but it is about the same field.
    assert gcve_publication.added_problems(before, after) == ["Description: required"]
    assert gcve_publication.added_problems(before, before) == []
    assert gcve_publication.added_problems(before, []) == []


def test_every_problem_of_a_valid_record_is_added() -> None:
    after = ["CVSS: the vector is not a CVSS 3.1 vector", "a CVD Report must be written in English"]

    assert gcve_publication.added_problems([], after) == after
    assert gcve_publication.added_problems(None, after) == after


# -- a record that is invalid already ------------------------------------------------------------


def test_a_row_is_added_to_a_published_record_that_is_already_invalid(session: SimpleNamespace) -> None:
    session.report = report = _published("deprecation")
    assert gcve_publication.problems(report) == [RELATES_TO_NOTHING]

    modified, data = ReportItem.update_report_item(
        7,
        {"add": True, "attribute_id": -1, "attribute_group_item_id": RELATED_RECORDS_FIELD},
        USER,
    )

    # The empty row that will hold the related record: refusing it left no way to repair the record.
    assert "error" not in data
    assert modified is True
    assert len(report.attributes) == 5
    assert (session.commits, session.rollbacks) == (1, 0)


def test_an_invalid_published_record_takes_an_edit_that_adds_nothing(session: SimpleNamespace) -> None:
    session.report = report = _published("deprecation")

    modified, data = ReportItem.update_report_item(7, {"update": True, "title": "Login bypass (withdrawn)"}, USER)

    assert "error" not in data
    assert modified is True
    assert report.title == "Login bypass (withdrawn)"
    assert (session.commits, session.rollbacks, report.touched) == (1, 0, [True])


def test_the_related_record_then_makes_it_valid(session: SimpleNamespace) -> None:
    session.report = report = _published("deprecation", _value("related_records", ""))
    related = report.attributes[-1]
    before = gcve_publication.problems(report)
    related.value = json.dumps(RELATED)
    data: dict = {}

    assert ReportItem._update_published_record(report, data, before) is True
    assert gcve_publication.problems(report) == []
    assert data == {"gcve_record_updated": True}


def test_an_edit_adding_a_problem_names_only_that_problem(session: SimpleNamespace) -> None:
    session.report = report = _published("deprecation")
    before = gcve_publication.problems(report)
    description = next(attribute for attribute in report.attributes if attribute.attribute_group_item.title == "Description")
    description.value = ""
    data: dict = {}

    assert ReportItem._update_published_record(report, data, before) is False

    assert data == {
        "error": "GCVE-65535-2026-0001 is published, and this change would add to what is wrong with its record: Description: required",
    }
    assert (session.rollbacks, report.touched) == (1, [])


# -- a valid record stays valid ------------------------------------------------------------------


def test_a_valid_published_record_still_refuses_the_edit_that_breaks_it(session: SimpleNamespace) -> None:
    session.report = report = _published("deprecation", _value("related_records", RELATED))
    assert gcve_publication.problems(report) == []
    related = report.attributes[-1]

    modified, data = ReportItem.update_report_item(7, {"delete": True, "attribute_id": related.id}, USER)

    assert modified is False
    assert data["error"] == f"GCVE-65535-2026-0001 is published, and this change would make its record invalid: {RELATES_TO_NOTHING}"
    assert (session.commits, session.rollbacks) == (0, 1)
