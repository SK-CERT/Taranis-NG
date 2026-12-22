"""Live-update events carry typed, bounded values, never what a request held.

The report-item-updated event was the request body as the model left it. Title, prefix and state
were blanked, but the new attribute value and its description went to every client of the stream -
any signed-in user whatever their permissions, every bots node, every remote access - regardless
of the report type's ACL. Then only known keys went out, with whatever the request held under
them: one long text under "update" made an event that did not fit into the clients' buffers and
disconnected every one of them. Now each key is converted to what it stands for, lists are capped,
and an event that is still too long is not sent.
"""

from __future__ import annotations

import json
import types

import pytest
from managers import crypto_manager
from managers import sse_manager as sse_manager_module
from managers.sse_manager import (
    EVENT_CHUNKS_MAX,
    EVENT_FIELD_KEYS_MAX,
    EVENT_IDS_MAX,
    EVENT_INT_MAX,
    EVENT_LANGUAGES_MAX,
    EVENT_TAGS_MAX,
    SSEManager,
    report_item_events,
)
from sse import sse as sse_module
from sse.sse import MAX_EVENT_BYTES, SSE


def test_the_text_of_an_update_is_not_broadcast() -> None:
    update = {
        "update": True,
        "report_item_id": 5,
        "user_id": 9,
        "attribute_id": 77,
        "attribute_value": "TLP:RED - victim ACME, attacker IP 203.0.113.7",
        "value_description": "internal note",
        "attribute_version": 2,
        "binary_description": "the attachment's description",
        "anything": "else the client sent",
    }

    assert report_item_events(update) == [{"update": True, "report_item_id": 5, "user_id": 9, "attribute_id": 77, "attribute_version": 2}]


def test_changed_fields_are_marked_not_sent() -> None:
    update = {"update": True, "report_item_id": 5, "title": "New title", "title_prefix": "[UPDATE]", "state_id": 3, "language": "cs"}

    assert report_item_events(update) == [
        {
            "update": True,
            "report_item_id": 5,
            "title": "",
            "title_prefix": "",
            "state_id": "",
            "language": "cs",
        },
    ]


def test_what_the_gui_reads_survives() -> None:
    update = {
        "report_item_id": 5,
        "add": True,
        # useAttributes adds the new row only to the attribute group the event names
        "attribute_group_item_id": 12,
        "attribute_id": 40,
        "aggregate_ids": [1, 2],
        "remote_report_item_ids": [3],
        "translated": True,
        "languages": ["cs", "sk"],
        "source_language": "en",
        "results": [{"language": "cs", "failed": {}, "skipped_locked": []}],
        "tags": [4],
        "completed": True,
    }

    assert report_item_events(update) == [update]


# ── a known key no longer carries whatever the request put under it ────────────────


def test_a_long_text_under_a_known_key_is_not_broadcast() -> None:
    # The request of the review: PUT /analyze/report-items/<id> {"update": "<17 kB>", "title": "x"}.
    long_text = "x" * 17000
    update = {"update": long_text, "title": "x", "report_item_id": 5, "user_id": 9, "language": long_text, "attribute_id": long_text}

    events = report_item_events(update)

    assert events == [{"update": True, "title": "", "report_item_id": 5, "user_id": 9}]
    assert long_text not in json.dumps(events)


@pytest.mark.parametrize(
    "junk",
    ["text", "1e3", "12345678901", 1.5, True, None, [1], {"id": 1}, EVENT_INT_MAX + 1, -EVENT_INT_MAX - 1],
)
@pytest.mark.parametrize(
    "key",
    ["report_item_id", "user_id", "attribute_id", "attribute_group_item_id", "attribute_version", "aggregate_id", "remote_report_item_id"],
)
def test_an_id_that_is_not_a_number_is_left_out(key: str, junk: object) -> None:
    assert report_item_events({"delete": True, key: junk}) == [{"delete": True}]


def test_an_id_sent_as_text_is_a_number_in_the_event() -> None:
    # The GUI compares the ids of an event with its own numbers.
    assert report_item_events({"delete": "yes", "attribute_id": "77", "aggregate_id": -1}) == [
        {"delete": True, "attribute_id": 77, "aggregate_id": -1},
    ]


@pytest.mark.parametrize("junk", ["x" * 17000, "EN", "english", "c", 7, None, ["cs"], {"cs": 1}])
def test_a_language_that_is_not_a_code_is_left_out(junk: object) -> None:
    update = {"add": True, "language": junk, "source_language": junk, "languages": [junk, "cs", "cs"], "completed": "yes", "translated": 1}

    assert report_item_events(update) == [{"add": True, "languages": ["cs"]}]


def test_lists_that_are_not_lists_are_left_out() -> None:
    update = {"add": True, "aggregate_ids": "1--2", "remote_report_item_ids": {"1": 1}, "languages": "cs", "tags": "4", "results": "done"}

    assert report_item_events(update) == [{"add": True}]


# ── lists are capped ──────────────────────────────────────────────────────────────


def test_many_added_news_items_are_announced_in_several_events() -> None:
    ids = list(range(1, 2 * EVENT_IDS_MAX + 51))

    events = report_item_events({"add": True, "report_item_id": 5, "user_id": 9, "aggregate_ids": ids, "remote_report_item_ids": [7]})

    # Every event stands on its own: a client fetches what it names.
    assert [len(event["aggregate_ids"]) for event in events] == [EVENT_IDS_MAX, EVENT_IDS_MAX, 50]
    assert [number for event in events for number in event["aggregate_ids"]] == ids
    assert all((event["add"], event["report_item_id"], event["user_id"]) == (True, 5, 9) for event in events)
    # The short list went out with the first event and is not repeated.
    assert ["remote_report_item_ids" in event for event in events] == [True, False, False]


def test_ids_are_announced_once_and_only_so_many() -> None:
    update = {"add": True, "aggregate_ids": [3, "3", 3, "x", None, *range(10, 10 + 2 * EVENT_IDS_MAX * EVENT_CHUNKS_MAX)]}

    events = report_item_events(update)

    assert len(events) == EVENT_CHUNKS_MAX
    announced = [number for event in events for number in event["aggregate_ids"]]
    assert announced[:3] == [3, 10, 11]
    assert len(announced) == len(set(announced)) == EVENT_IDS_MAX * EVENT_CHUNKS_MAX


def test_an_empty_list_of_added_ids_is_announced_as_it_came() -> None:
    assert report_item_events({"add": True, "aggregate_ids": []}) == [{"add": True, "aggregate_ids": []}]


def test_a_tag_list_too_long_for_an_event_is_left_out_not_cut() -> None:
    # A client replaces the tags it shows with the event's: a cut list would stand for all of them.
    fits = list(range(1, EVENT_TAGS_MAX + 1))

    assert report_item_events({"report_item_id": 5, "tags": fits}) == [{"report_item_id": 5, "tags": fits}]
    assert report_item_events({"report_item_id": 5, "tags": [*fits, EVENT_TAGS_MAX + 1]}) == [{"report_item_id": 5}]


# ── translation results ───────────────────────────────────────────────────────────


def test_translation_results_keep_the_counts_not_the_provider_texts() -> None:
    reason = "HTTP 500 from the AI provider: " + "x" * 2000
    finished = {
        "report_item_id": 5,
        "translated": True,
        "languages": ["cs", "sk"],
        "results": [
            {
                "language": "cs",
                "translated": ["title", "11"],
                "failed": {"12": reason, "title_prefix": reason},
                "skipped_locked": ["13"],
                "skipped_manual": ["14"],
            },
            {"language": "sk", "translated": [], "failed": {"*": reason}, "skipped_locked": [], "skipped_manual": []},
        ],
    }

    (event,) = report_item_events(finished)

    # NewReportItem.vue counts the keys of "failed" and the entries of "skipped_locked".
    assert event["results"] == [
        {"language": "cs", "failed": {"12": "", "title_prefix": ""}, "skipped_locked": ["13"]},
        {"language": "sk", "failed": {"*": ""}, "skipped_locked": []},
    ]
    assert "provider" not in json.dumps(event)
    # No user_id: the GUI tells a finished background job by that.
    assert "user_id" not in event


def test_translation_results_name_only_so_many_fields_and_languages() -> None:
    every_field = [str(number) for number in range(1, 400)]
    results = [{"language": "cs", "failed": dict.fromkeys(every_field, "why"), "skipped_locked": every_field}] * (EVENT_LANGUAGES_MAX + 5)

    (event,) = report_item_events({"translated": True, "results": results})

    assert len(event["results"]) == EVENT_LANGUAGES_MAX
    named = sum(len(result["failed"]) + len(result["skipped_locked"]) for result in event["results"])
    assert named == EVENT_FIELD_KEYS_MAX


class Published:
    """Stands in for sse.SSE: records what would be sent."""

    def __init__(self) -> None:
        """Start with nothing published."""
        self.events: list[tuple[str, object]] = []

    def publish(self, data: object, event: str, channel: str | None = None) -> None:  # noqa: ARG002 - the signature of SSE.publish
        """Record an event."""
        self.events.append((event, data))


@pytest.fixture
def manager() -> SSEManager:
    manager = SSEManager()
    manager.sse = Published()
    return manager


def test_translation_progress_carries_counters_and_a_bounded_result(manager: SSEManager) -> None:
    manager.report_item_translation_progress(
        {
            "report_item_id": 5,
            "user_id": 9,
            "done": 1,
            "total": 2,
            "result": {"language": "cs", "translated": ["title"], "failed": {"12": "the provider said " + "x" * 9000}, "skipped_locked": []},
            "anything": "else",
        },
    )

    result = {"language": "cs", "failed": {"12": ""}, "skipped_locked": []}
    assert manager.sse.events == [
        ("report-item-translation-progress", {"report_item_id": 5, "user_id": 9, "done": 1, "total": 2, "result": result}),
    ]


def test_a_report_update_with_many_ids_is_published_as_several_events(manager: SSEManager) -> None:
    manager.report_item_updated({"add": True, "report_item_id": 5, "aggregate_ids": list(range(1, EVENT_IDS_MAX + 2))})

    assert [(name, len(data["aggregate_ids"])) for name, data in manager.sse.events] == [
        ("report-item-updated", EVENT_IDS_MAX),
        ("report-item-updated", 1),
    ]


# ── events for remote nodes ───────────────────────────────────────────────────────


def test_remote_access_events_list_event_ids_in_bounded_events(manager: SSEManager, monkeypatch: pytest.MonkeyPatch) -> None:
    event_ids = [f"00000000-0000-4000-8000-{number:012d}" for number in range(EVENT_IDS_MAX + 3)]
    monkeypatch.setattr(sse_manager_module.RemoteAccess, "get_relevant_for_news_items", classmethod(lambda _cls, _ids: event_ids))
    monkeypatch.setattr(sse_manager_module.RemoteAccess, "get_relevant_for_report_item", classmethod(lambda _cls, _id: []))

    manager.remote_access_news_items_updated(["source-1"])
    manager.remote_access_report_items_updated(4)
    manager.remote_access_disconnect([event_ids[0], None, "x" * 65, {"not": "an id"}])

    # The listener of a remote node looks for its own event id in each event's list.
    assert manager.sse.events == [
        ("remote_access_news_items_updated", event_ids[:EVENT_IDS_MAX]),
        ("remote_access_news_items_updated", event_ids[EVENT_IDS_MAX:]),
        # Nobody concerned: announced with an empty list, as before.
        ("remote_access_report_items_updated", []),
        ("remote_access_disconnect", [event_ids[0]]),
    ]


# ── no event is longer than the limit ─────────────────────────────────────────────


def _wire_size(event: str, data: object) -> int:
    return len(SSE.format_sse(data, event).encode("utf-8"))


def test_the_longest_event_of_each_kind_fits(manager: SSEManager, monkeypatch: pytest.MonkeyPatch) -> None:
    big = EVENT_INT_MAX
    ids = list(range(big, big - 5000, -1))
    keys = [str(number) for number in ids]
    result = {"language": "cs", "translated": keys, "failed": dict.fromkeys(keys, "x" * 500), "skipped_locked": keys, "skipped_manual": keys}
    languages = ["aa", "ab", "ae", "af", "ak", "am", "an", "ar", "as", "av", "ay", "az", "ba", "be", "bg", "bi", "bm", "bn", "bo", "br"]
    languages += ["bs", "ca", "ce", "ch", "co", "cr", "cs", "cu", "cv", "cy", "da", "de", "dv", "dz", "ee", "el", "en", "eo", "es", "et"]
    # Every key at once and at its longest, as only a made-up request would send them.
    numbers = ("report_item_id", "user_id", "attribute_id", "attribute_group_item_id", "attribute_version")
    everything = {
        **dict.fromkeys((*numbers, "aggregate_id", "remote_report_item_id"), -big),
        **dict.fromkeys(("update", "add", "delete", "completed", "translated"), True),
        "aggregate_ids": ids,
        "remote_report_item_ids": ids,
        "language": "cs",
        "languages": languages,
        "source_language": "en",
        "results": [result] * 200,
        "tags": ids[:EVENT_TAGS_MAX],
        "title": "t" * 5000,
        "title_prefix": "p" * 5000,
        "state_id": 3,
    }
    assert set(everything) == set(sse_manager_module.REPORT_ITEM_EVENT_VALUES)
    manager.report_item_updated(everything)
    manager.report_item_translation_progress({"report_item_id": -big, "user_id": -big, "done": -big, "total": -big, "result": result})
    monkeypatch.setattr(sse_manager_module.RemoteAccess, "get_relevant_for_news_items", classmethod(lambda _cls, _ids: ["i" * 64] * 1000))
    manager.remote_access_news_items_updated(["source-1"])
    manager._lock_acquire = lambda **_kwargs: 1
    manager._lock_release = lambda **_kwargs: 1
    manager.report_item_lock(big, f"{big}:cs", -big)
    manager.report_item_unlock(big, f"{'t' * 32}:cs", -big)

    sizes = [_wire_size(name, data) for name, data in manager.sse.events]

    assert len(sizes) == EVENT_CHUNKS_MAX + 1 + 10 + 2
    assert max(sizes) <= MAX_EVENT_BYTES


# ── SSE.publish ───────────────────────────────────────────────────────────────────


@pytest.fixture
def wire(monkeypatch: pytest.MonkeyPatch) -> types.SimpleNamespace:
    """Replace Redis and the logger: what was sent (decrypted), what was logged."""
    sent: list[str | None] = []
    logged: list[str] = []

    class Redis:
        def publish(self, _channel: str, token: str) -> None:
            sent.append(crypto_manager.decrypt_recent(token.encode(), 60))

    monkeypatch.setattr(sse_module, "redis_client", Redis())
    logger = types.SimpleNamespace(debug=lambda _message: None, error=logged.append, exception=logged.append)
    monkeypatch.setattr(sse_module, "logger", logger)
    return types.SimpleNamespace(sent=sent, logged=logged)


def test_an_event_within_the_limit_is_sent(wire: types.SimpleNamespace) -> None:
    padding = MAX_EVENT_BYTES - len(json.dumps({"event": "report-item-updated", "data": {"text": ""}}))

    SSE().publish({"text": "x" * padding}, event="report-item-updated")

    (message,) = wire.sent
    assert len(message) == MAX_EVENT_BYTES
    assert json.loads(message) == {"event": "report-item-updated", "data": {"text": "x" * padding}}
    assert wire.logged == []


def test_an_event_over_the_limit_is_refused_and_logged(wire: types.SimpleNamespace) -> None:
    padding = MAX_EVENT_BYTES - len(json.dumps({"event": "report-item-updated", "data": {"text": ""}})) + 1

    SSE().publish({"text": "x" * padding}, event="report-item-updated")

    assert wire.sent == []
    (line,) = wire.logged
    assert "report-item-updated" in line
    assert str(MAX_EVENT_BYTES + 1) in line
    # The line says how long the event was, not what it held.
    assert "xxxx" not in line


def test_the_limit_counts_bytes_as_sent(wire: types.SimpleNamespace) -> None:
    # json.dumps escapes non-ASCII text: six bytes for each of these characters.
    SSE().publish({"text": "ž" * 2000}, event="report-item-updated")

    assert wire.sent == []
    assert len(wire.logged) == 1
