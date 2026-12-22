"""Field locks of a report: what is announced to the clients, and for which fields.

``report-item-unlocked`` went out for every unlock request, whether the caller held the lock or
not: a lock that had expired and been taken by somebody else, or one the caller never had, was
shown as free to every client while its holder was still typing. And the field id of a lock
comes from the request's URL: any text was stored and broadcast.

Redis is replaced by the answers its scripts would give.
"""

from __future__ import annotations

import pytest
from flask import Flask
from managers import sse_manager as sse_manager_module
from managers.sse_manager import SSEManager


class Published:
    """Stands in for sse.SSE: records what would be sent."""

    def __init__(self) -> None:
        """Start with nothing published."""
        self.events: list[tuple[str, object]] = []

    def publish(self, data: object, event: str, channel: str | None = None) -> None:  # noqa: ARG002 - the signature of SSE.publish
        """Record an event."""
        self.events.append((event, data))


class Script:
    """Stands in for a registered Redis script: records its calls, answers as told."""

    def __init__(self, answer: object) -> None:
        """Answer every call with ``answer``; an exception is raised instead."""
        self.answer = answer
        self.calls: list[dict] = []

    def __call__(self, **kwargs: object) -> object:
        """Record the call and answer it."""
        self.calls.append(kwargs)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def manager() -> SSEManager:
    manager = SSEManager()
    manager.sse = Published()
    return manager


def test_releasing_a_held_lock_is_announced(manager: SSEManager) -> None:
    manager._lock_release = Script(1)

    manager.report_item_unlock(5, "77", 9)

    assert manager._lock_release.calls == [{"keys": ["report_item_locks:5"], "args": ["77", "9"]}]
    assert manager.sse.events == [("report-item-unlocked", {"report_item_id": 5, "field_id": "77", "user_id": 9})]


def test_an_unlock_of_a_lock_the_caller_does_not_hold_is_not_announced(manager: SSEManager) -> None:
    # The release script answers 0: no such lock, or it is somebody else's now.
    manager._lock_release = Script(0)

    manager.report_item_unlock(5, "77", 9)

    assert len(manager._lock_release.calls) == 1
    assert manager.sse.events == []


def test_an_unlock_that_could_not_ask_redis_is_not_announced(manager: SSEManager) -> None:
    manager._lock_release = Script(ConnectionError("redis is away"))

    manager.report_item_unlock(5, "77", 9)

    assert manager.sse.events == []


@pytest.mark.parametrize(("acquired", "announced"), [(1, True), (2, False), (0, False)])
def test_only_a_newly_taken_lock_is_announced(manager: SSEManager, acquired: int, announced: bool) -> None:
    manager._lock_acquire = Script(acquired)

    manager.report_item_lock(5, "title:cs", 9)

    locked = [("report-item-locked", {"report_item_id": 5, "field_id": "title:cs", "user_id": 9})]
    assert manager.sse.events == (locked if announced else [])


@pytest.mark.parametrize("field_id", ["77", "title", "title_prefix", "state_id", "77:cs", "title:sk", "title_prefix:en", 77])
def test_the_ids_fields_are_locked_under_are_taken(manager: SSEManager, field_id: object) -> None:
    manager._lock_acquire = Script(1)
    manager._lock_release = Script(1)

    manager.report_item_lock(5, field_id, 9)
    manager.report_item_unlock(5, field_id, 9)

    # As text, the way the URL gives it and the GUI compares it.
    assert [(name, data["field_id"]) for name, data in manager.sse.events] == [
        ("report-item-locked", str(field_id)),
        ("report-item-unlocked", str(field_id)),
    ]


@pytest.mark.parametrize(
    "field_id",
    ["x" * 8000, "", "77:", "77:czech", "77:CS", "77:cs:sk", "Title", "title prefix", "<b>", "12345678901", "-1", None, True, 1.5, ["77"]],
)
def test_text_that_is_no_field_id_is_neither_locked_nor_broadcast(manager: SSEManager, field_id: object) -> None:
    manager._lock_acquire = Script(1)
    manager._lock_release = Script(1)

    manager.report_item_lock(5, field_id, 9)
    manager.report_item_unlock(5, field_id, 9)

    assert manager._lock_acquire.calls == []
    assert manager._lock_release.calls == []
    assert manager.sse.events == []


def test_the_sweep_announces_expired_locks_of_fields_only(manager: SSEManager, monkeypatch: pytest.MonkeyPatch) -> None:
    # Both expired long ago; the second was stored before locks took field ids only.
    stored = {b"report_item_locks:5": {b"77:cs": b"9:1000", b"<script>": b"9:1000"}}
    removed: list[bytes] = []

    class Redis:
        def scan_iter(self, match: str) -> list[bytes]:  # noqa: ARG002 - the signature of redis
            return list(stored)

        def hgetall(self, key: bytes) -> dict:
            return dict(stored[key])

        def hdel(self, _key: bytes, field: bytes) -> int:
            removed.append(field)
            return 1

    monkeypatch.setattr(sse_manager_module, "redis_client", Redis())

    manager.check_report_item_locks(Flask(__name__))

    assert removed == [b"77:cs", b"<script>"]
    assert manager.sse.events == [("report-item-unlocked", {"report_item_id": 5, "field_id": "77:cs", "user_id": -1})]
