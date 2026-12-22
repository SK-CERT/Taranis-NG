"""A user's own value exists for per-user settings only.

``PUT /config/user-settings/<id>`` needs no permission beyond being signed in, and it asked the
request whether the setting is global: a body saying ``"is_global": false`` stored a personal
value for any setting, and that value then won for its user wherever the setting is read with a
user. The row to change was named by the request too (``user_setting_id``), so it could be the
row of somebody else.

Which settings are per-user is the ``is_global`` column of ``settings``: false for the ones the
migrations add for users (language, theme, spellcheck, hotkeys, ...).
"""

from __future__ import annotations

import importlib
from http import HTTPStatus
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from api import config as config_api
from flask import Flask
from managers.db_manager import db
from sqlalchemy.dialects import postgresql

if TYPE_CHECKING:
    from collections.abc import Iterator

for _module in sorted((Path(__file__).parents[1] / "model").glob("*.py")):
    if _module.stem != "__init__":
        importlib.import_module(f"model.{_module.stem}")

from model import setting as setting_model  # noqa: E402 - after every mapper is registered
from model.setting import Setting, SettingUser  # noqa: E402

GLOBAL_SETTING = 4
PERSONAL_SETTING = 9
USER = SimpleNamespace(id=21, name="Ann Analyst")


@pytest.fixture
def sql() -> Iterator[None]:
    """An application context, so queries can be built and compiled; nothing connects."""
    app = Flask(__name__)
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
    db.init_app(app)
    with app.app_context():
        yield


@pytest.fixture
def stored(monkeypatch: pytest.MonkeyPatch, sql: None) -> SimpleNamespace:  # noqa: ARG001 - the queries need the context
    """The personal values of user 21 and of somebody else, what was looked up and what was added."""
    state = SimpleNamespace(
        own=[],
        foreign=SimpleNamespace(id=70, settings_id=PERSONAL_SETTING, user_id=5, value="cs", updated_at=None),
        looked_up=[],
        added=[],
        commits=0,
    )

    def all_rows(query: object) -> list:
        state.looked_up.append(str(query.statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})))
        return state.own

    def commit() -> None:
        state.commits += 1

    monkeypatch.setattr(Setting, "is_personal", classmethod(lambda _cls, setting_id: setting_id == PERSONAL_SETTING))
    monkeypatch.setattr(type(SettingUser.query), "all", all_rows)
    monkeypatch.setattr(db.session, "get", lambda _model, _id: pytest.fail("the row the request names must not be looked up"))
    monkeypatch.setattr(db.session, "add", state.added.append)
    monkeypatch.setattr(db.session, "commit", commit)
    return state


def test_a_global_setting_gets_no_personal_value_whatever_the_request_says(stored: SimpleNamespace) -> None:
    saved = SettingUser.update_value(GLOBAL_SETTING, USER.id, {"id": GLOBAL_SETTING, "value": "false", "is_global": False})

    assert saved is False
    assert (stored.added, stored.commits, stored.looked_up) == ([], 0, [])


def test_a_setting_that_does_not_exist_gets_no_personal_value(stored: SimpleNamespace) -> None:
    assert SettingUser.update_value(12345, USER.id, {"id": 12345, "value": "x", "is_global": False}) is False
    assert (stored.added, stored.commits) == ([], 0)


def test_a_per_user_setting_gets_its_first_personal_value(stored: SimpleNamespace) -> None:
    assert SettingUser.update_value(PERSONAL_SETTING, USER.id, {"id": PERSONAL_SETTING, "value": "sk", "is_global": False}) is True

    (row,) = stored.added
    assert (row.settings_id, row.user_id, row.value) == (PERSONAL_SETTING, USER.id, "sk")


def test_the_value_changed_is_the_user_s_own_not_the_row_the_request_names(stored: SimpleNamespace) -> None:
    own = SimpleNamespace(id=60, settings_id=PERSONAL_SETTING, user_id=USER.id, value="en", updated_at=None)
    stored.own.append(own)

    body = {"id": PERSONAL_SETTING, "user_setting_id": stored.foreign.id, "value": "sk", "is_global": False}
    assert SettingUser.update_value(PERSONAL_SETTING, USER.id, body) is True

    assert (own.value, stored.foreign.value) == ("sk", "cs")
    assert stored.added == []
    (query,) = stored.looked_up
    assert f"settings_user.settings_id = {PERSONAL_SETTING} AND settings_user.user_id = {USER.id}" in query


def test_the_endpoint_refuses_a_personal_value_of_a_global_setting(stored: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config_api.auth_manager, "get_user_from_jwt", lambda: USER)
    resource = config_api.UserSettingResource()

    with Flask(__name__).test_request_context("/", method="PUT", json={"id": GLOBAL_SETTING, "value": "false", "is_global": False}):
        body, status = config_api.UserSettingResource.put.__wrapped__(resource, GLOBAL_SETTING)

    assert status == HTTPStatus.BAD_REQUEST
    assert body == {"error": "Could not update user setting"}
    assert stored.added == []


@pytest.mark.usefixtures("sql")
def test_a_personal_value_stored_for_a_global_setting_no_longer_counts() -> None:
    """Such rows exist where the hole was used: the join leaves them out, so the global value is read."""
    query = Setting._get_main_query(USER, None, None, None, "CASCADE_STATES_ENABLED")
    sql_text = str(query.statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))

    join = sql_text.split("LEFT OUTER JOIN settings_user ON ", 1)[1].split(" WHERE ", 1)[0]
    assert f"settings_user.user_id = {USER.id}" in join
    assert "settings.is_global IS false" in join
    assert "coalesce(settings_user.value, settings.value)" in sql_text


@pytest.mark.usefixtures("sql")
def test_whether_a_setting_is_personal_is_read_from_the_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = {PERSONAL_SETTING: False, GLOBAL_SETTING: True}
    asked: list = []

    def scalar(query: object) -> bool | None:
        asked.append(str(query.statement.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True})))
        return answers.get(int(asked[-1].rsplit("= ", 1)[1]))

    monkeypatch.setattr(type(db.session.query(Setting.is_global)), "scalar", scalar)

    assert Setting.is_personal(PERSONAL_SETTING) is True
    assert Setting.is_personal(GLOBAL_SETTING) is False
    # No such setting.
    assert Setting.is_personal(12345) is False
    assert all(text.startswith("SELECT settings.is_global") for text in asked)


def test_a_global_setting_that_does_not_exist_is_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    session = SimpleNamespace(get=lambda _model, _id: None, commit=lambda: pytest.fail("nothing to commit"))
    monkeypatch.setattr(setting_model.db, "session", session)
    monkeypatch.setattr(config_api.auth_manager, "get_user_from_jwt", lambda: USER)
    resource = config_api.SettingResource()

    body = {"id": 12345, "value": "x", "is_global": True}
    assert Setting.update_value(12345, USER.name, body) is False
    with Flask(__name__).test_request_context("/", method="PUT", json=body):
        assert config_api.SettingResource.put.__wrapped__(resource, 12345) == ({"error": "Setting not found"}, HTTPStatus.NOT_FOUND)
