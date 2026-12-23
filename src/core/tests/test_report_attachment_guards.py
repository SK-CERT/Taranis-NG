"""The attachment endpoints of a report: what a file may be uploaded into, and what they remove.

A file is stored as a value of the report, its name as the value. Uploaded into a field that is
not an attachment field, that name became a CVSS vector or a CVE ID of the report, and the delete
endpoint removed any value by its id - both past the checks every other edit goes through. An
upload now names an attachment field of the report's type, a removal a value that holds a file,
and both keep the reserved CVE ID in its field and a published GCVE record valid.

No database: the reports are built in memory as the GCVE record tests build them, and the
session is a stand-in.
"""

from __future__ import annotations

import importlib
import io
from http import HTTPStatus
from pathlib import Path
from types import SimpleNamespace

import pytest

for _module in sorted((Path(__file__).parents[1] / "model").glob("*.py")):
    if _module.stem != "__init__":
        importlib.import_module(f"model.{_module.stem}")

from api import analyze as analyze_api  # noqa: E402 - after every mapper is registered
from flask import Flask  # noqa: E402
from managers import gcve_publication  # noqa: E402
from model import report_item as report_item_module  # noqa: E402
from model.report_item import ReportItem  # noqa: E402
from model.user import User  # noqa: E402
from shared.schema.attribute import AttributeType  # noqa: E402
from test_gcve_record import _minimal, _value  # noqa: E402

USER = User(-1, "analyst", "Ann Analyst")
USER.id = 5
CVSS_VECTOR = "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"
CVSS_FIELD = 11
ATTACHMENT_FIELD = 40
FIELD_OF_ANOTHER_TYPE = 99


def _field(field_id: int, attribute_type: AttributeType) -> SimpleNamespace:
    return SimpleNamespace(id=field_id, attribute=SimpleNamespace(type=attribute_type))


def _cvd(*extra: SimpleNamespace, **fields: object) -> SimpleNamespace:
    """A saved CVD Report with a CVSS vector, whose GCVE record is published and valid.

    Its type has the CVSS field and, as an administrator may add one, an attachment field.
    """
    report = _minimal(_value("cvss", CVSS_VECTOR), *extra, **fields)
    report.id = 7
    report.is_cvd = True
    report.cve_assignment = fields.get("cve_assignment")
    report.gna_short_name = "TEST-GNA"
    report.report_item_type.attribute_groups = [
        SimpleNamespace(attribute_group_items=[_field(CVSS_FIELD, AttributeType.CVSS), _field(ATTACHMENT_FIELD, AttributeType.ATTACHMENT)]),
    ]
    for attribute in report.attributes:
        attribute.binary_mime_type = None
    report.touched = []
    report.gcve_assignment.touch = lambda: report.touched.append(True)
    return report


def _file(name: str = "notes.pdf") -> SimpleNamespace:
    return SimpleNamespace(filename=name, mimetype="application/pdf", read=lambda: b"%PDF-1.7")


def _stored_file(report: SimpleNamespace, key: str, name: str = "notes.pdf") -> SimpleNamespace:
    """A file among the report's values, in the field ``key``: as an upload before the fix could leave one."""
    value = _value(key, name, number=len(report.attributes) + 1)
    value.binary_mime_type = "application/pdf"
    report.attributes.append(value)
    return value


@pytest.fixture
def session(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """The session of ``session.report``: it counts commits and rollbacks."""
    state = SimpleNamespace(report=None, commits=0, rollbacks=0)

    def commit() -> None:
        state.commits += 1

    def rollback() -> None:
        state.rollbacks += 1

    monkeypatch.setattr(
        report_item_module.db,
        "session",
        SimpleNamespace(get=lambda _cls, _id: state.report, commit=commit, rollback=rollback),
    )
    return state


# -- uploading -----------------------------------------------------------------------------------


@pytest.mark.parametrize("field_id", [CVSS_FIELD, str(CVSS_FIELD), FIELD_OF_ANOTHER_TYPE, "", "CVSS"])
def test_a_file_is_not_uploaded_into_a_field_that_holds_no_attachments(session: SimpleNamespace, field_id: object) -> None:
    session.report = report = _cvd()
    values = list(report.attributes)

    data = ReportItem.add_attachment(7, field_id, USER, _file(), "")

    # The review's case: "notes.pdf" as a CVSS vector made the record builder fail, and the
    # published record left the feed.
    assert data == {"error": "A file is attached to an attachment field of the report's type"}
    assert report.attributes == values
    assert gcve_publication.problems(report, "TEST-GNA") == []
    assert (session.commits, session.rollbacks, report.touched) == (0, 0, [])


def test_a_file_is_uploaded_into_an_attachment_field_of_the_reports_type(session: SimpleNamespace) -> None:
    session.report = report = _cvd()

    # A form sends the field's id as text.
    data = ReportItem.add_attachment(7, str(ATTACHMENT_FIELD), USER, _file(), "Meeting notes")

    stored = report.attributes[-1]
    assert (stored.value, stored.binary_mime_type, stored.binary_size, stored.binary_description) == (
        "notes.pdf",
        "application/pdf",
        8,
        "Meeting notes",
    )
    assert stored.attribute_group_item_id == ATTACHMENT_FIELD
    assert stored.binary_data == b"%PDF-1.7"
    assert (data["add"], data["user_id"], data["report_item_id"]) == (True, 5, 7)
    # As any edit of a report whose GCVE record is published: the record is noted as changed.
    assert data["gcve_record_updated"] is True
    assert (session.commits, session.rollbacks, report.touched) == (1, 0, [True])


def test_an_upload_puts_a_published_cve_record_out_of_date_as_any_edit_does(session: SimpleNamespace) -> None:
    changed: list[bool] = []
    assignment = SimpleNamespace(cve_id="CVE-2026-1234", published=True, changed=lambda: changed.append(True))
    session.report = _cvd(_value("cve", "CVE-2026-1234"), cve_assignment=assignment)

    data = ReportItem.add_attachment(7, ATTACHMENT_FIELD, USER, _file(), "")

    assert data["cve_record_out_of_date"] is True
    assert changed == [True]


# -- removing ------------------------------------------------------------------------------------


def test_a_value_that_is_no_attachment_is_not_removed(session: SimpleNamespace) -> None:
    session.report = report = _cvd()
    vector = next(attribute for attribute in report.attributes if attribute.value == CVSS_VECTOR)

    data = ReportItem.remove_attachment(7, vector.id, USER)

    assert data == {"error": "Only an attachment is removed here"}
    assert vector in report.attributes
    assert (session.commits, session.rollbacks) == (0, 0)


def test_the_reserved_cve_id_is_not_removed(session: SimpleNamespace) -> None:
    assignment = SimpleNamespace(cve_id="CVE-2026-1234", published=False)
    session.report = report = _cvd(_value("cve", "CVE-2026-1234"), cve_assignment=assignment)
    cve = next(attribute for attribute in report.attributes if attribute.value == "CVE-2026-1234")

    # The review's case: the delete endpoint took the reserved CVE ID out of its locked field.
    assert ReportItem.remove_attachment(7, cve.id, USER) == {"error": "Only an attachment is removed here"}
    assert cve in report.attributes

    # Even a file there (stored before the upload was restricted) stays while the ID is live.
    stored = _stored_file(report, "cve")
    data = ReportItem.remove_attachment(7, stored.id, USER)

    assert data == {"error": "CVE: CVE-2026-1234 is reserved for this report; reject it to free the field"}
    assert stored in report.attributes
    assert session.commits == 0


def test_an_attachment_is_removed(session: SimpleNamespace) -> None:
    session.report = report = _cvd()
    # A file in the CVSS field (stored before the upload was restricted) broke the published record.
    stored = _stored_file(report, "cvss")
    (problem,) = gcve_publication.problems(report, "TEST-GNA")
    assert problem.startswith("CVSS: 'notes.pdf' is not a CVSS vector")

    data = ReportItem.remove_attachment(7, stored.id, USER)

    assert data == {"gcve_record_updated": True, "delete": True, "user_id": 5, "report_item_id": 7, "attribute_id": stored.id}
    assert stored not in report.attributes
    assert gcve_publication.problems(report, "TEST-GNA") == []
    assert (session.commits, session.rollbacks, report.touched) == (1, 0, [True])


def test_a_removal_that_would_break_the_published_record_is_rolled_back(session: SimpleNamespace) -> None:
    session.report = report = _cvd()
    # The only description the record has is a file's name (stored before the upload was restricted).
    description = next(attribute for attribute in report.attributes if attribute.attribute_group_item.title == "Description")
    description.binary_mime_type = "application/pdf"

    data = ReportItem.remove_attachment(7, description.id, USER)

    assert data == {"error": "GCVE-65535-2026-0001 is published, and this change would make its record invalid: Description: required"}
    assert (session.commits, session.rollbacks, report.touched) == (0, 1, [])


def test_removing_an_attachment_that_is_gone_changes_nothing_and_is_no_error(session: SimpleNamespace) -> None:
    session.report = report = _cvd()
    values = list(report.attributes)

    data = ReportItem.remove_attachment(7, 4711, USER)

    assert data == {"delete": True, "user_id": 5, "report_item_id": 7, "attribute_id": 4711}
    assert report.attributes == values
    assert report.touched == []


# -- the endpoints -------------------------------------------------------------------------------


@pytest.fixture
def follow_ups(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """What an attachment endpoint does after the model answered, by name."""
    done: list[str] = []
    monkeypatch.setattr(analyze_api.auth_manager, "get_user_from_jwt", lambda: USER)
    monkeypatch.setattr(analyze_api.ReportItem, "find", classmethod(lambda _cls, _id: SimpleNamespace(report_item_type_id=3)))
    monkeypatch.setattr(analyze_api.asset_manager, "report_item_changed", lambda _report: done.append("assets"))
    monkeypatch.setattr(analyze_api.public_web_manager, "report_item_changed", lambda _id: done.append("public web"))
    monkeypatch.setattr(analyze_api.sse_manager, "report_item_updated", lambda _data: done.append("event"))
    monkeypatch.setattr(analyze_api.sse_manager, "remote_access_report_items_updated", lambda _type: done.append("remote"))
    monkeypatch.setattr(analyze_api, "_notify_public_web_nodes", lambda: done.append("gcve record"))
    return done


def _upload(field_id: str = str(ATTACHMENT_FIELD)) -> object:
    resource = analyze_api.ReportItemAddAttachment()
    form = {"attribute_group_item_id": field_id, "description": "", "file": (io.BytesIO(b"%PDF-1.7"), "notes.pdf")}
    with Flask(__name__).test_request_context("/", method="POST", data=form, content_type="multipart/form-data"):
        return type(resource).post.__wrapped__(resource, 7)


def _remove() -> object:
    resource = analyze_api.ReportItemRemoveAttachment()
    with Flask(__name__).test_request_context("/", method="DELETE"):
        return type(resource).delete.__wrapped__(resource, 7, 12)


def test_a_refused_upload_answers_400_and_tells_nobody(monkeypatch: pytest.MonkeyPatch, follow_ups: list[str]) -> None:
    refusal = {"error": "A file is attached to an attachment field of the report's type"}
    monkeypatch.setattr(analyze_api.ReportItem, "add_attachment", classmethod(lambda _cls, *_args: dict(refusal)))

    assert _upload(str(CVSS_FIELD)) == (refusal, HTTPStatus.BAD_REQUEST)
    assert follow_ups == []


def test_an_upload_into_a_published_report_resets_the_webs_serving_its_record(monkeypatch: pytest.MonkeyPatch, follow_ups: list[str]) -> None:
    stored = {"add": True, "user_id": 5, "report_item_id": 7, "attribute_id": 12, "gcve_record_updated": True}
    monkeypatch.setattr(analyze_api.ReportItem, "add_attachment", classmethod(lambda _cls, *_args: dict(stored)))

    assert _upload() == {"add": True, "user_id": 5, "report_item_id": 7, "attribute_id": 12}
    assert follow_ups == ["gcve record", "assets", "public web", "event", "remote"]


def test_a_refused_removal_answers_400_and_tells_nobody(monkeypatch: pytest.MonkeyPatch, follow_ups: list[str]) -> None:
    refusal = {"error": "Only an attachment is removed here"}
    monkeypatch.setattr(analyze_api.ReportItem, "remove_attachment", classmethod(lambda _cls, *_args: dict(refusal)))

    assert _remove() == (refusal, HTTPStatus.BAD_REQUEST)
    assert follow_ups == []


def test_a_removal_is_followed_up_as_before(monkeypatch: pytest.MonkeyPatch, follow_ups: list[str]) -> None:
    removed = {"delete": True, "user_id": 5, "report_item_id": 7, "attribute_id": 12}
    monkeypatch.setattr(analyze_api.ReportItem, "remove_attachment", classmethod(lambda _cls, *_args: dict(removed)))

    assert _remove() is None
    assert follow_ups == ["assets", "public web", "event", "remote"]
