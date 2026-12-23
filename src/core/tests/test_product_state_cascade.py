"""Reports in a product that is created straight in a FINAL state get completed.

The cascade completing a product's reports used to run only when an existing product was
updated: its state changed toward FINAL, or reports were added to an already FINAL product.
A product created in the publish dialog with its state already set to "published" skipped
both, so its reports stayed "work in progress".

A report the cascade completes is completed like any other: what the Analyze API does after a
report changed state (the assets are matched, the public webs and the clients are told) follows
here too. The cascade only wrote the state.
"""

from __future__ import annotations

import types

import pytest
from managers import asset_manager, public_web_manager
from managers.sse_manager import sse_manager
from model import product as product_module
from model.product import Product
from model.report_item import ReportItem
from model.state import StateDefinition, StateEntityTypeEnum, StateManager

PUBLISHED = 1
WORK_IN_PROGRESS = 2
COMPLETED = 3


class _FakeSession:
    """Accepts the new product without a database."""

    def add(self, _instance: object) -> None:
        """Nothing to store."""

    def commit(self) -> None:
        """Nothing to commit."""

    def rollback(self) -> None:
        """Nothing to roll back."""


@pytest.fixture
def report_updates(monkeypatch: pytest.MonkeyPatch) -> list:
    """Wire the states and report lookups; return the report updates the cascade makes."""
    from managers import db_manager  # noqa: PLC0415 - after the stub config is in place

    final_states = {StateEntityTypeEnum.PRODUCT.value: PUBLISHED, StateEntityTypeEnum.REPORT_ITEM.value: COMPLETED}
    reports = {
        3193: types.SimpleNamespace(id=3193, state_id=WORK_IN_PROGRESS, report_item_type_id=4),
        3194: types.SimpleNamespace(id=3194, state_id=COMPLETED, report_item_type_id=4),
        3195: types.SimpleNamespace(id=3195, state_id=WORK_IN_PROGRESS, report_item_type_id=4),
    }
    updates: list = []

    def update(_cls: type, report_item_id: int, data: dict, user: object) -> tuple[bool, dict]:
        """As ReportItem.update_report_item answers a change of state."""
        updates.append((report_item_id, data, user))
        changed = reports[report_item_id].state_id != data["state_id"]
        reports[report_item_id].state_id = data["state_id"]
        return changed, {"update": True, "state_id": "", "user_id": user.id, "report_item_id": report_item_id}

    monkeypatch.setattr(db_manager.db, "session", _FakeSession())
    monkeypatch.setattr(StateManager, "is_cascade_states_enabled", staticmethod(lambda _user: True))
    monkeypatch.setattr(StateManager, "is_final_state", staticmethod(lambda state_id, entity_type: final_states[entity_type] == state_id))
    final_state = classmethod(lambda _cls, entity_type: types.SimpleNamespace(id=final_states[entity_type]))
    monkeypatch.setattr(StateDefinition, "get_final_state", final_state)
    monkeypatch.setattr(ReportItem, "find", classmethod(lambda _cls, report_item_id: reports.get(report_item_id)))
    # The analyst may read both reports (test_product_report_acl.py covers one they may not).
    monkeypatch.setattr(ReportItem, "allowed_with_acl", classmethod(lambda _cls, *_args, **_kwargs: True))
    monkeypatch.setattr(ReportItem, "update_report_item", classmethod(update))
    return updates


@pytest.fixture(autouse=True)
def follow_ups(monkeypatch: pytest.MonkeyPatch) -> list:
    """What is done after a report changed, as ``(what, the report or its event)``."""
    done: list = []
    monkeypatch.setattr(asset_manager, "report_item_changed", lambda report: done.append(("assets", report.id, report.state_id)))
    monkeypatch.setattr(public_web_manager, "report_item_changed", lambda report_item_id: done.append(("public webs", report_item_id)))
    monkeypatch.setattr(sse_manager, "report_item_updated", lambda data: done.append(("clients", data["report_item_id"], data["state_id"])))
    monkeypatch.setattr(sse_manager, "remote_access_report_items_updated", lambda type_id: done.append(("remote nodes", type_id)))
    return done


# What ReportItemResource.put does after a report changed state, for report 3193.
COMPLETION_OF_3193 = [("assets", 3193, COMPLETED), ("public webs", 3193), ("clients", 3193, ""), ("remote nodes", 4)]


def _create(monkeypatch: pytest.MonkeyPatch, state_id: int) -> None:
    new_product = types.SimpleNamespace(
        state_id=state_id,
        report_items=[types.SimpleNamespace(id=3193), types.SimpleNamespace(id=3194)],
        language="en",
        submitted_translations=None,
        apply_translations=lambda _translations, _user_id: None,
        store_report_order=lambda: None,
        note_first_publication=lambda: None,
    )
    monkeypatch.setattr(product_module, "NewProductSchema", lambda: types.SimpleNamespace(load=lambda _data: new_product))
    Product.add_product({}, types.SimpleNamespace(id=1, name="Analyst"))


def test_a_product_created_published_completes_its_unfinished_reports(monkeypatch: pytest.MonkeyPatch, report_updates: list) -> None:
    _create(monkeypatch, PUBLISHED)

    assert [(report_id, data) for report_id, data, _user in report_updates] == [(3193, {"update": True, "state_id": COMPLETED})]


def test_a_product_created_in_progress_leaves_its_reports_alone(monkeypatch: pytest.MonkeyPatch, report_updates: list) -> None:
    _create(monkeypatch, WORK_IN_PROGRESS)

    assert report_updates == []


USER = types.SimpleNamespace(id=1, name="Analyst")


@pytest.mark.usefixtures("report_updates")
def test_a_report_completed_with_a_new_published_product_is_followed_up(monkeypatch: pytest.MonkeyPatch, follow_ups: list) -> None:
    _create(monkeypatch, PUBLISHED)

    # Only the report the cascade completed: 3194 was completed before, and followed up then.
    assert follow_ups == COMPLETION_OF_3193


def test_a_report_completed_by_publishing_its_product_is_followed_up(
    monkeypatch: pytest.MonkeyPatch,
    report_updates: list,
    follow_ups: list,
) -> None:
    product = types.SimpleNamespace(
        report_items=[types.SimpleNamespace(id=3193, state_id=WORK_IN_PROGRESS), types.SimpleNamespace(id=3194, state_id=COMPLETED)],
    )
    monkeypatch.setattr(Product, "find", classmethod(lambda _cls, _id: product))

    Product._auto_complete_reports_on_publish(7, PUBLISHED, USER)

    assert [(report_id, data) for report_id, data, _user in report_updates] == [(3193, {"update": True, "state_id": COMPLETED})]
    assert follow_ups == COMPLETION_OF_3193


@pytest.mark.usefixtures("report_updates")
def test_a_report_completed_by_adding_it_to_a_published_product_is_followed_up(follow_ups: list) -> None:
    Product._auto_complete_added_reports(PUBLISHED, USER, {3193, 3194})

    assert follow_ups == COMPLETION_OF_3193


def test_a_report_the_cascade_did_not_change_is_not_followed_up(
    monkeypatch: pytest.MonkeyPatch,
    report_updates: list,
    follow_ups: list,
) -> None:
    """Completed by somebody else between the check and the update: the update changes nothing."""
    monkeypatch.setattr(
        StateManager,
        "is_final_state",
        staticmethod(lambda _state_id, entity_type: entity_type == StateEntityTypeEnum.PRODUCT.value),
    )

    Product._auto_complete_added_reports(PUBLISHED, USER, {3194})

    assert [report_id for report_id, _data, _user in report_updates] == [3194]
    assert follow_ups == []


def test_a_follow_up_that_fails_does_not_stop_the_cascade(monkeypatch: pytest.MonkeyPatch, report_updates: list, follow_ups: list) -> None:
    def matching(report: types.SimpleNamespace) -> None:
        if report.id == 3193:
            message = "the assets cannot be matched"
            raise RuntimeError(message)
        follow_ups.append(("assets", report.id, report.state_id))

    monkeypatch.setattr(asset_manager, "report_item_changed", matching)

    Product._auto_complete_added_reports(PUBLISHED, USER, {3193, 3195})

    # Both reports are completed, and the one whose follow-up worked is followed up whole.
    assert sorted(report_id for report_id, _data, _user in report_updates) == [3193, 3195]
    assert follow_ups == [("assets", 3195, COMPLETED), ("public webs", 3195), ("clients", 3195, ""), ("remote nodes", 4)]
