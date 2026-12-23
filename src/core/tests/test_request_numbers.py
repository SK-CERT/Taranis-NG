"""Numbers a request gives as text are read without failing on what ``int`` refuses.

``str.isdigit`` was the guard before ``int``. It is also true for characters such as "²", which
``int`` refuses with a ValueError: ``GET /config/public-web-templates/preview?web_id=²`` answered 500.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from api import config as config_api
from flask import Flask


@pytest.mark.parametrize(
    ("value", "number"),
    [
        ("17", 17),
        (17, 17),
        ("0", 0),
        ("٣", 3),
        ("²", None),
        ("1²", None),
        ("9" * 5000, None),
        ("-4", None),
        (" 4", None),
        ("4.0", None),
        ("", None),
        (None, None),
    ],
)
def test_only_digits_that_make_a_number_are_one(value: object, number: int | None) -> None:
    assert config_api._whole_number(value) == number


def test_the_template_preview_ignores_ids_that_are_no_numbers(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = SimpleNamespace(args=None)

    def options(*args: object, **kwargs: object) -> dict:
        asked.args = (args, kwargs)
        return {"webs": []}

    monkeypatch.setattr(config_api.template_preview, "options", options)
    resource = config_api.PublicWebTemplatePreviewResource()
    query = {"web_id": "²", "product_preset_id": "5", "report_item_type_id": "", "public_web_ids": "1,², 3,x,4"}

    with Flask(__name__).test_request_context("/", query_string=query):
        answer = config_api.PublicWebTemplatePreviewResource.get.__wrapped__(resource)

    assert answer == {"webs": []}
    assert asked.args == ((5, None, None, [1, 3, 4]), {"builtin": None})


# ── the same guard at the other places a request names a number ────────────────────


@pytest.mark.parametrize("tags", ["²", "1,²,3", "9" * 5000, "٣"])
def test_the_tag_filter_ignores_ids_that_are_no_numbers(tags: str) -> None:
    from api import tag as tag_api  # noqa: PLC0415 - only this test needs it

    wanted = tag_api.list_filter({"tags": tags}).get("tags", [])

    assert wanted == ([1, 3] if tags == "1,²,3" else [])


@pytest.mark.parametrize("number", ["²", "9" * 5000, "٣"])
def test_the_gna_number_of_a_form_is_ascii_digits(number: str) -> None:
    from api import organization_gcve  # noqa: PLC0415 - only this test needs it

    assert organization_gcve._gna_form({"gna_id": number}) == ({}, "The GNA number is a whole number")
