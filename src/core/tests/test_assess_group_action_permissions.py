"""The DELETE group action of Assess needs ASSESS_DELETE.

``PUT /assess/news-item-aggregates-group-action`` stood behind ASSESS_UPDATE for every action, so
``{"action": "DELETE"}`` deleted news items for a user the two delete endpoints refuse. The GUI
hides the action from such a user; the API did not.

The handler runs behind the real ``auth_required``, with the account and the model stubbed.
"""

from __future__ import annotations

from http import HTTPStatus
from types import SimpleNamespace

import pytest
from api import assess
from flask import Flask
from managers import auth_manager
from model.news_item import NewsItemAggregate

APP = Flask(__name__)
ITEMS = [{"type": "AGGREGATE", "id": 3}]
UNAUTHORIZED = ({"error": "not authorized"}, HTTPStatus.UNAUTHORIZED)


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict]]:
    """What reached the model."""
    reached: list[tuple[str, dict]] = []
    monkeypatch.setattr(
        NewsItemAggregate,
        "group_action_delete",
        classmethod(lambda _cls, data, _user: reached.append(("delete", data)) or ("", HTTPStatus.OK)),
    )
    monkeypatch.setattr(
        NewsItemAggregate,
        "group_action",
        classmethod(lambda _cls, data, _user: reached.append(("action", data)) or ("success", set(), HTTPStatus.OK)),
    )
    monkeypatch.setattr(assess.sse_manager, "news_items_updated", lambda: None)
    for name in ("store_user_activity", "store_user_auth_error_activity", "store_auth_error_activity"):
        monkeypatch.setattr(auth_manager.log_manager, name, lambda *_args, **_kwargs: None)
    return reached


def _sign_in(monkeypatch: pytest.MonkeyPatch, *permissions: str) -> None:
    """A JWT request of an account holding ``permissions`` through a role."""
    role = SimpleNamespace(permissions=[SimpleNamespace(id=permission) for permission in permissions])
    account = SimpleNamespace(id=7, username="alice", permissions=[], roles=[role])
    monkeypatch.setattr(auth_manager, "uses_api_key", lambda: False)
    monkeypatch.setattr(auth_manager, "get_user_from_jwt_token", lambda: account)


def _sign_in_with_key(monkeypatch: pytest.MonkeyPatch, owner: tuple[str, ...], key: tuple[str, ...]) -> None:
    """An API key request: the owner holds ``owner``, the key may use ``key`` of it."""
    account = SimpleNamespace(id=7, username="alice", permissions=[SimpleNamespace(id=permission) for permission in owner], roles=[])
    record = SimpleNamespace(name="ci", effective_permissions=lambda held: set(held) & set(key))
    monkeypatch.setattr(auth_manager, "uses_api_key", lambda: True)
    monkeypatch.setattr(auth_manager, "get_user_from_api_key", lambda: account)
    monkeypatch.setattr(auth_manager, "get_api_key_record", lambda: record)


def _put(action: object) -> tuple:
    with APP.test_request_context("/", method="PUT", json={"action": action, "items": ITEMS}):
        return assess.GroupAction().put()


def test_delete_is_refused_with_assess_update_alone(monkeypatch: pytest.MonkeyPatch, calls: list) -> None:
    _sign_in(monkeypatch, "ASSESS_ACCESS", "ASSESS_UPDATE")

    assert _put("DELETE") == UNAUTHORIZED
    assert calls == []


def test_delete_works_with_assess_delete(monkeypatch: pytest.MonkeyPatch, calls: list) -> None:
    # As the two delete endpoints: ASSESS_DELETE is enough, ASSESS_UPDATE is not asked for.
    _sign_in(monkeypatch, "ASSESS_ACCESS", "ASSESS_DELETE")

    assert _put("DELETE") == ("", HTTPStatus.OK)
    assert calls == [("delete", {"action": "DELETE", "items": ITEMS})]


@pytest.mark.parametrize("action", ["READ", "IMPORTANT", "LIKE", "DISLIKE", "GROUP", "UNGROUP", "delete", None, 5])
def test_the_other_actions_keep_assess_update(monkeypatch: pytest.MonkeyPatch, calls: list, action: object) -> None:
    _sign_in(monkeypatch, "ASSESS_ACCESS", "ASSESS_UPDATE")

    assert _put(action) == ("success", HTTPStatus.OK)
    assert calls == [("action", {"action": action, "items": ITEMS})]


@pytest.mark.parametrize("action", ["READ", "GROUP", "UNGROUP", "delete", None])
def test_the_other_actions_are_refused_with_assess_delete_alone(monkeypatch: pytest.MonkeyPatch, calls: list, action: object) -> None:
    _sign_in(monkeypatch, "ASSESS_ACCESS", "ASSESS_DELETE")

    assert _put(action) == UNAUTHORIZED
    assert calls == []


@pytest.mark.parametrize("action", ["DELETE", "READ"])
def test_neither_permission_gets_nowhere(monkeypatch: pytest.MonkeyPatch, calls: list, action: str) -> None:
    _sign_in(monkeypatch, "ASSESS_ACCESS", "ASSESS_CREATE")

    assert _put(action) == UNAUTHORIZED
    assert calls == []


def test_an_api_key_deletes_only_with_assess_delete_of_its_own(monkeypatch: pytest.MonkeyPatch, calls: list) -> None:
    # The owner may delete; the key was given ASSESS_UPDATE only.
    _sign_in_with_key(monkeypatch, owner=("ASSESS_UPDATE", "ASSESS_DELETE"), key=("ASSESS_UPDATE",))

    assert _put("DELETE") == UNAUTHORIZED
    assert _put("READ") == ("success", HTTPStatus.OK)
    assert calls == [("action", {"action": "READ", "items": ITEMS})]


def test_the_delete_endpoints_and_the_group_action_ask_for_the_same_permission() -> None:
    def required(method: object) -> object:
        """The permissions the auth decorator closed over for this method."""
        return next(cell.cell_contents for cell in method.__closure__ if isinstance(cell.cell_contents, (str, list)))

    assert required(assess.NewsItemResource.delete) == "ASSESS_DELETE"
    assert required(assess.NewsItemAggregateResource.delete) == "ASSESS_DELETE"
    assert required(assess.GroupAction.put) == ["ASSESS_UPDATE", "ASSESS_DELETE"]
