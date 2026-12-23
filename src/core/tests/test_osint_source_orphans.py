"""No source is left in no group, and an item nothing shows is not stored.

A group update that dropped a source, or deleting a group, could leave a source in no group at
all. It was still collected: ``create_new_for_all_groups`` looped over no groups, so the item was
shown nowhere, while its data - and hash - were stored. Every later delivery of the item was then
"known" and skipped: the news of such a source was lost for good.

Now a source that loses its last group goes to the default group, a source found in no group is
put there when its next item arrives, and an item that nothing shows is not stored.

Core tests run without a database: groups and sources are stand-ins, the queries are replaced.
"""

from __future__ import annotations

import types
from datetime import UTC, datetime
from http import HTTPStatus

import pytest
from model import news_item as news_item_module
from model import osint_source as osint_source_module
from model.attribute_extraction_rule import AttributeExtractionRule
from model.news_item import NewsItemAggregate, NewsItemAggregateSearchIndex, NewsItemData
from model.osint_source import OSINTSource, OSINTSourceGroup
from model.tag_cloud import TagCloud


class Source:
    """Stands in for an OSINTSource row (hashable: the group update collects sources in a set)."""

    def __init__(self, source_id: str) -> None:
        """Remember the id."""
        self.id = source_id


class Group:
    """Stands in for an OSINTSourceGroup row."""

    def __init__(self, group_id: str, sources: list, *, default: bool = False) -> None:
        """Hold these sources."""
        self.id = group_id
        self.name = group_id
        self.description = ""
        self.default = default
        self.osint_sources = list(sources)


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> types.SimpleNamespace:
    """Sources "a", "b", "c" and the groups holding them: the default group, "news" and "intel"."""
    sources = {source_id: Source(source_id) for source_id in ("a", "b", "c")}
    groups = {
        "default": Group("default", [], default=True),
        "news": Group("news", [sources["a"], sources["b"]]),
        "intel": Group("intel", [sources["b"], sources["c"]]),
    }
    state = types.SimpleNamespace(sources=sources, groups=groups, commits=0)

    def commit() -> None:
        state.commits += 1

    session = types.SimpleNamespace(get=lambda _cls, group_id: groups.get(group_id), delete=lambda group: groups.pop(group.id), commit=commit)
    monkeypatch.setattr(osint_source_module.db, "session", session)

    def groups_of(_cls: type, source_id: str) -> list[Group]:
        return [group for group in groups.values() if any(source.id == source_id for source in group.osint_sources)]

    monkeypatch.setattr(OSINTSourceGroup, "get_for_osint_source", classmethod(groups_of))
    monkeypatch.setattr(OSINTSourceGroup, "get_default", classmethod(lambda _cls: groups.get("default")))
    monkeypatch.setattr(OSINTSource, "find", classmethod(lambda _cls, source_id: sources.get(source_id)))
    # What the request names as the group's sources, as the schema would load it.
    load = lambda data: types.SimpleNamespace(name=data["name"], description="", osint_sources=[sources[i] for i in data["osint_sources"]])  # noqa: E731
    monkeypatch.setattr(osint_source_module, "NewOSINTSourceGroupSchema", lambda: types.SimpleNamespace(load=load))
    monkeypatch.setattr(AttributeExtractionRule, "disable_rules_scoped_only_to", classmethod(lambda _cls, _group_id: None))
    monkeypatch.setattr(NewsItemAggregate, "get_news_items_aggregate_by_source_group", classmethod(lambda _cls, _group_id: []))
    state.members = lambda group_id: sorted(source.id for source in groups[group_id].osint_sources)
    return state


# ── a group lets go of a source ───────────────────────────────────────────────────


def test_a_source_dropped_from_its_only_group_goes_to_the_default_group(world: types.SimpleNamespace) -> None:
    moved, message, status = OSINTSourceGroup.update("news", {"name": "news", "osint_sources": ["b"]})

    assert (message, status) == ("", HTTPStatus.OK)
    assert world.members("news") == ["b"]
    # "a" was in no other group.
    assert world.members("default") == ["a"]
    # Not among the sources the API then moves news out of the default group for.
    assert moved == set()


def test_a_source_dropped_from_one_of_its_groups_stays_out_of_the_default_group(world: types.SimpleNamespace) -> None:
    OSINTSourceGroup.update("news", {"name": "news", "osint_sources": ["a"]})

    # "b" is still in "intel".
    assert world.members("default") == []
    assert world.members("intel") == ["b", "c"]


def test_a_group_emptied_sends_only_its_orphans_to_the_default_group(world: types.SimpleNamespace) -> None:
    OSINTSourceGroup.update("intel", {"name": "intel", "osint_sources": []})

    assert world.members("intel") == []
    assert world.members("default") == ["c"]


def test_a_source_added_to_a_group_still_leaves_the_default_group(world: types.SimpleNamespace) -> None:
    orphan = world.sources["a"]
    world.groups["news"].osint_sources.remove(orphan)
    world.groups["default"].osint_sources.append(orphan)

    moved, _message, _status = OSINTSourceGroup.update("intel", {"name": "intel", "osint_sources": ["a", "b", "c"]})

    assert world.members("default") == []
    assert moved == {orphan}


def test_deleting_a_group_sends_its_orphans_to_the_default_group(world: types.SimpleNamespace) -> None:
    assert OSINTSourceGroup.delete("news") == ("", HTTPStatus.OK)

    assert "news" not in world.groups
    # "a" was only in the deleted group; "b" is still in "intel".
    assert world.members("default") == ["a"]
    assert world.members("intel") == ["b", "c"]


def test_the_default_group_is_still_refused(world: types.SimpleNamespace) -> None:
    assert OSINTSourceGroup.delete("default")[1] == HTTPStatus.BAD_REQUEST
    assert OSINTSourceGroup.update("default", {"name": "x", "osint_sources": []})[2] == HTTPStatus.BAD_REQUEST
    assert world.members("news") == ["a", "b"]


# ── a source that is in no group already ──────────────────────────────────────────


def test_an_orphan_is_adopted_by_the_default_group(world: types.SimpleNamespace) -> None:
    world.groups["news"].osint_sources.remove(world.sources["a"])

    assert OSINTSourceGroup.adopt_orphan("a") is world.groups["default"]
    assert world.members("default") == ["a"]
    # Asked again, it has a group: nothing to do, and no second membership.
    assert OSINTSourceGroup.adopt_orphan("a") is None
    assert world.members("default") == ["a"]


def test_a_source_in_a_group_or_unknown_is_not_adopted(world: types.SimpleNamespace) -> None:
    assert OSINTSourceGroup.adopt_orphan("b") is None
    assert OSINTSourceGroup.adopt_orphan("no-such-source") is None
    assert world.members("default") == []


def test_without_a_default_group_nothing_is_adopted(world: types.SimpleNamespace) -> None:
    world.groups["news"].osint_sources.remove(world.sources["a"])
    del world.groups["default"]

    assert OSINTSourceGroup.adopt_orphan("a") is None


# ── storing an item of a source ───────────────────────────────────────────────────


def make_data(source_id: str | None, item_hash: str = "hash-1") -> NewsItemData:
    return NewsItemData(
        id=f"item-{item_hash}",
        hash=item_hash,
        title="Advisory",
        review="Review",
        source="https://example.com/feed",
        link="https://example.com/advisory",
        published="01.09.2026 - 10:00",
        author="Example PSIRT",
        collected=datetime(2026, 9, 1, 10, 0, tzinfo=UTC),
        content="<p>Content</p>",
        osint_source_id=source_id,
        attributes=[],
    )


@pytest.fixture
def stored(monkeypatch: pytest.MonkeyPatch) -> types.SimpleNamespace:
    """What create_new_for_all_groups and add_news_items hand to the session."""
    added: list = []
    session = types.SimpleNamespace(add=added.append, commit=lambda: None, execute=lambda *_args: None)
    monkeypatch.setattr(news_item_module, "db", types.SimpleNamespace(session=session))
    monkeypatch.setattr(NewsItemAggregateSearchIndex, "prepare", classmethod(lambda _cls, _aggregate, **_kw: None))
    return types.SimpleNamespace(
        added=added,
        data=lambda: [row for row in added if isinstance(row, NewsItemData)],
        shown_in=lambda: [row.osint_source_group_id for row in added if isinstance(row, NewsItemAggregate)],
    )


def test_an_item_is_shown_in_every_group_of_its_source(world: types.SimpleNamespace, stored: types.SimpleNamespace) -> None:
    assert NewsItemAggregate.create_new_for_all_groups(make_data("b")) is True

    assert sorted(stored.shown_in()) == ["intel", "news"]
    assert world.members("default") == []


def test_the_item_of_an_orphaned_source_puts_it_into_the_default_group(world: types.SimpleNamespace, stored: types.SimpleNamespace) -> None:
    world.groups["news"].osint_sources.remove(world.sources["a"])

    assert NewsItemAggregate.create_new_for_all_groups(make_data("a")) is True

    assert stored.shown_in() == ["default"]
    assert world.members("default") == ["a"]


@pytest.mark.parametrize("source_id", ["no-such-source", None])
def test_an_item_no_group_can_show_creates_nothing(world: types.SimpleNamespace, stored: types.SimpleNamespace, source_id: object) -> None:
    assert NewsItemAggregate.create_new_for_all_groups(make_data(source_id)) is False

    assert stored.added == []
    assert world.members("default") == []


@pytest.fixture
def ingest(monkeypatch: pytest.MonkeyPatch, stored: types.SimpleNamespace) -> types.SimpleNamespace:
    """Run add_news_items on transient items, as the collectors' endpoint does."""
    stored.collected = []
    monkeypatch.setattr(NewsItemData, "hash_known", classmethod(lambda _cls, _value: False))
    monkeypatch.setattr(TagCloud, "add_words", classmethod(lambda _cls, _counts: None))
    monkeypatch.setattr(OSINTSource, "update_collected", classmethod(lambda _cls, source_id: stored.collected.append(source_id)))

    def run(*items: NewsItemData) -> set:
        schema = types.SimpleNamespace(load=lambda _payload: list(items))
        monkeypatch.setattr(news_item_module, "NewNewsItemDataSchema", lambda **_kwargs: schema)
        return NewsItemAggregate.add_news_items([{} for _ in items], source_ids={"a", "b", "c"})

    stored.run = run
    return stored


def test_a_batch_shows_an_orphaned_source_s_item_in_the_default_group(world: types.SimpleNamespace, ingest: types.SimpleNamespace) -> None:
    world.groups["news"].osint_sources.remove(world.sources["a"])
    item = make_data("a")

    assert ingest.run(item) == {"a"}

    assert ingest.data() == [item]
    assert ingest.shown_in() == ["default"]
    assert ingest.collected == ["a"]


@pytest.mark.usefixtures("world")
def test_a_batch_does_not_store_an_item_nothing_shows(ingest: types.SimpleNamespace) -> None:
    # No group can take the first: its hash must not be stored, or it would count as known
    # from then on and never be shown. The second is stored as ever.
    lost = make_data("no-such-source", "hash-lost")
    kept = make_data("b", "hash-kept")

    assert ingest.run(lost, kept) == {"b"}

    assert ingest.data() == [kept]
    assert sorted(ingest.shown_in()) == ["intel", "news"]
    assert ingest.collected == ["b"]
