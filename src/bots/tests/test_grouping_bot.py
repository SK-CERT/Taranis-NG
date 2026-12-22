"""The grouping bot groups the news items it found the same value in - those, and no others.

It added an item to a group with ``list.extend(str(item_id))``, which adds the characters of
the id: item 4712 joined the group as the items 4, 7, 1 and 2. Core applies a bot's grouping
without a user and without access checks, so unrelated items of any source ended up grouped.
"""

from __future__ import annotations

import collections
import json
import types
from http import HTTPStatus
from typing import TYPE_CHECKING

from bots.grouping_bot import GroupingBot

from bots import grouping_bot

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest


class RecordingLogger:
    """Stand-in for the preset logger: remembers what was logged at each level."""

    def __init__(self) -> None:
        """Start with nothing logged."""
        self.messages: dict[str, list[str]] = collections.defaultdict(list)

    def __getattr__(self, level: str) -> Callable[..., None]:
        """Any level is a method that records its message."""

        def record(message: str = "", *_args: object, **_kwargs: object) -> None:
            self.messages[level].append(str(message))

        return record


def group(monkeypatch: pytest.MonkeyPatch, *aggregates: dict[int, str]) -> tuple[list[list[int]], RecordingLogger]:
    """Run the bot over aggregates given as {news item id: content}; returns the groups it asked core for."""
    answer = [
        {"news_items": [{"id": item_id, "news_item_data": {"content": content}} for item_id, content in aggregate.items()]}
        for aggregate in aggregates
    ]
    asked: list[dict] = []
    monkeypatch.setattr(grouping_bot.CoreApi, "get_news_items_aggregate", lambda _group, _limit: (json.dumps(answer), HTTPStatus.OK))
    monkeypatch.setattr(grouping_bot.CoreApi, "news_items_grouping", lambda data: asked.append(data) or ({}, HTTPStatus.OK))
    bot = GroupingBot()
    bot.preset = types.SimpleNamespace(
        param_key_values={"SOURCE_GROUP": "group-1", "REGULAR_EXPRESSION": r"CVE-\d{4}-\d{4,}", "REFRESH_INTERVAL": "30"},
        logger=RecordingLogger(),
    )
    bot.execute()
    assert all(request["action"] == "GROUP" and all(item["type"] == "ITEM" for item in request["items"]) for request in asked)
    return [[item["id"] for item in request["items"]] for request in asked], bot.preset.logger


def test_two_items_with_the_same_value_are_grouped_by_their_ids(monkeypatch: pytest.MonkeyPatch) -> None:
    groups, logger = group(monkeypatch, {4711: "Patch for CVE-2026-0001 is out.", 4712: "Exploit seen for CVE-2026-0001, update."})

    # Not [4711, 4, 7, 1, 2].
    assert groups == [[4711, 4712]]
    assert logger.messages["exception"] == []


def test_every_item_with_the_value_joins_the_group_and_the_others_stay_out(monkeypatch: pytest.MonkeyPatch) -> None:
    groups, _logger = group(
        monkeypatch,
        {
            10: "About CVE-2026-0001.",
            2051: "More on CVE-2026-0001, with details.",
            30007: "CVE-2026-0001 again",
            4: "Nothing to see here.",
            7: "About CVE-2026-9999 only.",
        },
    )

    assert groups == [[10, 2051, 30007]]


def test_single_digit_ids_group_as_before(monkeypatch: pytest.MonkeyPatch) -> None:
    # The one case the former code got right: a one-character id is its own only character.
    groups, _logger = group(monkeypatch, {3: "CVE-2026-0001", 8: "CVE-2026-0001"})

    assert groups == [[3, 8]]


def test_an_item_holding_the_value_twice_is_not_grouped_with_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    # "(CVE-2026-0001)" and "CVE-2026-0001" are two words with the same finding.
    groups, _logger = group(monkeypatch, {4711: "See (CVE-2026-0001) and CVE-2026-0001 below"})

    assert groups == []


def test_an_item_holding_the_value_twice_is_in_its_group_once(monkeypatch: pytest.MonkeyPatch) -> None:
    groups, _logger = group(monkeypatch, {4711: "See (CVE-2026-0001) and CVE-2026-0001 below", 4712: "CVE-2026-0001"})

    assert sorted(groups[0]) == [4711, 4712]
    assert len(groups) == 1


def test_items_of_different_aggregates_are_grouped_apart(monkeypatch: pytest.MonkeyPatch) -> None:
    groups, _logger = group(
        monkeypatch,
        {101: "CVE-2026-0001", 102: "CVE-2026-0001"},
        {201: "CVE-2026-0002", 202: "CVE-2026-0002", 203: "nothing"},
    )

    assert groups == [[101, 102], [201, 202]]
