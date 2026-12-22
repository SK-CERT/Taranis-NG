"""Downgrading below f7cb2a18ff73 brings back the profile tables that the older revisions work on."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import TYPE_CHECKING

import sqlalchemy as sa

if TYPE_CHECKING:
    from types import ModuleType

    import pytest

VERSIONS = Path(__file__).parents[1] / "migrations" / "versions"


class _Conn:
    """Records the SQL that the migration runs."""

    def __init__(self) -> None:
        self.statements: list[str] = []

    def execute(self, statement: object) -> None:
        self.statements.append(" ".join(str(statement).split()))


class _Inspector:
    """Describes a database at revision f7cb2a18ff73, unless told otherwise."""

    def __init__(self, tables: list[str], hotkey_columns: list[str]) -> None:
        self.tables = tables
        self.hotkey_columns = hotkey_columns

    def get_table_names(self) -> list[str]:
        return self.tables

    def get_columns(self, table: str) -> list[dict[str, str]]:
        assert table == "hotkey"
        return [{"name": name} for name in self.hotkey_columns]


class _Op:
    """Keeps the foreign keys, as (table, name), and the tables that the migrations create and drop."""

    def __init__(self) -> None:
        self.conn = _Conn()
        self.created: dict[tuple[str, str], str | None] = {}
        self.dropped: list[tuple[str, str]] = []
        self.dropped_tables: list[str] = []
        self.columns: list[tuple[str, str, str]] = []

    def get_bind(self) -> _Conn:
        return self.conn

    def create_table(self, name: str, *items: object) -> None:
        for item in items:
            if isinstance(item, sa.ForeignKeyConstraint):
                self.created[name, str(item.name)] = item.ondelete

    def drop_table(self, name: str) -> None:
        self.dropped_tables.append(name)

    def create_foreign_key(self, name: str, table: str, _referent: str, _local: list, _remote: list, ondelete: str | None = None) -> None:
        self.created[table, name] = ondelete

    def drop_constraint(self, name: str, table: str, type_: str) -> None:
        assert type_ == "foreignkey"
        self.dropped.append((table, name))

    def add_column(self, table: str, column: sa.Column) -> None:
        self.columns.append(("add", table, column.name))

    def drop_column(self, table: str, column: str) -> None:
        self.columns.append(("drop", table, column))

    def alter_column(self, *_args: object, **_kwargs: object) -> None:
        """Not of interest here."""


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, VERSIONS / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _downgrade(monkeypatch: pytest.MonkeyPatch, name: str, inspector: _Inspector | None = None) -> _Op:
    module = _load(name)
    op = _Op()
    monkeypatch.setattr(module, "op", op)
    if inspector is not None:
        monkeypatch.setattr(module, "inspect", lambda _conn: inspector)
    module.downgrade()
    return op


SETTINGS_USER = "f7cb2a18ff73_settings_user"
HOTKEYS = "59b25424216f_hotkeys_to_user"
CASCADE = "f52e62aa1e84_user_organization_cascade_delete"


def test_the_profile_keys_the_cascade_downgrade_replaces_exist_again(monkeypatch: pytest.MonkeyPatch) -> None:
    now = _Inspector(tables=["user", "settings_user", "user_word_list"], hotkey_columns=["id", "key", "alias", "user_id"])
    restored = _downgrade(monkeypatch, SETTINGS_USER, now).created | _downgrade(monkeypatch, HOTKEYS, now).created
    needed = {key for key in _downgrade(monkeypatch, CASCADE).dropped if "user_profile" in key[1]}

    assert restored == {
        ("user", "user_profile_id_fkey"): "SET NULL",
        ("user_profile_word_list", "user_profile_word_list_user_profile_id_fkey"): "CASCADE",
        ("user_profile_word_list", "user_profile_word_list_word_list_id_fkey"): "CASCADE",
        ("hotkey", "hotkey_user_profile_id_fkey"): "CASCADE",
    }
    assert needed == set(restored)


def test_settings_and_word_lists_are_copied_before_their_tables_go(monkeypatch: pytest.MonkeyPatch) -> None:
    now = _Inspector(tables=["user", "settings_user", "user_word_list"], hotkey_columns=[])
    op = _downgrade(monkeypatch, SETTINGS_USER, now)

    inserts = [statement for statement in op.conn.statements if statement.startswith("INSERT")]
    assert ["INTO user_profile (" in inserts[0], "INTO user_profile_word_list (" in inserts[1]] == [True, True]
    assert op.dropped_tables == ["settings_user", "user_word_list"]
    # The default settings go as well: the upgrade keeps existing rows, and would then make them global.
    assert op.conn.statements[-1].startswith("DELETE FROM settings WHERE key IN")


def test_hotkeys_follow_their_user_to_the_profile(monkeypatch: pytest.MonkeyPatch) -> None:
    op = _downgrade(monkeypatch, HOTKEYS, _Inspector(tables=[], hotkey_columns=["id", "key", "alias", "user_id"]))

    assert op.columns == [("add", "hotkey", "user_profile_id"), ("drop", "hotkey", "user_id")]
    assert op.conn.statements == ['UPDATE hotkey SET user_profile_id = "user".profile_id FROM "user" WHERE "user".id = hotkey.user_id']


def test_a_database_that_still_has_the_profiles_keeps_them(monkeypatch: pytest.MonkeyPatch) -> None:
    before = _Inspector(tables=["user", "user_profile", "user_profile_word_list"], hotkey_columns=["id", "user_profile_id"])

    assert _downgrade(monkeypatch, SETTINGS_USER, before).created == {}
    assert _downgrade(monkeypatch, HOTKEYS, before).columns == []
