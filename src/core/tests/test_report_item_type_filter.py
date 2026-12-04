"""The report list narrowed to one report type: the one picked in the Analyze sidebar.

No database: the list itself is stubbed, the test sees the filter the request turns into.
"""

from __future__ import annotations

from http import HTTPStatus
from types import SimpleNamespace

import pytest
from api import analyze as analyze_api
from flask import Flask

USER = SimpleNamespace(id=3, name="Ann Analyst")


@pytest.fixture
def listed(monkeypatch: pytest.MonkeyPatch) -> list[tuple]:
    """What ReportItem.get_json is asked for, one tuple per list request."""
    calls: list[tuple] = []
    monkeypatch.setattr(analyze_api.auth_manager, "get_user_from_jwt", lambda: USER)

    def get_json(_cls: type, group: str | None, report_filter: dict, offset: int, limit: int, user: SimpleNamespace) -> dict:
        calls.append((group, report_filter, offset, limit, user))
        return {"total_count": 0, "items": []}

    monkeypatch.setattr(analyze_api.ReportItem, "get_json", classmethod(get_json))
    return calls


def _list(query: str) -> object:
    resource = analyze_api.ReportItems()
    with Flask(__name__).test_request_context(f"/api/v1/analyze/report-items?{query}"):
        return type(resource).get.__wrapped__(resource)


def test_a_report_type_narrows_the_list(listed: list[tuple]) -> None:
    assert _list("report_item_type_id=5&sort=DATE_DESC") == {"total_count": 0, "items": []}

    [(group, report_filter, offset, limit, user)] = listed
    assert report_filter == {"report_item_type_id": 5, "sort": "DATE_DESC"}
    assert (group, offset, limit, user) == (None, 0, 50, USER)


def test_without_a_report_type_every_type_is_listed(listed: list[tuple]) -> None:
    _list("report_item_type_id=&group=remote")

    [(group, report_filter, *_rest)] = listed
    assert "report_item_type_id" not in report_filter
    assert group == "remote"


def test_a_report_type_that_is_no_number_is_refused(listed: list[tuple]) -> None:
    payload, status = _list("report_item_type_id=cvd")

    assert status == HTTPStatus.BAD_REQUEST
    assert "report_item_type_id" in payload["error"]
    assert listed == []
