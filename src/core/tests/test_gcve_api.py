"""The GCVE endpoints: what a search may tell the instance, what a bad body is answered with, how long a tab may hang.

- A search is resolved elsewhere only after the list found nothing under the text, and only by
  ``resolve.search_keys`` (feed switched on, identifier of a known advisory family).
- A request body that is no object, and numbers no integer can hold, are answered with 400, not 500.
- The detail and its tabs ask the instance through a client that does not retry while somebody waits.
"""

from __future__ import annotations

from http import HTTPStatus
from types import SimpleNamespace

import pytest
from api import gcve as gcve_api
from flask import Flask
from managers.gcve import resolve
from model.gcve import GcveVulnerability

APP = Flask(__name__)
USER = SimpleNamespace(id=7)
ENABLED = SimpleNamespace(enabled=True, web_url="https://db.example.org/vuln/", api_key=None, cache_ttl_hours=24)
DISABLED = SimpleNamespace(enabled=False, web_url="https://db.example.org/vuln/", api_key=None, cache_ttl_hours=24)


@pytest.fixture
def listing(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """The list endpoint with a stand-in list: ``found`` says how many match the text itself."""
    state = SimpleNamespace(found=0, queries=[], resolved=[], settings=ENABLED)

    def get_list_json(_cls: type, filters: dict, offset: int, limit: int, user: object, web_url: str | None) -> dict:
        state.queries.append({"search": filters["search"], "search_keys": filters.get("search_keys"), "page": (offset, limit, user, web_url)})
        total = len(filters["search_keys"]) if filters.get("search_keys") else state.found
        return {"total_count": total, "items": [{"id": number} for number in range(total)]}

    def keys_for(identifier: str, _settings: object) -> list[str]:
        state.resolved.append(identifier)
        return ["cve-2026-111497", "cve-2026-48751"]

    monkeypatch.setattr(GcveVulnerability, "get_list_json", classmethod(get_list_json))
    monkeypatch.setattr(resolve, "keys_for", keys_for)
    monkeypatch.setattr(gcve_api, "_settings", lambda: state.settings)
    monkeypatch.setattr(gcve_api.auth_manager, "get_user_from_jwt", lambda: USER)
    return state


def _list(query: str) -> dict:
    with APP.test_request_context("/api/v1/gcve/vulnerabilities?" + query):
        return gcve_api.GcveVulnerabilities.get.__wrapped__(gcve_api.GcveVulnerabilities())


def test_a_search_the_list_answers_itself_is_told_to_nobody(listing: SimpleNamespace) -> None:
    listing.found = 3
    result = _list("search=RHSA-2026:10757&offset=50&limit=25")
    assert result["total_count"] == 3
    assert listing.resolved == []
    assert listing.queries == [{"search": "RHSA-2026:10757", "search_keys": None, "page": (50, 25, USER, ENABLED.web_url)}]


def test_an_identifier_the_list_does_not_find_is_resolved_and_searched_again(listing: SimpleNamespace) -> None:
    result = _list("search=RHSA-2026:10757&limit=25")
    assert listing.resolved == ["RHSA-2026:10757"]
    assert [query["search_keys"] for query in listing.queries] == [None, ["cve-2026-111497", "cve-2026-48751"]]
    assert listing.queries[0]["page"] == listing.queries[1]["page"]
    assert result["total_count"] == 2


@pytest.mark.parametrize(
    "text",
    ["fw-01.corp.example", "INC-2026-0042", "windows-10", "log4j-2.17.1", "CVE-2026-111497", "buffer overflow", ""],
)
def test_a_search_that_is_no_known_identifier_is_never_resolved(listing: SimpleNamespace, text: str) -> None:
    assert _list("search=" + text)["total_count"] == 0
    assert listing.resolved == []
    assert len(listing.queries) == 1


@pytest.mark.parametrize("settings", [DISABLED, None])
def test_nothing_is_resolved_while_the_feed_is_off(listing: SimpleNamespace, settings: object) -> None:
    listing.settings = settings  # switched off or gone, the stored vulnerabilities are still listed
    assert _list("search=RHSA-2026:10757")["total_count"] == 0
    assert listing.resolved == []
    assert len(listing.queries) == 1


# --- bodies that are not what they should be ----------------------------------------------


@pytest.fixture
def marking(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """The endpoints that change something, without a database."""
    item = GcveVulnerability("CVE-2026-0001")
    session = SimpleNamespace(commits=0, rollbacks=0)
    session.commit = lambda: setattr(session, "commits", session.commits + 1)
    session.rollback = lambda: setattr(session, "rollbacks", session.rollbacks + 1)
    grouped: list[tuple] = []
    monkeypatch.setattr(gcve_api, "_item_or_404", lambda _id: (item, None))
    monkeypatch.setattr(gcve_api, "_settings", lambda: ENABLED)
    monkeypatch.setattr(gcve_api, "db", SimpleNamespace(session=session))
    monkeypatch.setattr(gcve_api, "sse_manager", SimpleNamespace(gcve_items_updated=lambda: None))
    monkeypatch.setattr(gcve_api.auth_manager, "get_user_from_jwt", lambda: USER)
    monkeypatch.setattr(GcveVulnerability, "cards", classmethod(lambda _cls, items, _user, _url: [{"read": items[0].read}]))
    monkeypatch.setattr(
        GcveVulnerability,
        "group_action",
        classmethod(lambda _cls, action, ids, user_id: grouped.append((action, ids, user_id)) or len(ids)),
    )
    return SimpleNamespace(item=item, session=session, grouped=grouped)


def _put(resource: type, body: str, *args: object) -> tuple[dict, int]:
    with APP.test_request_context("/", method="PUT", data=body, content_type="application/json"):
        return resource.put.__wrapped__(resource(), *args)


@pytest.mark.parametrize("body", ["[1]", '["read"]', '"read"', "5", "true"])
def test_a_mark_that_is_no_object_is_refused(marking: SimpleNamespace, body: str) -> None:
    answer, status = _put(gcve_api.GcveVulnerabilityResource, body, 1)
    assert status == HTTPStatus.BAD_REQUEST
    assert answer == {"error": gcve_api.NOT_AN_OBJECT}
    assert marking.session.commits == 0


@pytest.mark.parametrize(
    "body",
    ['{"vote": 1e999}', '{"vote": Infinity}', '{"vote": NaN}', '{"vote": "up"}', '{"vote": [1]}', '{"vote": null}'],
)
def test_a_vote_that_is_no_number_is_refused(marking: SimpleNamespace, body: str) -> None:
    _answer, status = _put(gcve_api.GcveVulnerabilityResource, body, 1)
    assert status == HTTPStatus.BAD_REQUEST
    assert (marking.session.commits, marking.session.rollbacks) == (0, 1)


def test_a_mark_is_still_set(marking: SimpleNamespace) -> None:
    answer, status = _put(gcve_api.GcveVulnerabilityResource, '{"read": true}', 1)
    assert (status, answer) == (HTTPStatus.OK, {"read": True})
    assert marking.session.commits == 1


@pytest.mark.parametrize("body", ["[1, 2]", '"READ"', "5"])
def test_a_group_action_that_is_no_object_is_refused(marking: SimpleNamespace, body: str) -> None:
    answer, status = _put(gcve_api.GcveGroupAction, body)
    assert status == HTTPStatus.BAD_REQUEST
    assert answer == {"error": gcve_api.NOT_AN_OBJECT}
    assert marking.grouped == []


@pytest.mark.parametrize(
    "body",
    [
        '{"action": "READ", "ids": [1e999]}',
        '{"action": "READ", "ids": [Infinity]}',
        '{"action": "READ", "ids": ["x"]}',
        '{"action": "READ", "ids": 5}',
    ],
)
def test_group_action_ids_that_are_no_numbers_are_refused(marking: SimpleNamespace, body: str) -> None:
    _answer, status = _put(gcve_api.GcveGroupAction, body)
    assert status == HTTPStatus.BAD_REQUEST
    assert marking.grouped == []


def test_a_group_action_is_still_applied(marking: SimpleNamespace) -> None:
    answer, status = _put(gcve_api.GcveGroupAction, '{"action": "READ", "ids": [3, "4"]}')
    assert (status, answer) == (HTTPStatus.OK, {"changed": 2})
    assert marking.grouped == [("READ", [3, 4], USER.id)]


# --- while somebody waits -----------------------------------------------------------------


def test_the_detail_and_its_tabs_ask_the_instance_without_retrying(marking: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    clients: list[dict] = []

    def client_for(_settings: object, **kwargs: object) -> str:
        clients.append(kwargs)
        return "client"

    monkeypatch.setattr(gcve_api, "client_for", client_for)
    monkeypatch.setattr(gcve_api.gcve_detail, "vulnerability_detail", lambda _item, _settings, client: {"asked": client})
    monkeypatch.setattr(gcve_api.gcve_detail, "timeline", lambda _item, _settings, client: {"asked": client})
    with APP.test_request_context("/"):
        detail = gcve_api.GcveVulnerabilityResource.get.__wrapped__(gcve_api.GcveVulnerabilityResource(), 1)
        timeline = gcve_api.GcveVulnerabilityPart.get.__wrapped__(gcve_api.GcveVulnerabilityPart(), 1, "timeline")
    assert detail["detail"] == {"asked": "client"}
    assert timeline == {"asked": "client"}
    assert clients == [{"interactive": True}, {"interactive": True}]
    assert marking.item.canonical_id == "CVE-2026-0001"
