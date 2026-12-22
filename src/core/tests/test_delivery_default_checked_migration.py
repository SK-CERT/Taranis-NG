"""The delivery default migration adds the column, ticks existing channel deliveries and is the head."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType

VERSIONS = Path(__file__).parents[1] / "migrations" / "versions"
MIGRATION = VERSIONS / "c4d7e2a9b8f1_delivery_default_checked.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("delivery_default_checked_migration", MIGRATION)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Op:
    """Records what the migration asks alembic to do."""

    def __init__(self) -> None:
        self.calls: list = []

    def add_column(self, table: str, column: object) -> None:
        self.calls.append(("add_column", table, column))

    def alter_column(self, table: str, column: str, **kwargs: object) -> None:
        self.calls.append(("alter_column", table, column, kwargs))

    def drop_column(self, table: str, column: str) -> None:
        self.calls.append(("drop_column", table, column))

    def execute(self, statement: object) -> None:
        self.calls.append(("execute", str(statement)))


@pytest.fixture
def migration(monkeypatch: pytest.MonkeyPatch) -> tuple[ModuleType, _Op]:
    module = _load()
    op = _Op()
    monkeypatch.setattr(module, "op", op)
    return module, op


def test_the_column_is_the_one_the_model_declares(migration: tuple[ModuleType, _Op], monkeypatch: pytest.MonkeyPatch) -> None:
    from model.product_preset import ProductPresetDelivery  # noqa: PLC0415 - after the stub config is in place

    module, op = migration
    monkeypatch.setattr(module, "_columns", set)
    module.upgrade()

    (_add, table, column), _backfill, _clear = op.calls
    declared = ProductPresetDelivery.__table__.c.default_checked
    assert (table, column.name) == ("product_preset_delivery", "default_checked")
    assert column.nullable is declared.nullable
    assert type(column.type) is type(declared.type)


def test_a_column_create_all_made_is_left_alone(migration: tuple[ModuleType, _Op], monkeypatch: pytest.MonkeyPatch) -> None:
    # A fresh database has it from create_all() before the migration runs.
    module, op = migration
    monkeypatch.setattr(module, "_columns", lambda: {"default_checked"})
    module.upgrade()

    assert op.calls == []


def test_downgrade_drops_the_column(migration: tuple[ModuleType, _Op], monkeypatch: pytest.MonkeyPatch) -> None:
    module, op = migration
    monkeypatch.setattr(module, "_columns", lambda: {"default_checked"})
    module.downgrade()

    assert op.calls == [("drop_column", "product_preset_delivery", "default_checked")]


def test_downgrade_without_the_column_does_nothing(migration: tuple[ModuleType, _Op], monkeypatch: pytest.MonkeyPatch) -> None:
    module, op = migration
    monkeypatch.setattr(module, "_columns", set)
    module.downgrade()

    assert op.calls == []
