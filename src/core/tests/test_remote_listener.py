"""The listener for a remote node's events keeps trying for as long as its node is enabled.

It counted three ends of the stream in its whole life and then stopped, and a single answer other
than 200 - the peer restarting behind its proxy - ended it at once: the node stopped synchronising
until core was restarted or somebody connected it again by hand.

The listener runs here in the test's own thread: the HTTP request, the event stream, the node
lookup and the stop signal are stand-ins, and the waits are recorded instead of slept.
"""

from __future__ import annotations

import json
from http import HTTPStatus
from types import SimpleNamespace

import pytest
import requests
from flask import Flask
from managers import remote_manager
from managers.remote_manager import EventThread

EVENTS_URL = "https://partner.example.org/sse"


def _node(**changes: object) -> SimpleNamespace:
    node = {
        "id": 4,
        "name": "Partner",
        "enabled": True,
        "remote_url": "https://partner.example.org",
        "events_url": EVENTS_URL,
        "api_key": "node-key",
        "event_id": "evt-1",
        "sync_news_items": True,
        "sync_report_items": True,
        "osint_source_group_id": "group-1",
    }
    return SimpleNamespace(**{**node, **changes})


class _Stop:
    """In place of the listener's ``threading.Event``: records the waits and stops after some attempts."""

    def __init__(self, attempts: int) -> None:
        self.attempts = attempts
        self.waits: list[float] = []
        self.told = False

    def wait(self, delay: float) -> bool:
        self.waits.append(delay)
        return self.told or len(self.waits) > self.attempts

    def is_set(self) -> bool:
        return self.told

    def set(self) -> None:
        self.told = True


def _event(name: str, data: object) -> SimpleNamespace:
    return SimpleNamespace(event=name, data=json.dumps(data))


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """The other side: what each connection attempt meets, and what the listener did.

    ``answers`` holds one entry per attempt: a status code, an exception to raise, or the list
    of events a stream delivers before it ends (an exception in the list is a stream that breaks).
    """
    state = SimpleNamespace(
        answers=[],
        requested=[],
        node=_node(),
        lookups=0,
        disconnected=[],
        fetched=[],
        stored=[],
        api=None,
    )

    def get(url: str, **_kwargs: object) -> SimpleNamespace:
        state.requested.append(url)
        answer = state.answers.pop(0) if state.answers else HTTPStatus.SERVICE_UNAVAILABLE
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, list):
            return SimpleNamespace(status_code=HTTPStatus.OK, events=answer)
        return SimpleNamespace(status_code=answer, text="Bad Gateway\nnginx")

    def stream(response: SimpleNamespace) -> SimpleNamespace:
        def events() -> object:
            for event in response.events:
                if isinstance(event, Exception):
                    raise event
                if callable(event):
                    event()
                    continue
                yield event

        return SimpleNamespace(events=events)

    def find(_cls: type, _node_id: int) -> SimpleNamespace | None:
        state.lookups += 1
        return state.node(state.lookups) if callable(state.node) else state.node

    def news_items() -> tuple[dict, HTTPStatus]:
        state.fetched.append("news")
        return {"news_items": [{"title": "Advisory"}], "last_sync_time": "2026-12-14 08:00:00.000000"}, HTTPStatus.OK

    state.api = SimpleNamespace(get_news_items=news_items, confirm_news_items_sync=lambda _data: state.fetched.append("confirmed"))
    monkeypatch.setattr(remote_manager.requests, "get", get)
    monkeypatch.setattr(remote_manager.sseclient, "SSEClient", stream)
    monkeypatch.setattr(remote_manager.RemoteNode, "find", classmethod(find))
    monkeypatch.setattr(remote_manager, "db", SimpleNamespace(session=SimpleNamespace(expunge=lambda _node: None)))
    monkeypatch.setattr(remote_manager, "RemoteApi", lambda _url, _key: state.api)
    monkeypatch.setattr(
        remote_manager,
        "NewsItemAggregate",
        SimpleNamespace(add_remote_news_items=lambda items, node, group: state.stored.append((items, node, group))),
    )
    monkeypatch.setattr(remote_manager, "sse_manager", SimpleNamespace(sse_manager=SimpleNamespace(news_items_updated=lambda: None)))
    monkeypatch.setattr(EventThread, "app", Flask(__name__))
    return state


def _listen(attempts: int, started_with: object | None = None) -> _Stop:
    stop = _Stop(attempts)
    EventThread(started_with or _node(), stop).run()
    return stop


def test_an_answer_other_than_200_is_tried_again_with_a_growing_capped_wait(peer: SimpleNamespace) -> None:
    peer.answers = [HTTPStatus.BAD_GATEWAY] * 10

    stop = _listen(10)

    assert len(peer.requested) == 10
    # None before the first attempt; the last one is the wait the test ends the listener in.
    assert stop.waits == [0, 5, 10, 20, 40, 80, 160, 300, 300, 300, 300]


def test_a_stream_that_keeps_dropping_is_tried_again_beyond_the_third_time(peer: SimpleNamespace) -> None:
    dropped = requests.exceptions.ChunkedEncodingError("Connection broken")
    peer.answers = [[_event("heartbeat", {}), dropped] for _ in range(6)]

    stop = _listen(6)

    assert len(peer.requested) == 6
    # Every one of them had connected: each drop is tried again after the short wait.
    assert stop.waits == [0, 5, 5, 5, 5, 5, 5]


def test_a_connection_that_cannot_be_made_is_tried_again(peer: SimpleNamespace) -> None:
    peer.answers = [requests.exceptions.ConnectionError("refused")] * 5

    stop = _listen(5)

    assert len(peer.requested) == 5
    assert stop.waits == [0, 5, 10, 20, 40, 80]


def test_a_connection_that_worked_starts_the_waits_again(peer: SimpleNamespace) -> None:
    peer.answers = [
        HTTPStatus.BAD_GATEWAY,
        requests.exceptions.ConnectTimeout("no answer"),
        HTTPStatus.SERVICE_UNAVAILABLE,
        [_event("heartbeat", {})],  # connected; the stream then ends
        HTTPStatus.BAD_GATEWAY,
        HTTPStatus.BAD_GATEWAY,
    ]

    stop = _listen(6)

    assert stop.waits == [0, 5, 10, 20, 5, 10, 20]


# The last two: a node the peer disconnected has no event id, and no event could be meant for it.
@pytest.mark.parametrize("stored", [None, _node(enabled=False), _node(enabled=None), _node(event_id=None), _node(event_id="")])
def test_the_listener_of_a_deleted_disabled_or_disconnected_node_ends(peer: SimpleNamespace, stored: SimpleNamespace | None) -> None:
    peer.node = stored

    stop = _listen(5)

    assert peer.requested == []
    assert stop.waits == [0]


def test_the_listener_ends_when_its_node_is_disabled_between_two_attempts(peer: SimpleNamespace) -> None:
    peer.answers = [HTTPStatus.BAD_GATEWAY] * 5
    peer.node = lambda lookup: _node() if lookup <= 2 else _node(enabled=False)

    stop = _listen(5)

    assert len(peer.requested) == 2
    assert stop.waits == [0, 5, 10]


def test_a_node_that_cannot_be_read_for_a_moment_does_not_end_the_listener(peer: SimpleNamespace) -> None:
    def node(lookup: int) -> SimpleNamespace:
        if lookup == 1:
            msg = "the database is restarting"
            raise ConnectionError(msg)
        return _node()

    peer.node = node
    peer.answers = [[_event("heartbeat", {})]]

    stop = _listen(2)

    assert len(peer.requested) == 1
    assert stop.waits == [0, 5, 5]


class _Unreadable:
    """A node whose session is gone: only the id read at the start is there."""

    id = 4

    def __getattr__(self, name: str) -> object:
        msg = f"Instance is not bound to a Session; attribute refresh operation cannot proceed ({name})"
        raise RuntimeError(msg)


def test_the_listener_reads_its_node_again_for_every_connection(peer: SimpleNamespace) -> None:
    moved = "https://partner2.example.org/sse"
    peer.node = lambda lookup: _node() if lookup == 1 else _node(events_url=moved, event_id="evt-2")
    peer.answers = [HTTPStatus.BAD_GATEWAY, [_event("remote_access_news_items_updated", ["evt-2"])]]

    _listen(2, started_with=_Unreadable())

    assert peer.requested == [f"{EVENTS_URL}?channel=remote", f"{moved}?channel=remote"]
    # The event names the event id the node has now, and the news is stored for that node.
    assert peer.fetched == ["news", "confirmed"]
    ((items, node, group),) = peer.stored
    assert (items, node.event_id, group) == ([{"title": "Advisory"}], "evt-2", "group-1")


def test_the_peer_s_disconnect_ends_the_listener_and_is_stored(peer: SimpleNamespace) -> None:
    stored = _node()
    stored.disconnect = lambda: peer.disconnected.append(stored)
    peer.node = stored
    peer.answers = [[_event("remote_access_disconnect", ["evt-1"]), _event("remote_access_news_items_updated", ["evt-1"])]]

    stop = _listen(5)

    assert peer.disconnected == [stored]
    assert (len(peer.requested), peer.fetched) == (1, [])
    assert stop.waits == [0]


def test_a_listener_told_to_stop_ends_at_the_next_event(peer: SimpleNamespace) -> None:
    stop = _Stop(5)
    peer.answers = [[_event("heartbeat", {}), stop.set, _event("remote_access_news_items_updated", ["evt-1"])]]

    EventThread(_node(), stop).run()

    assert peer.fetched == []
    assert len(peer.requested) == 1


def test_a_listener_told_to_stop_while_it_waits_does_not_connect_again(peer: SimpleNamespace) -> None:
    peer.answers = [HTTPStatus.BAD_GATEWAY] * 5

    stop = _listen(1)

    assert len(peer.requested) == 1
    assert stop.waits == [0, 5]


# --- starting and stopping listeners ------------------------------------------------------------


@pytest.fixture
def listeners(monkeypatch: pytest.MonkeyPatch) -> list:
    """The listeners started, without their threads."""
    started: list = []

    class Listener:
        def __init__(self, node: object, event_handler: object) -> None:
            self.node = node
            self.event_handler = event_handler

        def start(self) -> None:
            started.append(self)

    monkeypatch.setattr(remote_manager, "EventThread", Listener)
    monkeypatch.setattr(remote_manager, "event_handlers", {})
    return started


def test_connecting_a_node_again_replaces_its_listener(listeners: list) -> None:
    node = _node()

    remote_manager.connect_to_events(node)
    remote_manager.connect_to_events(node)
    remote_manager.connect_to_events(_node(id=5))

    first, second, other = listeners
    assert first.event_handler.is_set()
    assert not second.event_handler.is_set()
    assert not other.event_handler.is_set()
    assert remote_manager.event_handlers == {4: second.event_handler, 5: other.event_handler}


def test_a_node_switched_off_or_deleted_ends_its_listener_here(monkeypatch: pytest.MonkeyPatch, listeners: list) -> None:
    node = _node()
    told: list = []
    monkeypatch.setattr(remote_manager.RemoteNode, "find", classmethod(lambda _cls, _id: node))
    monkeypatch.setattr(remote_manager, "RemoteApi", lambda url, _key: SimpleNamespace(disconnect=lambda: told.append(url)))
    remote_manager.connect_to_events(node)

    remote_manager.disconnect_from_node(node.id)

    assert listeners[0].event_handler.is_set()
    assert told == ["https://partner.example.org"]


def test_a_node_that_does_not_exist_is_neither_connected_nor_disconnected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(remote_manager.RemoteNode, "find", classmethod(lambda _cls, _id: None))
    monkeypatch.setattr(remote_manager, "RemoteApi", lambda *_args: pytest.fail("nothing to talk to"))

    assert remote_manager.connect_to_node(99) == ({"error": "Remote node not found"}, HTTPStatus.NOT_FOUND)
    assert remote_manager.disconnect_from_node(99) is None
