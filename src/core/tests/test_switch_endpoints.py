"""The on/off switches of the lists: a report type, a product preset, an OSINT source.

Each is a PUT with ``{"enabled": true}`` or ``{"enabled": false}`` and changes nothing else. A
body that says neither used to switch the thing **on**: an empty one, or the text "false". The
handlers run through ``__wrapped__``; what they would store is recorded instead.
"""

from __future__ import annotations

from http import HTTPStatus
from types import SimpleNamespace

import pytest
from api import config as config_api
from flask import Flask

ADMIN = SimpleNamespace(id=1, username="admin", name="Admin")


@pytest.fixture
def switched(monkeypatch: pytest.MonkeyPatch) -> list:
    """What the three switches were asked to store, as ``(what, id, enabled)``."""
    made: list = []

    def report_type(_cls: type, type_id: int, *, enabled: bool) -> bool:
        made.append(("report type", type_id, enabled))
        return True

    def product_preset(_cls: type, preset_id: int, _user_name: str, *, enabled: bool) -> object:
        made.append(("product preset", preset_id, enabled))
        return SimpleNamespace(id=preset_id)

    def osint_source(source_id: str, *, enabled: bool) -> tuple[dict, HTTPStatus]:
        made.append(("OSINT source", source_id, enabled))
        return {}, HTTPStatus.OK

    monkeypatch.setattr(config_api.report_item_type.ReportItemType, "set_enabled", classmethod(report_type))
    monkeypatch.setattr(config_api.product_preset.ProductPreset, "set_enabled", classmethod(product_preset))
    monkeypatch.setattr(config_api.collectors_manager, "set_osint_source_enabled", osint_source)
    monkeypatch.setattr(config_api, "get_user_from_jwt", lambda: ADMIN)
    return made


SWITCHES = [
    (config_api.ReportItemTypeEnabledResource, "report type", 7),
    (config_api.ProductPresetEnabledResource, "product preset", 7),
    (config_api.OSINTSourceEnabledResource, "OSINT source", "source-7"),
]


def _put(resource_class: type, target: object, **request: object) -> tuple[dict, HTTPStatus]:
    resource = resource_class()
    with Flask(__name__).test_request_context("/", method="PUT", **request):
        return resource_class.put.__wrapped__.__get__(resource)(target)


@pytest.mark.parametrize(("resource_class", "what", "target"), SWITCHES)
@pytest.mark.parametrize("enabled", [True, False])
def test_a_switch_stores_what_it_is_told(switched: list, resource_class: type, what: str, target: object, enabled: bool) -> None:
    assert _put(resource_class, target, json={"enabled": enabled}) == ({}, HTTPStatus.OK)
    assert switched == [(what, target, enabled)]


@pytest.mark.parametrize(("resource_class", "_what", "target"), SWITCHES)
@pytest.mark.parametrize(
    "request_body",
    [
        {"json": {}},
        {"json": {"enabled": "false"}},
        {"json": {"enabled": "true"}},
        {"json": {"enabled": 0}},
        {"json": {"enabled": None}},
        {"json": [False]},
        {"data": "enabled=false"},
        {},
    ],
)
def test_a_body_that_says_neither_true_nor_false_switches_nothing(
    switched: list,
    resource_class: type,
    _what: str,
    target: object,
    request_body: dict,
) -> None:
    payload, status = _put(resource_class, target, **request_body)

    assert status == HTTPStatus.BAD_REQUEST
    assert payload == {"error": 'Send {"enabled": true} or {"enabled": false}'}
    assert switched == []
