"""Saving a node that refuses to be asked answers with the failure.

Before a collectors, presenters, publishers or bots node is stored, core asks it what it offers.
When the node answers anything but 200 - a wrong key, an error behind its proxy - nothing is
stored and the manager returns the node's status. The create endpoints pass that status on; the
update endpoints dropped it and answered 200, so the dialog closed as if the change were saved.
"""

from __future__ import annotations

from http import HTTPStatus
from types import SimpleNamespace

import pytest
from api import config as config_api
from flask import Flask
from managers import bots_manager, collectors_manager, presenters_manager, publishers_manager

NODE = {"id": "node-1", "name": "Node", "description": "", "api_url": "https://node.example.org", "api_key": "node-key"}

ENDPOINTS = [
    (config_api.CollectorsNodeResource, config_api.collectors_manager, "update_collectors_node"),
    (config_api.PresentersNodeResource, config_api.presenters_manager, "update_presenters_node"),
    (config_api.PublishersNodeResource, config_api.publishers_manager, "update_publishers_node"),
    (config_api.BotsNodeResource, config_api.bots_manager, "update_bots_node"),
]


def _put(resource_class: type) -> object:
    resource = resource_class()
    with Flask(__name__).test_request_context("/", method="PUT", json=NODE):
        return resource_class.put.__wrapped__.__get__(resource)("node-1")


@pytest.mark.parametrize(("resource_class", "manager", "update"), ENDPOINTS)
@pytest.mark.parametrize(
    ("node_status", "answer"),
    [
        (HTTPStatus.UNAUTHORIZED, HTTPStatus.UNAUTHORIZED),
        (HTTPStatus.FORBIDDEN, HTTPStatus.FORBIDDEN),
        (HTTPStatus.SERVICE_UNAVAILABLE, HTTPStatus.SERVICE_UNAVAILABLE),
        # Not an error status, and still not the 200 the node is saved for.
        (HTTPStatus.NO_CONTENT, HTTPStatus.BAD_GATEWAY),
    ],
)
def test_an_update_the_node_refused_answers_with_the_failure(
    monkeypatch: pytest.MonkeyPatch,
    resource_class: type,
    manager: object,
    update: str,
    node_status: HTTPStatus,
    answer: HTTPStatus,
) -> None:
    monkeypatch.setattr(manager, update, lambda _node_id, _data: node_status)

    body, status = _put(resource_class)

    assert status == answer
    assert body == {"error": f"The node answered HTTP {int(node_status)}, the change was not saved"}


@pytest.mark.parametrize(("resource_class", "manager", "update"), ENDPOINTS)
def test_an_update_the_node_accepted_answers_as_before(
    monkeypatch: pytest.MonkeyPatch,
    resource_class: type,
    manager: object,
    update: str,
) -> None:
    monkeypatch.setattr(manager, update, lambda _node_id, _data: HTTPStatus.OK)

    assert _put(resource_class) is None


MANAGERS = [
    (collectors_manager, "update_collectors_node", "CollectorsApi", "get_collectors_info", "CollectorsNode"),
    (presenters_manager, "update_presenters_node", "PresentersApi", "get_presenters_info", "PresentersNode"),
    (publishers_manager, "update_publishers_node", "PublishersApi", "get_publishers_info", "PublishersNode"),
    (bots_manager, "update_bots_node", "BotsApi", "get_bots_info", "BotsNode"),
]


@pytest.mark.parametrize(("manager", "update", "api", "info", "model"), MANAGERS)
def test_a_node_that_refuses_is_not_saved_and_its_status_is_returned(
    monkeypatch: pytest.MonkeyPatch,
    manager: object,
    update: str,
    api: str,
    info: str,
    model: str,
) -> None:
    """What the endpoints rely on: the status the manager returns is the node's, and nothing was stored."""
    refusing = SimpleNamespace(**{info: lambda *_args: ({"error": "not authorized"}, HTTPStatus.UNAUTHORIZED)})
    monkeypatch.setattr(manager, api, lambda _url, _key: refusing)
    monkeypatch.setattr(manager, "keep_stored_api_key", lambda data, *_args, **_kwargs: data)
    monkeypatch.setattr(manager, model, SimpleNamespace(update=lambda *_args: pytest.fail("a refused node was saved")))

    assert getattr(manager, update)("node-1", dict(NODE)) == HTTPStatus.UNAUTHORIZED
