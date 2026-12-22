"""The celebration settings migration seeds both switches, off for the application and on for the user.

Like the other migration tests, these need no database: alembic's ``op`` is replaced by a recorder.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType

VERSIONS = Path(__file__).parents[1] / "migrations" / "versions"
MIGRATION = VERSIONS / "e1a5c9d3f7b2_celebration_settings.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("celebration_settings_migration", MIGRATION)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Op:
    """Records what the migration asks alembic to do."""

    def __init__(self) -> None:
        self.inserted: list[dict] = []
        self.executed: list[tuple[str, dict]] = []

    def bulk_insert(self, _table: object, rows: list[dict]) -> None:
        self.inserted.extend(rows)

    def execute(self, statement: object) -> None:
        self.executed.append((str(statement), dict(statement.compile().params)))


@pytest.fixture
def migration(monkeypatch: pytest.MonkeyPatch) -> tuple[ModuleType, _Op]:
    module = _load()
    op = _Op()
    monkeypatch.setattr(module, "op", op)
    return module, op


def test_the_migration_extends_the_delivery_default_head() -> None:
    module = _load()
    assert (module.revision, module.down_revision) == ("e1a5c9d3f7b2", "c4d7e2a9b8f1")
    revises = re.compile(r'^down_revision = "c4d7e2a9b8f1"$', re.MULTILINE)
    children = [path.name for path in VERSIONS.glob("*.py") if revises.search(path.read_text(encoding="utf-8"))]
    assert children == [MIGRATION.name]


def test_the_application_starts_without_celebrations_and_a_user_with_them(
    migration: tuple[ModuleType, _Op],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module, op = migration
    monkeypatch.setattr(module, "_existing_keys", set)
    module.upgrade()

    rows = {row["key"]: row for row in op.inserted}
    assert set(rows) == {"CELEBRATIONS_ENABLED", "CELEBRATIONS"}

    application = rows["CELEBRATIONS_ENABLED"]
    assert (application["type"], application["value"], application["default_val"], application["is_global"]) == ("B", "false", "false", True)

    user = rows["CELEBRATIONS"]
    assert (user["type"], user["value"], user["default_val"], user["is_global"]) == ("B", "true", "true", False)

    # NOT NULL columns of the settings table the model does not default.
    for row in rows.values():
        assert row["description"]
        assert row["options"] == ""
        assert len(row["key"]) <= 40  # settings.key is VARCHAR(40)


def test_a_setting_the_database_has_is_left_alone(migration: tuple[ModuleType, _Op], monkeypatch: pytest.MonkeyPatch) -> None:
    module, op = migration
    monkeypatch.setattr(module, "_existing_keys", lambda: {"CELEBRATIONS_ENABLED"})
    module.upgrade()
    assert [row["key"] for row in op.inserted] == ["CELEBRATIONS"]


def test_nothing_is_inserted_when_both_are_there(migration: tuple[ModuleType, _Op], monkeypatch: pytest.MonkeyPatch) -> None:
    module, op = migration
    monkeypatch.setattr(module, "_existing_keys", lambda: {"CELEBRATIONS_ENABLED", "CELEBRATIONS"})
    module.upgrade()
    assert op.inserted == []


def test_the_downgrade_removes_what_users_chose_before_the_settings(migration: tuple[ModuleType, _Op]) -> None:
    # A settings_user table made from the model (db.create_all) references settings without a
    # cascade: there, deleting the setting first fails as soon as one user has switched theirs.
    module, op = migration
    module.downgrade()

    statements = [statement for statement, _params in op.executed]
    assert statements[0].startswith("DELETE FROM settings_user")
    assert op.executed[0][1] == {"key": "CELEBRATIONS"}
    assert all(statement.startswith("DELETE FROM settings WHERE") for statement in statements[1:])
    assert {params["key"] for _statement, params in op.executed[1:]} == {"CELEBRATIONS_ENABLED", "CELEBRATIONS"}
