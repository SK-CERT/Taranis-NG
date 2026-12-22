"""Saving a product: what the save is checked against.

Two checks looked at less than the save changes:

- A published GCVE record stays in the feed, but the check never saw the product's public web
  switch or the webs it is limited to, which were applied after it: the save took the advisory,
  and its records with it, off the web.
- A product keeps the tags it carries, but every save sends them all, and a tag switched off or
  unlinked since was refused as if it were being put on: nothing of the product could be saved.

No database: the stored product and the submitted one are stand-ins, the session is stubbed.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from types import SimpleNamespace

import pytest

for _module in sorted((Path(__file__).parents[1] / "model").glob("*.py")):
    if _module.stem != "__init__":
        importlib.import_module(f"model.{_module.stem}")

from model import product as product_module  # noqa: E402 - after every mapper is registered
from model.product import GcveRecordsHeldError, Product  # noqa: E402
from model.tag import Tag  # noqa: E402

USER = SimpleNamespace(id=5, name="Ann Analyst")
PUBLISHED = 5
GCVE_PRESET = 3
# Tag 1 is offered for products; tag 4 was switched off (or unlinked) after the product got it.
OFFERED = [{"id": 1, "system_key": None}, {"id": 2, "system_key": None}]


def _stored() -> SimpleNamespace:
    """Product 7 as it is stored: published, on every web, carrying tags 1 and 4."""
    return SimpleNamespace(
        id=7,
        title="Advisory",
        description="",
        language="en",
        links=[],
        state_id=PUBLISHED,
        product_preset_id=GCVE_PRESET,
        report_items=[SimpleNamespace(id=11)],
        translation_rows=[],
        tag_ids=[1, 4],
        public_web_enabled=True,
        public_webs=[SimpleNamespace(id=1)],
        public_web_ids=[1],
        apply_translations=lambda _translations, _user_id: None,
        note_first_publication=lambda: None,
        store_report_order=lambda: None,
    )


def _submitted(**web: object) -> SimpleNamespace:
    """What the form sends for it; ``web``: its public web settings, when the form sends them."""
    webs = [SimpleNamespace(id=web_id) for web_id in web.get("public_web_ids") or []]
    return SimpleNamespace(
        title="Advisory (updated)",
        description="",
        language="en",
        links=[],
        state_id=PUBLISHED,
        product_preset_id=GCVE_PRESET,
        report_items=[SimpleNamespace(id=11)],
        submitted_translations=None,
        public_web_enabled_given="public_web_enabled" in web,
        public_web_enabled=web.get("public_web_enabled") is not False,
        public_webs_given="public_web_ids" in web,
        public_webs=webs,
        public_web_ids=sorted(item.id for item in webs),
    )


@pytest.fixture
def save(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """Save product 7; ``save.stored`` is the stored product, ``save.checked`` what the record check was given."""
    state = SimpleNamespace(stored=_stored(), checked=[], tags=[], commits=0, refuse_records=False)

    def check(_cls: type, product: SimpleNamespace, *after: object) -> None:
        state.checked.append((product, *after))
        if state.refuse_records:
            raise GcveRecordsHeldError(["GCVE-65535-2026-0001"])

    def commit() -> None:
        state.commits += 1

    def run(product_data: dict, submitted: SimpleNamespace) -> None:
        monkeypatch.setattr(product_module, "NewProductSchema", lambda: SimpleNamespace(load=lambda _data: submitted))
        Product.update_product(7, product_data, USER)

    state.run = run
    monkeypatch.setattr(Product, "find", classmethod(lambda _cls, _id: state.stored))
    monkeypatch.setattr(product_module, "refused_report_items", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(Product, "_apply_cvd_product_rules", staticmethod(lambda _product: None))
    monkeypatch.setattr(Product, "check_gcve_records_kept", classmethod(check))
    monkeypatch.setattr(Product, "publish_gcve_records", classmethod(lambda _cls, *_args: None))
    monkeypatch.setattr(Product, "publish_cve_records", classmethod(lambda _cls, *_args: []))
    monkeypatch.setattr(Product, "_auto_complete_added_reports", classmethod(lambda _cls, *_args: None))
    monkeypatch.setattr(Product, "_auto_complete_reports_on_publish", classmethod(lambda _cls, *_args: None))
    monkeypatch.setattr(Tag, "offered", classmethod(lambda _cls, _entity_type: OFFERED))
    monkeypatch.setattr(product_module, "set_item_tags", lambda *args: state.tags.append(args))
    monkeypatch.setattr(product_module.db.session, "commit", commit)
    return state


# -- the public web switch and the published GCVE records ----------------------------------------


@pytest.mark.parametrize(
    ("web", "checked"),
    [
        ({"public_web_enabled": False}, (False, None)),
        ({"public_web_enabled": True, "public_web_ids": [2]}, (True, [2])),
        ({"public_web_ids": []}, (None, [])),
        # Left out of the edit, they stay as stored: the check is told so.
        ({}, (None, None)),
    ],
)
def test_the_record_check_sees_the_public_web_settings_the_save_makes(save: SimpleNamespace, web: dict, checked: tuple) -> None:
    submitted = _submitted(**web)

    save.run({}, submitted)

    ((product, state_id, product_preset_id, report_items, *web_after),) = save.checked
    assert (product, state_id, product_preset_id) == (save.stored, PUBLISHED, GCVE_PRESET)
    assert [item.id for item in report_items] == [11]
    assert tuple(web_after) == checked


def test_a_save_taking_a_published_record_off_the_web_stores_nothing(save: SimpleNamespace) -> None:
    save.refuse_records = True

    with pytest.raises(GcveRecordsHeldError):
        save.run({}, _submitted(public_web_enabled=False))

    assert (save.stored.public_web_enabled, save.stored.title, save.commits) == (True, "Advisory", 0)


def test_the_settings_are_stored_once_the_check_passed(save: SimpleNamespace) -> None:
    save.run({}, _submitted(public_web_enabled=False, public_web_ids=[2]))

    assert save.stored.public_web_enabled is False
    assert [web.id for web in save.stored.public_webs] == [2]
    assert save.commits == 1


# -- the tags the product carries ----------------------------------------------------------------


def test_a_product_carrying_a_switched_off_tag_is_still_saved(save: SimpleNamespace) -> None:
    """The form sends the product's tags with every save: 4 is one of them, and no longer offered."""
    save.run({"tag_ids": [1, 4]}, _submitted())

    assert save.stored.title == "Advisory (updated)"
    assert save.tags == [("product", 7, [1, 4], USER.id)]
    assert save.commits == 1


def test_the_switched_off_tag_can_be_taken_off_and_another_put_on(save: SimpleNamespace) -> None:
    save.run({"tag_ids": [2]}, _submitted())

    assert save.tags == [("product", 7, [2], USER.id)]


def test_a_tag_the_save_adds_is_still_checked(save: SimpleNamespace) -> None:
    # 9 is not offered for products, and the product does not carry it.
    with pytest.raises(ValueError, match=r"cannot be put on this item: 9$"):
        save.run({"tag_ids": [1, 4, 9]}, _submitted())

    assert (save.stored.title, save.tags, save.commits, save.checked) == ("Advisory", [], 0, [])


def test_a_save_without_tags_keeps_them(save: SimpleNamespace) -> None:
    save.run({}, _submitted())

    assert save.tags == []
    assert save.commits == 1
