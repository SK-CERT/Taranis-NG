"""A vote that comes with a remote node's news item is counted for that item.

``add_remote_news_items`` collected the ids of the items it stored in a set, then read each
item's vote from the incoming list by the item's position in that set. A set has no order of
arrival, and an entry that is skipped (a revision already known) takes no place in it: as a rule
an item got the vote sent with another one.

Core tests run without a database: the items are transient and the queries are replaced.
"""

from __future__ import annotations

import types
from datetime import UTC, datetime

import pytest
from model import news_item as news_item_module
from model.news_item import NewsItem, NewsItemAggregate, NewsItemData, NewsItemVote
from model.tag_cloud import TagCloud

REMOTE = types.SimpleNamespace(id=7, name="partner")


def make_data(name: str, *, version_key: str | None = None) -> NewsItemData:
    return NewsItemData(
        id=f"item-{name}",
        hash=f"hash-{name}",
        title=f"Advisory {name}",
        review="Review",
        source="https://example.com/feed",
        link=f"https://example.com/{name}",
        published="01.09.2026 - 10:00",
        author="Example PSIRT",
        collected=datetime(2026, 9, 1, 10, 0, tzinfo=UTC),
        content="<p>Content</p>",
        osint_source_id=None,
        attributes=[],
        version_key=version_key,
    )


@pytest.fixture
def remote(monkeypatch: pytest.MonkeyPatch) -> types.SimpleNamespace:
    """Run add_remote_news_items; each stored item is shown by one news item, kept by data id."""
    state = types.SimpleNamespace(votes=[], shown={}, stored_by_hash={}, known_hashes=set(), by_version_key={})
    session = types.SimpleNamespace(
        add=lambda row: state.votes.append(row) if isinstance(row, NewsItemVote) else None,
        delete=lambda _row: None,
        commit=lambda: None,
        execute=lambda *_args: None,
    )
    monkeypatch.setattr(news_item_module, "db", types.SimpleNamespace(session=session))
    monkeypatch.setattr(NewsItemData, "find_by_hash", classmethod(lambda _cls, value: state.stored_by_hash.get(value)))
    monkeypatch.setattr(NewsItemData, "hash_known", classmethod(lambda _cls, value: value in state.known_hashes))
    monkeypatch.setattr(NewsItemData, "find_by_version_key", classmethod(lambda _cls, key: state.by_version_key.get(key)))
    monkeypatch.setattr(NewsItemAggregate, "create_new_for_group", classmethod(lambda _cls, _data, _group_id: None))
    monkeypatch.setattr(NewsItemAggregate, "update_status", classmethod(lambda _cls, _aggregate_id: None))
    monkeypatch.setattr(TagCloud, "add_words", classmethod(lambda _cls, _counts: None))
    monkeypatch.setattr(NewsItemVote, "delete_for_remote_node", classmethod(lambda _cls, _item_id, _node_id: 0))

    def news_items_of(_cls: type, data_id: str) -> list:
        number = len(state.shown) + 1
        item = types.SimpleNamespace(id=number, data_id=data_id, relevance=0, likes=0, dislikes=0, news_item_aggregate_id=100 + number)
        return [state.shown.setdefault(data_id, item)]

    monkeypatch.setattr(NewsItem, "get_all_with_data", classmethod(news_items_of))

    def run(*entries: tuple[NewsItemData, int]) -> None:
        items = [data for data, _relevance in entries]
        monkeypatch.setattr(news_item_module, "NewNewsItemDataSchema", lambda **_kwargs: types.SimpleNamespace(load=lambda _payload: items))
        NewsItemAggregate.add_remote_news_items([{"relevance": relevance} for _data, relevance in entries], REMOTE, "group-1")

    state.run = run
    state.counts = lambda data: (state.shown[data.id].likes, state.shown[data.id].dislikes, state.shown[data.id].relevance)
    return state


def test_an_item_gets_its_own_vote_when_an_entry_before_it_is_skipped(remote: types.SimpleNamespace) -> None:
    # The first entry is a revision already stored: skipped. Its dislike is not the second item's.
    known = make_data("known", version_key="key-1")
    remote.by_version_key["key-1"] = make_data("stored", version_key="key-1")
    remote.known_hashes.add(known.hash)
    liked = make_data("liked")

    remote.run((known, -1), (liked, 1))

    assert list(remote.shown) == [liked.id]
    assert remote.counts(liked) == (1, 0, 1)
    (vote,) = remote.votes
    assert (vote.news_item_id, vote.like, vote.dislike, vote.remote_node_id) == (remote.shown[liked.id].id, True, False, REMOTE.id)


def test_every_item_of_a_batch_gets_the_vote_sent_with_it(remote: types.SimpleNamespace) -> None:
    relevances = [1, -1, 0, 1, -1, 0, 1, 1, -1, 0]
    entries = [(make_data(f"n{number}"), relevance) for number, relevance in enumerate(relevances)]

    remote.run(*entries)

    expected = {1: (1, 0, 1), -1: (0, 1, -1), 0: (0, 0, 0)}
    assert [remote.counts(data) for data, _relevance in entries] == [expected[relevance] for relevance in relevances]
    assert len(remote.votes) == sum(1 for relevance in relevances if relevance != 0)


def test_an_item_already_stored_gets_the_vote_sent_with_it(remote: types.SimpleNamespace) -> None:
    # Sent again by the node: the stored item is updated, under its own id.
    stored = make_data("stored")
    again = make_data("again")
    again.hash = stored.hash
    remote.stored_by_hash[stored.hash] = stored
    new = make_data("new")

    remote.run((new, -1), (again, 1))

    assert remote.counts(new) == (0, 1, -1)
    assert remote.counts(stored) == (1, 0, 1)
