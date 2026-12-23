"""A product whose render failed is previewed, never published.

A presenter answers a failed template with 200 and the error as plain text ("TEMPLATING ERROR
..."), so that a preview shows the template's author what went wrong. Publishing took that text
for the product: it was mailed, uploaded or posted, and the delivery was reported as sent. A
presenter now names the error in ``error``; for a node that does not send it yet, the text is
recognised. Such an output goes to no channel, and its deliveries are reported as failed.
"""

from __future__ import annotations

import base64
import json
import types
from http import HTTPStatus

import pytest
from api import publish
from flask import Flask


def _b64(text: str) -> str:
    return base64.b64encode(text.encode()).decode()


RENDERED = {"mime_type": "text/html", "data": _b64("<p>Advisory</p>")}
# As a presenters node answers now, and as one answered before the `error` field.
FAILED = {"mime_type": "text/plain", "data": _b64("TEMPLATING ERROR\n'variables' is undefined"), "error": "'variables' is undefined"}
FAILED_OLD_NODE = {"mime_type": "text/plain", "data": _b64("TEMPLATING ERROR\n'variables' is undefined")}
FAILED_MESSAGE_OLD_NODE = {
    "mime_type": "text/plain",
    "data": _b64("TEMPLATING ERROR in body template '/app/templates/body.txt'\nno such file"),
}
MESSAGE = {
    "mime_type": "text/plain",
    "message_body_mime_type": "text/plain",
    "message_title": _b64("Advisory"),
    "message_body": _b64("TEMPLATING ERROR is what this advisory is about."),
    "data": None,
    "att_file_name": None,
    "message_headers": [],
}


# -- telling a failed render from a product ------------------------------------------------------


@pytest.mark.parametrize(
    ("generated", "error"),
    [
        (FAILED, "'variables' is undefined"),
        (FAILED_OLD_NODE, "'variables' is undefined"),
        (FAILED_MESSAGE_OLD_NODE, "in body template '/app/templates/body.txt'\nno such file"),
        # A message whose attachment failed: the body rendered, the attachment is the error's text.
        ({**MESSAGE, "data": FAILED_OLD_NODE["data"]}, "'variables' is undefined"),
        ({**MESSAGE, "data": FAILED_OLD_NODE["data"], "error": "attachment template 'a.html': boom"}, "attachment template 'a.html': boom"),
        # The field alone says it, whatever the data is.
        ({**RENDERED, "error": "boom"}, "boom"),
        ({**RENDERED, "error": ""}, "the presenter gave no reason"),
        ({"mime_type": "text/plain", "data": _b64("TEMPLATING ERROR")}, "the presenter gave no reason"),
    ],
)
def test_a_failed_render_is_recognised(generated: dict, error: str) -> None:
    assert publish.render_failure(generated) == error


@pytest.mark.parametrize(
    "generated",
    [
        RENDERED,
        {**RENDERED, "error": None},
        MESSAGE,
        {"mime_type": "text/plain", "data": _b64("Weekly summary\nTEMPLATING ERROR is mentioned further down")},
        # Only plain text is read: a document of another type that happens to start so is one.
        {"mime_type": "application/pdf", "data": _b64("TEMPLATING ERROR")},
        {"mime_type": "text/plain", "data": "not base64 !"},
        {"mime_type": "text/plain", "data": None},
        {"mime_type": "text/plain"},
        {},
        None,
    ],
)
def test_a_product_is_not_taken_for_a_failed_render(generated: dict | None) -> None:
    assert publish.render_failure(generated) is None


# -- publishing ----------------------------------------------------------------------------------


def _delivery(delivery_id: int, title: str, channel: str) -> types.SimpleNamespace:
    product_format = types.SimpleNamespace(id=title, title=title)
    return types.SimpleNamespace(
        id=delivery_id,
        language=None,
        product_format_id=title,
        product_format=product_format,
        product_format_title=title,
        publishing_channel_id=channel,
        publishing_channel=types.SimpleNamespace(id=channel, name=channel),
    )


def _publish(monkeypatch: pytest.MonkeyPatch, outputs: dict[str, dict], *deliveries: types.SimpleNamespace) -> tuple[list, dict, HTTPStatus]:
    """Publish a product whose formats render to ``outputs``; what was sent to which channel, and the answer."""
    sent: list[tuple[str, dict]] = []
    product = types.SimpleNamespace(
        title="Advisory",
        links=[],
        language="en",
        product_preset=types.SimpleNamespace(deliveries=list(deliveries)),
    )

    def send(channel: types.SimpleNamespace, data: dict, *_args: object) -> tuple[dict, HTTPStatus]:
        sent.append((channel.name, data))
        return {}, HTTPStatus.OK

    monkeypatch.setattr(publish.auth_manager, "get_user_from_jwt", lambda: None)
    monkeypatch.setattr(publish, "load_product", lambda *_args: ({}, HTTPStatus.OK, product, None))
    monkeypatch.setattr(
        publish,
        "render_product",
        lambda _product, product_format, *_args: ({}, HTTPStatus.OK, outputs[product_format.title]),
    )
    monkeypatch.setattr(publish.publishers_manager, "publish", send)
    with Flask(__name__).test_request_context(json={"product": {"id": 7}}):
        body, status = publish.PublishProduct.post.__wrapped__(publish.PublishProduct())
    return sent, body, status


@pytest.mark.parametrize("failed", [FAILED, FAILED_OLD_NODE], ids=["a node that names the error", "a node from before the field"])
def test_a_failed_render_is_sent_nowhere_and_reported_as_failed(monkeypatch: pytest.MonkeyPatch, failed: dict) -> None:
    sent, body, status = _publish(monkeypatch, {"HTML": failed}, _delivery(1, "HTML", "wordpress"), _delivery(2, "HTML", "sftp"))

    assert sent == []
    assert status == HTTPStatus.INTERNAL_SERVER_ERROR
    assert body["overall_success"] is False
    assert [(result["delivery_id"], result["success"], result["status_code"]) for result in body["results"]] == [
        (1, False, HTTPStatus.INTERNAL_SERVER_ERROR),
        (2, False, HTTPStatus.INTERNAL_SERVER_ERROR),
    ]
    assert body["results"][0]["result"] == {"error": "Failed to render 'HTML': 'variables' is undefined"}
    assert body["results"][0]["channel_name"] == "wordpress"


def test_a_failed_format_does_not_stop_the_formats_that_rendered(monkeypatch: pytest.MonkeyPatch) -> None:
    outputs = {"HTML": RENDERED, "PDF": FAILED, "e-mail": MESSAGE}

    sent, body, status = _publish(
        monkeypatch,
        outputs,
        _delivery(1, "PDF", "sftp"),
        _delivery(2, "HTML", "sftp"),
        _delivery(3, "e-mail", "address"),
    )

    assert sent == [("sftp", RENDERED), ("address", MESSAGE)]
    assert [result["success"] for result in body["results"]] == [False, True, True]
    assert (body["overall_success"], status) == (False, HTTPStatus.INTERNAL_SERVER_ERROR)


def test_a_message_whose_attachment_failed_is_not_mailed(monkeypatch: pytest.MonkeyPatch) -> None:
    message = {**MESSAGE, "data": FAILED["data"], "error": "attachment template '/app/templates/report.html': 'variables' is undefined"}

    sent, body, _status = _publish(monkeypatch, {"e-mail": message}, _delivery(1, "e-mail", "address"))

    assert sent == []
    assert body["results"][0]["result"] == {
        "error": "Failed to render 'e-mail': attachment template '/app/templates/report.html': 'variables' is undefined",
    }


# -- previewing ----------------------------------------------------------------------------------


def test_a_preview_still_shows_the_error_to_the_templates_author(monkeypatch: pytest.MonkeyPatch) -> None:
    cached: dict[str, str] = {}
    user = types.SimpleNamespace(get_permissions=lambda: ["PUBLISH_ACCESS"])
    product = types.SimpleNamespace(product_preset=types.SimpleNamespace(formats=[types.SimpleNamespace(id=1, title="HTML")]))
    monkeypatch.setattr(publish.auth_manager, "decode_user_from_jwt", lambda _jwt: user)
    monkeypatch.setattr(publish, "load_product", lambda *_args: ({}, HTTPStatus.OK, product, None))
    monkeypatch.setattr(publish, "render_product", lambda *_args: ({}, HTTPStatus.OK, dict(FAILED)))
    monkeypatch.setattr(publish, "redis_client", types.SimpleNamespace(set=lambda key, value, **_kwargs: cached.update({key: value})))

    with Flask(__name__).test_request_context(json={"jwt": "token", "product": {"id": 7, "title": "Advisory"}}):
        body, status = publish.ProductSetPreview().post()

    assert status == HTTPStatus.OK
    (stored,) = cached.values()
    preview = json.loads(stored)
    assert preview["mime"] == "text/plain"
    assert base64.b64decode(preview["data"]).decode() == "TEMPLATING ERROR\n'variables' is undefined"
    assert set(body) == {"token"}
