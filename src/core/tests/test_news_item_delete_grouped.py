"""Deleting a grouped news item deletes all of its news items, not every other one.

``NewsItemAggregate.delete`` and the DELETE group action removed news items from the list they
were walking: each removal moved the rest up, and the walk skipped the next one. Of N grouped
news items floor(N/2) stayed, and the API answered success.

The database is replaced by stand-ins; a plain list skips the same way as the ORM's.
"""

from __future__ import annotations

import types
from http import HTTPStatus

import pytest
from model import news_item as news_item_model
from model.news_item import NewsItem, NewsItemAggregate

USER = types.SimpleNamespace(id=7)


class Aggregate:
    """Stands in for a NewsItemAggregate: hashable, as the group action collects them in a set."""

    def __init__(self, aggregate_id: int, item_ids: list[int]) -> None:
        """Hold news items with these ids."""
        self.id = aggregate_id
        self.news_items = [types.SimpleNamespace(id=item_id, news_item_aggregate_id=aggregate_id) for item_id in item_ids]


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> types.SimpleNamespace:
    """Aggregates by id, the news items the user may not change, and what was deleted."""
    state = types.SimpleNamespace(aggregates={}, protected=set(), deleted=[], updated=[], commits=0)

    def commit() -> None:
        state.commits += 1

    monkeypatch.setattr(news_item_model.db, "session", types.SimpleNamespace(commit=commit))
    monkeypatch.setattr(NewsItemAggregate, "find", classmethod(lambda _cls, aggregate_id: state.aggregates.get(aggregate_id)))
    monkeypatch.setattr(NewsItemAggregate, "action_allowed", classmethod(lambda _cls, _items: True))
    monkeypatch.setattr(NewsItemAggregate, "update_status", classmethod(lambda _cls, aggregate_id: state.updated.append(aggregate_id)))
    monkeypatch.setattr(NewsItemAggregate, "update_aggregates", classmethod(lambda _cls, done: state.updated.extend(a.id for a in done)))
    monkeypatch.setattr(NewsItem, "allowed_with_acl", classmethod(lambda _cls, item_id, _user, **_kw: item_id not in state.protected))
    monkeypatch.setattr(NewsItem, "delete_only", classmethod(lambda _cls, news_item: state.deleted.append(news_item.id)))

    def find_item(_cls: type, item_id: int) -> types.SimpleNamespace:
        return next(item for aggregate in state.aggregates.values() for item in aggregate.news_items if item.id == item_id)

    monkeypatch.setattr(NewsItem, "find", classmethod(find_item))
    return state


def _aggregate(world: types.SimpleNamespace, aggregate_id: int, item_ids: list[int]) -> Aggregate:
    world.aggregates[aggregate_id] = Aggregate(aggregate_id, item_ids)
    return world.aggregates[aggregate_id]


@pytest.mark.parametrize("count", [1, 2, 3, 4, 5, 8])
def test_deleting_an_aggregate_deletes_every_news_item_in_it(world: types.SimpleNamespace, count: int) -> None:
    aggregate = _aggregate(world, 3, list(range(1, count + 1)))

    assert NewsItemAggregate.delete(3, USER) == ("success", HTTPStatus.OK)

    assert aggregate.news_items == []
    assert world.deleted == list(range(1, count + 1))
    assert world.updated == [3]


def test_deleting_an_aggregate_keeps_the_news_items_the_user_may_not_change(world: types.SimpleNamespace) -> None:
    aggregate = _aggregate(world, 3, [1, 2, 3, 4, 5])
    world.protected = {2, 3}

    NewsItemAggregate.delete(3, USER)

    assert [item.id for item in aggregate.news_items] == [2, 3]
    assert world.deleted == [1, 4, 5]


@pytest.mark.parametrize("count", [1, 2, 3, 4, 5, 8])
def test_the_delete_group_action_deletes_every_news_item_of_an_aggregate(world: types.SimpleNamespace, count: int) -> None:
    grouped = _aggregate(world, 3, list(range(1, count + 1)))
    other = _aggregate(world, 4, [21, 22, 23])

    response = NewsItemAggregate.group_action_delete({"items": [{"type": "AGGREGATE", "id": 3}, {"type": "ITEM", "id": 22}]}, USER)

    assert response == ("", HTTPStatus.OK)
    assert grouped.news_items == []
    # A single news item named on its own leaves its aggregate with the others.
    assert [item.id for item in other.news_items] == [21, 23]
    assert world.deleted == [*range(1, count + 1), 22]
    assert sorted(world.updated) == [3, 4]


def test_the_delete_group_action_keeps_the_news_items_the_user_may_not_change(world: types.SimpleNamespace) -> None:
    grouped = _aggregate(world, 3, [1, 2, 3, 4])
    world.protected = {1, 4}

    NewsItemAggregate.group_action_delete({"items": [{"type": "AGGREGATE", "id": 3}]}, USER)

    assert [item.id for item in grouped.news_items] == [1, 4]
    assert world.deleted == [2, 3]
