"""An attribute's constants: reached through their own attribute only, replaced in one go, paged with a cap.

- The lock on the attributes of shipped report types was judged on the attribute in the URL,
  while the constant was found by its id alone: a constant of a locked attribute could be changed
  or deleted through the URL of any other attribute.
- Replacing the constants deleted and committed the old ones before the new ones were validated.
- ``offset`` and ``limit`` went from the query string into the query as they were.
- Attributes and constants that do not exist were dereferenced.
"""

from __future__ import annotations

import importlib
from http import HTTPStatus
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from api import assets as assets_api
from api import config as config_api
from flask import Flask
from managers.db_manager import db
from marshmallow import ValidationError
from sqlalchemy.dialects import postgresql

if TYPE_CHECKING:
    from collections.abc import Iterator

for _module in sorted((Path(__file__).parents[1] / "model").glob("*.py")):
    if _module.stem != "__init__":
        importlib.import_module(f"model.{_module.stem}")

from model import attribute as attribute_model  # noqa: E402 - after every mapper is registered
from model.attribute import Attribute, AttributeEnum, AttributeNotFoundError  # noqa: E402

OPEN_ATTRIBUTE = 3
LOCKED_ATTRIBUTE = 7


def _constant(enum_id: int, attribute_id: int, value: str) -> AttributeEnum:
    constant = AttributeEnum(enum_id, 0, value, "")
    constant.attribute_id = attribute_id
    return constant


@pytest.fixture
def stored(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Two constants, one of an attribute a shipped report type uses; what was deleted and committed."""
    state = SimpleNamespace(
        rows={30: _constant(30, OPEN_ATTRIBUTE, "Low"), 40: _constant(40, LOCKED_ATTRIBUTE, "Critical")},
        deleted=[],
        commits=0,
    )

    def commit() -> None:
        state.commits += 1

    monkeypatch.setattr(db.session, "get", lambda _model, row_id: state.rows.get(row_id))
    monkeypatch.setattr(db.session, "delete", state.deleted.append)
    monkeypatch.setattr(db.session, "commit", commit)
    monkeypatch.setattr(db.session, "rollback", lambda: None)
    monkeypatch.setattr(
        Attribute,
        "shipped_type_using",
        classmethod(lambda _cls, attribute_id: "CVD Report" if attribute_id == LOCKED_ATTRIBUTE else None),
    )
    monkeypatch.setattr(config_api.log_manager, "store_data_error_activity", lambda *_args: None)
    monkeypatch.setattr(config_api, "get_user_from_jwt", lambda: None)
    return state


def _request(resource_class: type, method: str, *args: object, **request: object) -> object:
    resource = resource_class()
    with Flask(__name__).test_request_context("/", method=method.upper(), **request):
        return getattr(resource_class, method).__wrapped__.__get__(resource)(*args)


CHANGED = [{"id": 40, "index": 0, "value": "Harmless", "description": ""}]


# --- a constant belongs to one attribute ------------------------------------------------------


def test_a_constant_is_not_changed_through_another_attribute(stored: SimpleNamespace) -> None:
    with pytest.raises(AttributeNotFoundError):
        AttributeEnum.update(OPEN_ATTRIBUTE, 40, CHANGED)

    assert stored.rows[40].value == "Critical"
    assert stored.commits == 0


def test_a_constant_is_not_deleted_through_another_attribute(stored: SimpleNamespace) -> None:
    with pytest.raises(AttributeNotFoundError):
        AttributeEnum.delete(OPEN_ATTRIBUTE, 40)

    assert stored.deleted == []
    assert stored.commits == 0


def test_a_constant_is_changed_and_deleted_through_its_own_attribute(stored: SimpleNamespace) -> None:
    AttributeEnum.update(OPEN_ATTRIBUTE, 30, [{"id": 30, "index": 0, "value": "Lower", "description": ""}])
    assert stored.rows[30].value == "Lower"

    AttributeEnum.delete(OPEN_ATTRIBUTE, 30)
    assert stored.deleted == [stored.rows[30]]


@pytest.mark.parametrize("method", ["put", "delete"])
def test_the_lock_of_a_shipped_attribute_holds_through_the_url_of_another_one(stored: SimpleNamespace, method: str) -> None:
    """The request names an attribute that is not locked, and a constant of one that is."""
    body, status = _request(config_api.AttributeEnumResource, method, OPEN_ATTRIBUTE, 40, json=CHANGED)

    assert status == HTTPStatus.NOT_FOUND
    assert body == {"error": "Attribute constant not found"}
    assert stored.rows[40].value == "Critical"
    assert (stored.deleted, stored.commits) == ([], 0)


@pytest.mark.parametrize("method", ["put", "delete"])
def test_the_constant_of_a_shipped_attribute_stays_locked_through_its_own_url(stored: SimpleNamespace, method: str) -> None:
    body, status = _request(config_api.AttributeEnumResource, method, LOCKED_ATTRIBUTE, 40, json=CHANGED)

    assert status == HTTPStatus.CONFLICT
    assert "ships with Taranis" in body["error"]
    assert stored.rows[40].value == "Critical"
    assert (stored.deleted, stored.commits) == ([], 0)


@pytest.mark.parametrize("method", ["put", "delete"])
def test_a_constant_that_does_not_exist_is_not_found(stored: SimpleNamespace, method: str) -> None:
    _body, status = _request(config_api.AttributeEnumResource, method, OPEN_ATTRIBUTE, 99, json=CHANGED)

    assert status == HTTPStatus.NOT_FOUND
    assert (stored.deleted, stored.commits) == ([], 0)


def test_the_endpoints_still_change_and_delete_an_own_constant(stored: SimpleNamespace) -> None:
    own = [{"id": 30, "index": 0, "value": "Lower", "description": ""}]

    assert _request(config_api.AttributeEnumResource, "put", OPEN_ATTRIBUTE, 30, json=own) is None
    assert stored.rows[30].value == "Lower"
    assert _request(config_api.AttributeEnumResource, "delete", OPEN_ATTRIBUTE, 30) is None
    assert stored.deleted == [stored.rows[30]]


# --- attributes that do not exist --------------------------------------------------------------

ATTRIBUTE = {
    "id": 99,
    "name": "Impact",
    "description": "",
    "type": "ENUM",
    "default_value": "",
    "validator": "NONE",
    "validator_parameter": "",
}


@pytest.mark.usefixtures("stored")
def test_an_attribute_that_does_not_exist_is_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Attribute, "report_types_using", classmethod(lambda _cls, _id: []))

    assert _request(config_api.AttributeResource, "put", 99, json=ATTRIBUTE) == ({"error": "Attribute not found"}, HTTPStatus.NOT_FOUND)
    assert _request(config_api.AttributeResource, "delete", 99) == ({"error": "Attribute not found"}, HTTPStatus.NOT_FOUND)


def test_a_dictionary_is_not_loaded_without_its_attribute(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    dictionary = tmp_path / "cwe.xml"
    dictionary.write_text("<Weakness_Catalog/>", encoding="utf-8")
    monkeypatch.setenv("CWE_UPDATE_FILE", str(dictionary))
    monkeypatch.setattr(Attribute, "find_by_type", classmethod(lambda _cls, _type: None))

    body, status = _request(config_api.DictionariesReloadResource, "get", "cwe")

    assert status == HTTPStatus.NOT_FOUND
    assert body == {"error": "There is no CWE attribute to load the dictionary into"}


@pytest.mark.parametrize("resource_class", [assets_api.GetAttributeCPE, assets_api.AttributeCPEEnums])
def test_my_assets_answers_not_found_without_a_cpe_attribute(monkeypatch: pytest.MonkeyPatch, resource_class: type) -> None:
    monkeypatch.setattr(Attribute, "find_by_type", classmethod(lambda _cls, _type: None))

    assert _request(resource_class, "get") == ({"error": "There is no CPE attribute"}, HTTPStatus.NOT_FOUND)


def test_my_assets_still_finds_the_cpe_attribute(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list = []
    monkeypatch.setattr(Attribute, "find_by_type", classmethod(lambda _cls, _type: SimpleNamespace(id=12)))
    monkeypatch.setattr(
        AttributeEnum,
        "get_for_attribute_json",
        classmethod(lambda _cls, *args: asked.append(args) or {"total_count": 0, "items": []}),
    )

    assert _request(assets_api.GetAttributeCPE, "get") == 12
    assert _request(assets_api.AttributeCPEEnums, "get", query_string={"search": "nginx", "limit": "30"}) == {"total_count": 0, "items": []}
    assert asked == [(12, "nginx", 0, "30")]


# --- replacing the constants -------------------------------------------------------------------


@pytest.fixture
def sql() -> Iterator[None]:
    """An application context, so queries can be built and compiled; nothing connects."""
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
    db.init_app(app)
    with app.app_context():
        yield


@pytest.fixture
def replaced(monkeypatch: pytest.MonkeyPatch, sql: None) -> list:  # noqa: ARG001 - the queries need the context
    """What a replacement of an attribute's constants did, in order."""
    done: list = []
    monkeypatch.setattr(type(AttributeEnum.query), "delete", lambda _query: done.append("delete"))
    monkeypatch.setattr(type(AttributeEnum.query), "first", lambda _query: None)
    monkeypatch.setattr(db.session, "add", lambda constant: done.append(f"add {constant.value}"))
    monkeypatch.setattr(db.session, "commit", lambda: done.append("commit"))
    # The old way out: it commits the deletion on its own.
    monkeypatch.setattr(AttributeEnum, "delete_for_attribute", classmethod(lambda _cls, _id: done.append("delete and commit")))
    return done


@pytest.mark.parametrize(
    "items",
    [
        [{"value": "High", "description": ""}, {"value": 5, "description": ""}],
        [{"value": "High", "description": "", "translations": {"not a language": {"value": "x"}}}],
        [{"value": "High"}],
    ],
)
def test_constants_that_do_not_validate_leave_the_old_ones_alone(replaced: list, items: list) -> None:
    with pytest.raises((ValidationError, ValueError, TypeError)):
        AttributeEnum.add(OPEN_ATTRIBUTE, {"delete_existing": True, "items": items})

    assert replaced == []


def test_the_old_constants_go_in_the_transaction_that_stores_the_new_ones(replaced: list) -> None:
    items = [{"value": "High", "description": ""}, {"value": "Low", "description": ""}]

    AttributeEnum.add(OPEN_ATTRIBUTE, {"delete_existing": True, "items": items})

    assert replaced == ["delete", "add High", "add Low", "commit"]


# --- paging ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "number"),
    [("25", 25), (25, 25), ("0", 0), (None, 10), ("", 10), ("abc", 10), ("-1", 10), ("²", 10), ("1e3", 10), ("9" * 5000, 10)],
)
def test_a_paging_argument_is_a_number_that_is_not_negative(value: object, number: int) -> None:
    assert attribute_model._paging_number(value, 10) == number


def _page(monkeypatch: pytest.MonkeyPatch, offset: object, limit: object) -> str:
    queries: list = []
    monkeypatch.setattr(type(AttributeEnum.query), "all", lambda query: queries.append(query) or [])
    monkeypatch.setattr(type(AttributeEnum.query), "count", lambda _query: 0)

    assert AttributeEnum.get_for_attribute_json(OPEN_ATTRIBUTE, None, offset, limit) == {"total_count": 0, "items": []}

    return str(queries[0].statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))


@pytest.mark.usefixtures("sql")
@pytest.mark.parametrize(
    ("offset", "limit", "page"),
    [
        ("50", "25", "LIMIT 25 OFFSET 50"),
        # The whole CPE dictionary in one answer.
        ("0", "100000000", "LIMIT 500 OFFSET 0"),
        # These failed when the query was built, or in the database.
        ("abc", "-1", "LIMIT 10 OFFSET 0"),
        ("²", "²", "LIMIT 10 OFFSET 0"),
        ("99999999999999999999999", "20", "LIMIT 20 OFFSET 2147483647"),
    ],
)
def test_a_page_of_constants_is_capped(monkeypatch: pytest.MonkeyPatch, offset: str, limit: str, page: str) -> None:
    assert _page(monkeypatch, offset, limit).endswith(page)
