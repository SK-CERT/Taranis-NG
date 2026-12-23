"""Live-update events go between core's processes through Redis, readable and writable by core only.

A program of its own used to pass them on, listening on loopback: bound to every address, any
container on the compose network - a collector rendering untrusted pages, the internet-facing
public web - could have read every event or put its own into every GUI session. Those containers
reach Redis, so there the events are encrypted, and a stream drops what core did not send.
"""

from __future__ import annotations

import json
import time
import types
from http import HTTPStatus

import pytest
from api import sse
from flask import Flask, Response
from managers import cache_manager, crypto_manager
from model.bots_node import BotsNode
from redis.exceptions import ConnectionError as RedisConnectionError
from sse import sse as sse_module
from sse.sse import CHANNEL, MAX_EVENT_AGE, SSE

APP = Flask(__name__)
# What Redis answers first on a new subscription.
CONFIRMATION = {"type": "subscribe", "channel": CHANNEL.encode(), "data": 1}


class FakePubSub:
    """A subscription that hands out what the test put in: messages, None for "nothing came", errors."""

    def __init__(self, messages: list) -> None:
        """Take the messages in the order they come."""
        self.messages = [CONFIRMATION, *messages]
        self.channels: list[str] = []
        self.closed = 0

    def subscribe(self, channel: str) -> None:
        """Note the channel."""
        self.channels.append(channel)

    def get_message(self, timeout: float) -> dict | None:
        """The next message; the connection is lost when there is none left."""
        assert timeout > 0
        message = self.messages.pop(0) if self.messages else RedisConnectionError("Connection closed by server.")
        if isinstance(message, Exception):
            raise message
        return message

    def close(self) -> None:
        """Count the closing."""
        self.closed += 1


@pytest.fixture
def logged(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    lines: list[str] = []
    logger = types.SimpleNamespace(
        debug=lambda _line: None,
        info=lines.append,
        warning=lines.append,
        error=lines.append,
        exception=lines.append,
    )
    monkeypatch.setattr(sse_module, "logger", logger)
    monkeypatch.setattr(sse, "logger", logger)
    return lines


def _sent(data: object, event: str) -> dict:
    """A message as another core process publishes it."""
    return {"type": "message", "channel": CHANNEL.encode(), "data": crypto_manager.encrypt(SSE.format_sse(data, event)).encode()}


def _stream(monkeypatch: pytest.MonkeyPatch, *messages: object) -> tuple[FakePubSub, Response]:
    """Open a bots node's stream on the messages given."""
    pubsub = FakePubSub(list(messages))
    monkeypatch.setattr(sse_module, "subscriber_client", types.SimpleNamespace(pubsub=lambda: pubsub))
    monkeypatch.setattr(BotsNode, "get_by_api_key", classmethod(lambda _cls, _key: types.SimpleNamespace(name="bots")))
    with APP.test_request_context("/sse", headers={"Authorization": "ApiKey k3y"}):
        response = sse.SseResource().get()
    assert isinstance(response, Response)
    return pubsub, response


def test_an_event_lies_in_redis_encrypted(monkeypatch: pytest.MonkeyPatch) -> None:
    published: list[tuple[str, str]] = []
    monkeypatch.setattr(sse_module, "redis_client", types.SimpleNamespace(publish=lambda *args: published.append(args)))

    SSE().publish(["3f0c9a52-event-id"], event="remote_access_disconnect")

    ((channel, token),) = published
    assert channel == CHANNEL
    assert "3f0c9a52" not in token
    assert "remote_access_disconnect" not in token
    assert json.loads(crypto_manager.decrypt_recent(token.encode(), 60) or "") == {
        "event": "remote_access_disconnect",
        "data": ["3f0c9a52-event-id"],
    }


@pytest.mark.usefixtures("logged")
def test_a_stream_passes_the_events_on(monkeypatch: pytest.MonkeyPatch) -> None:
    pubsub, response = _stream(monkeypatch, _sent({"report_item_id": 5}, "report-item-updated"), None, _sent([], "news-items-updated"))

    assert response.mimetype == "text/event-stream"
    assert list(response.response) == [
        # At once, when Redis has confirmed the subscription: it opens the stream at the client.
        ":\n\n",
        'event: report-item-updated\ndata: {"report_item_id": 5}\n\n',
        ":\n\n",
        "event: news-items-updated\ndata: []\n\n",
    ]
    assert pubsub.channels == [CHANNEL]


@pytest.mark.parametrize("message", [b"", b"\xff\xfe", b'{"event": "remote_access_disconnect", "data": ["id"]}', b"gAAAAA" + b"A" * 94])
def test_what_core_did_not_send_is_dropped(monkeypatch: pytest.MonkeyPatch, logged: list[str], message: bytes) -> None:
    _pubsub, response = _stream(
        monkeypatch,
        {"type": "message", "channel": CHANNEL.encode(), "data": message},
        _sent({"report_item_id": 5}, "report-item-updated"),
    )

    # A comment in its place, and the stream goes on.
    assert list(response.response) == [":\n\n", ":\n\n", 'event: report-item-updated\ndata: {"report_item_id": 5}\n\n']
    assert "SSE: ignoring a message on the event channel that core did not send" in logged


@pytest.mark.usefixtures("logged")
def test_an_event_recorded_and_sent_again_later_is_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    text = SSE.format_sse(["id"], "remote_access_disconnect").encode()
    now = int(time.time())
    recent, old = (crypto_manager._fernet.encrypt_at_time(text, now - age) for age in (MAX_EVENT_AGE - 60, MAX_EVENT_AGE + 60))
    messages = [{"type": "message", "channel": CHANNEL.encode(), "data": token} for token in (recent, old)]

    _pubsub, response = _stream(monkeypatch, *messages)

    assert list(response.response) == [":\n\n", 'event: remote_access_disconnect\ndata: ["id"]\n\n', ":\n\n"]


def test_a_stream_ends_when_redis_is_lost(monkeypatch: pytest.MonkeyPatch, logged: list[str]) -> None:
    pubsub, response = _stream(monkeypatch)

    assert list(response.response) == [":\n\n"]
    assert any("Connection closed by server" in line for line in logged)

    response.close()  # as the server does after every response
    assert pubsub.closed == 1


@pytest.mark.usefixtures("logged")
def test_a_stream_nobody_read_gives_its_connection_back(monkeypatch: pytest.MonkeyPatch) -> None:
    pubsub, response = _stream(monkeypatch)

    response.close()

    assert pubsub.closed == 1


def test_without_redis_no_stream_is_opened(monkeypatch: pytest.MonkeyPatch, logged: list[str]) -> None:
    def pubsub() -> None:
        msg = "Connection refused."
        raise RedisConnectionError(msg)

    monkeypatch.setattr(sse_module, "subscriber_client", types.SimpleNamespace(pubsub=pubsub))
    monkeypatch.setattr(BotsNode, "get_by_api_key", classmethod(lambda _cls, _key: types.SimpleNamespace(name="bots")))

    # An error status, not an empty stream: the nodes wait before they connect again.
    with APP.test_request_context("/sse", headers={"Authorization": "ApiKey k3y"}):
        answer = sse.SseResource().get()
    assert isinstance(answer, tuple)
    assert answer[1] == HTTPStatus.INTERNAL_SERVER_ERROR
    assert any("Connection refused" in line for line in logged)


@pytest.mark.parametrize("open_session", [True, False])
def test_a_heartbeat_checks_the_session(monkeypatch: pytest.MonkeyPatch, logged: list[str], open_session: bool) -> None:
    clock = iter(range(0, 1000, 10))
    monkeypatch.setattr(sse, "time", types.SimpleNamespace(monotonic=lambda: next(clock)))
    monkeypatch.setattr(sse, "session_open", lambda key: key == "sse:x" and open_session)
    events = iter([None, {"event": "news-items-updated", "data": []}])
    subscription = types.SimpleNamespace(next_event=lambda timeout: next(events))  # noqa: ARG005

    written = []
    for part in sse.SseResource().stream(subscription, "sse:x"):
        written.append(part)
        if len(written) == 3:
            break

    if open_session:
        assert written == [":\n\n", "event: heartbeat\ndata: {}\n\n", "event: news-items-updated\ndata: []\n\n"]
    else:
        assert written == [":\n\n"]
        assert "SSE: the session ended (logout or expiry); closing the stream" in logged


def test_streams_do_not_use_up_the_connections_of_the_rest_of_core() -> None:
    streams, others = cache_manager.subscriber_client, cache_manager.redis_client

    assert streams.connection_pool is not others.connection_pool
    assert streams.connection_pool.connection_kwargs["host"] == others.connection_pool.connection_kwargs["host"]
    # Not reconnected by the client library: the events in between would be missing unnoticed.
    assert streams.get_retry().get_retries() == 0
