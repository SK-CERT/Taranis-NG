"""News item model."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection

    from model.remote import RemoteNode
    from model.user import User
    from sqlalchemy.orm import Query

import base64
import hashlib
import uuid
from collections import Counter
from datetime import datetime, timedelta
from http import HTTPStatus

from managers.db_manager import db
from managers.log_manager import logger
from marshmallow import fields, post_load
from model.acl_entry import ACLEntry
from model.attribute_extraction_rule import AttributeExtractionRule
from model.osint_source import OSINTSource, OSINTSourceGroup
from model.tag_cloud import TagCloud
from shared.attribute_extraction import ExtractionRule, extract_attributes
from shared.common import TZ, sanitize_content_html, smart_truncate, strip_html
from shared.schema.acl_entry import ItemType
from shared.schema.news_item import (
    NewsItemAggregateSchema,
    NewsItemAttributeSchema,
    NewsItemDataSchema,
    NewsItemDataVersionSchema,
    NewsItemRemoteSchema,
    NewsItemSchema,
)
from sqlalchemy import and_, func, or_, orm, text, tuple_

# Attribute keys that describe one revision of a versioned item rather than the item. When a
# newer revision arrives these are replaced, not merged, so an item never shows two TLP labels
# or the integrity result of a revision it no longer holds.
VERSION_SCOPED_ATTRIBUTE_KEYS = frozenset({"TLP", "CSAF_HASH", "CSAF_SIGNATURE"})

# The format collectors write `published` in (see NewsItemData).
PUBLISHED_FORMAT = "%d.%m.%Y - %H:%M"


def _published_datetime(published: str | None) -> datetime | None:
    """Read a `published` value as a date, or None when it is not in the collectors' format.

    Args:
        published (str | None): The stored or incoming `published` string.

    Returns:
        The parsed date, or None.
    """
    if not published:
        return None
    try:
        return datetime.strptime(published.strip(), PUBLISHED_FORMAT)  # noqa: DTZ007 - both sides are compared naive
    except ValueError:
        return None


def _ingest_lock_ids(news_items_data: list[NewsItemData]) -> list[int]:
    """Advisory lock keys for the identities a batch stores: its hashes and version keys.

    Derived here rather than in SQL, and sorted, so every batch takes its locks in one order.

    Args:
        news_items_data (list[NewsItemData]): The items of the batch.

    Returns:
        The distinct lock keys, in ascending order.
    """
    identities = {f"hash:{item.hash}" for item in news_items_data if item.hash}
    identities |= {f"version:{item.version_key}" for item in news_items_data if item.version_key}
    return sorted(
        {int.from_bytes(hashlib.sha256(f"taranis-ingest:{identity}".encode()).digest()[:8], "big", signed=True) for identity in identities},
    )


class NewsItemAttribute(db.Model):
    """News item attribute model.

    Attributes:
        id (int): ID
        key (str): Key
        value (str): Value
        binary_mime_type (str): Binary MIME type
        binary_data (bytes): Binary data
        created (datetime): Created
        remote_node_id (int): Remote node ID
        remote_user (str): Remote user
    """

    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(), nullable=False)
    value = db.Column(db.String(), nullable=False)
    binary_mime_type = db.Column(db.String())
    binary_data = orm.deferred(db.Column(db.LargeBinary))
    created = db.Column(db.DateTime, default=datetime.now)

    remote_node_id = db.Column(db.Integer, db.ForeignKey("remote_node.id"), nullable=True)
    remote_user = db.Column(db.String())

    def __init__(self, key: str, value: str, binary_mime_type: str, binary_value: str | None = None) -> None:
        """Initialize news item attribute."""
        self.id = None
        self.key = key
        self.value = value
        self.binary_mime_type = binary_mime_type
        self.binary_data = base64.b64decode(binary_value) if binary_value else None

    @classmethod
    def find(cls, attribute_id: int) -> NewsItemAttribute:
        """Find news item attribute.

        Args:
            attribute_id: Attribute ID
        Returns:
            News item attribute
        """
        return db.session.get(cls, attribute_id)


class NewNewsItemAttributeSchema(NewsItemAttributeSchema):
    """New news item attribute schema."""

    @post_load
    def make(self, data: dict, **kwargs) -> NewsItemAttribute:  # noqa: ANN003, ARG002
        """Make news item attribute.

        Args:
            data: Data to make news item attribute from
            **kwargs: Additional arguments.

        Returns:
            News item attribute
        """
        return NewsItemAttribute(**data)


def news_item_acl_conditions() -> list:
    """The ACL entries that govern a news item, for a query joined to its data, source and aggregate.

    Those of its OSINT source and the source's collector; for an item without a source - entered
    by hand, or its source deleted - those of the group its aggregate is in.

    Returns:
        list: Join conditions for ``ACLEntry``, to be OR-ed.
    """
    return [
        and_(NewsItemData.osint_source_id == ACLEntry.item_id, ACLEntry.item_type == ItemType.OSINT_SOURCE),
        and_(OSINTSource.collector_id == ACLEntry.item_id, ACLEntry.item_type == ItemType.COLLECTOR),
        and_(
            NewsItemData.osint_source_id.is_(None),
            NewsItemData.remote_source.is_(None),
            NewsItemAggregate.osint_source_group_id == ACLEntry.item_id,
            ACLEntry.item_type == ItemType.OSINT_SOURCE_GROUP,
        ),
    ]


class NewsItemData(db.Model):
    """News item data model.

    Attributes:
        id (int): News item data ID
        hash (str): News item data hash
        title (str): News item title
        review (str): News item review
        source (str): News item source
        link (str): News item link
        published (str): News item published
        updated (datetime): News item updated
        attributes (list[NewsItemAttribute]): News item attributes
        osint_source_id (str): OSINT source ID
        remote_source (str): Remote source
    """

    id = db.Column(db.String(64), primary_key=True)
    # Looked up for every item a collector sends, to skip the ones already stored.
    hash = db.Column(db.String(), index=True)

    title = db.Column(db.String())
    review = db.Column(db.String())
    author = db.Column(db.String())
    source = db.Column(db.String())
    link = db.Column(db.String())
    language = db.Column(db.String())
    content = db.Column(db.String())

    # The dashboard counts and lists items by when they were collected.
    collected = db.Column(db.DateTime, index=True)
    published = db.Column(db.String())
    updated = db.Column(db.DateTime)

    attributes = db.relationship("NewsItemAttribute", secondary="news_item_data_news_item_attribute", lazy="selectin")

    osint_source_id = db.Column(db.String, db.ForeignKey("osint_source.id"), nullable=True)
    osint_source = db.relationship("OSINTSource")
    remote_source = db.Column(db.String())

    # An item a user typed in Assess has no OSINT source: it goes straight into the group they
    # chose. `entered_by` (their name when they entered it) marks it as such; the user row may
    # go later. `source_label` keeps the name of a source that was removed by a migration.
    entered_by = db.Column(db.String(), nullable=True)
    entered_by_user_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    source_label = db.Column(db.String(), nullable=True)

    # Versioned items (e.g. CSAF advisories) carry the provider's label for the revision held
    # here, and a key shared by every revision of the item. A newer revision updates this row
    # in place; the one it replaces moves to `versions`. Both stay NULL for other items.
    version = db.Column(db.String())
    version_key = db.Column(db.String())
    versions = db.relationship(
        "NewsItemDataVersion",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="select",
        order_by="desc(NewsItemDataVersion.superseded), desc(NewsItemDataVersion.id)",
    )

    # Partial, because most items have no version key: the index then only holds the few
    # that do, on what is the largest table.
    __table_args__ = (
        db.Index(
            "ix_news_item_data_version_key",
            "version_key",
            postgresql_where=db.text("version_key IS NOT NULL"),
        ),
    )

    def __init__(
        self,
        id: str,  # noqa: A002
        hash: str,  # noqa: A002
        title: str,
        review: str,
        source: str,
        link: str,
        published: str,
        author: str,
        collected: datetime,
        content: str,
        osint_source_id: str,
        attributes: list[NewsItemAttribute],
        version: str | None = None,
        version_key: str | None = None,
        resurface: bool = True,
    ) -> None:
        """Initialize news item data."""
        if id is None:
            self.id = str(uuid.uuid4())
        else:
            self.id = id
        self.hash = hash
        self.title = title
        self.review = review
        self.source = source
        self.link = link
        self.published = published
        self.author = author
        self.collected = collected
        self.content = content
        self.attributes = attributes
        self.osint_source_id = osint_source_id
        self.entered_by = None
        self.entered_by_user_id = None
        self.source_label = None
        self.version = version
        self.version_key = version_key
        # Not stored: how an incoming revision is to be handled when it replaces a stored one
        # (see NewsItemAggregate._add_new_version). Items loaded from the database lack it.
        self.resurface = resurface
        self.updated = datetime.now(TZ)

    @property
    def content_plaintext(self) -> str:
        """Return plain text version of content.

        Parsed once per content value: storing an item reads it for the search index of every
        group showing the item and for the tag cloud, and a large item takes a while to parse.
        """
        content = self.content or ""
        cached = getattr(self, "_content_plaintext", None)
        if cached is None or cached[0] != content:
            cached = (content, strip_html(content) if content else "")
            self._content_plaintext = cached
        return cached[1]

    @property
    def osint_source_name(self) -> str:
        """Return the current source name or the saved name of a removed source."""
        if self.osint_source:
            return self.osint_source.name
        return self.source_label or ""

    @property
    def osint_source_type(self) -> str:
        """Return OSINT source collector type."""
        return self.osint_source.collector.name if self.osint_source and self.osint_source.collector else ""

    @classmethod
    def allowed_with_acl(cls, news_item_data_id: str, user: User, see: bool, access: bool, modify: bool) -> bool:
        """Check if user is allowed to access news item data.

        Args:
            news_item_data_id: News item data ID
            user: User
            see: See permission
            access: Access permission
            modify: Modify permission
        Returns:
            True if user is allowed to access news item data, False otherwise
        """
        news_item_data = db.session.get(cls, news_item_data_id)
        if news_item_data is None:
            # An ID that does not resolve is not "allowed" - returning False lets
            # the caller answer 401/404 instead of raising AttributeError below.
            return False
        if news_item_data.remote_source is not None:
            return True
        query = db.session.query(NewsItemData.id).distinct().group_by(NewsItemData.id).filter(NewsItemData.id == news_item_data_id)

        # LEFT JOINs: an item entered by hand (or whose source was deleted) has no source; its
        # group's ACL stands in for the source's.
        query = query.outerjoin(OSINTSource, NewsItemData.osint_source_id == OSINTSource.id)
        query = query.outerjoin(NewsItem, NewsItem.news_item_data_id == NewsItemData.id)
        query = query.outerjoin(NewsItemAggregate, NewsItemAggregate.id == NewsItem.news_item_aggregate_id)

        query = query.outerjoin(ACLEntry, or_(*news_item_acl_conditions()))

        query = ACLEntry.apply_query(query, user, see, access, modify)

        return query.scalar() is not None

    @classmethod
    def find_data_attribute(cls, news_item_data_id: str, attribute_id: int | str) -> NewsItemAttribute | None:
        """Find a binary attribute only within its owning news item data.

        A bare attribute ID is not trusted: the lookup succeeds only when the
        attribute belongs to the named news item data, mirroring
        ``ReportItem.find_attachment`` for the report side.

        Args:
            news_item_data_id: News item data ID
            attribute_id: Attribute ID

        Returns:
            The matching attribute, or None when the pair does not exist.
        """
        news_item_data = db.session.get(cls, news_item_data_id)
        if news_item_data is None:
            return None
        for attribute in news_item_data.attributes:
            if str(attribute.id) == str(attribute_id):
                return attribute
        return None

    @classmethod
    def identical(cls, hash_string: str) -> bool:
        """Check if news item data is identical.

        Args:
            hash_string (str): Hash string
        Returns:
            True if news item data is identical, False otherwise
        """
        return db.session.query(db.exists().where(NewsItemData.hash == hash_string)).scalar()

    @classmethod
    def find_by_hash(cls, hash_string: str) -> NewsItemData | None:
        """Find news item data by hash.

        Args:
            hash_string (str): Hash string
        Returns:
            News item data
        """
        return cls.query.filter(NewsItemData.hash == hash_string).first()

    @classmethod
    def find_by_version_key(cls, version_key: str, source_ids: Collection[str] | None = None) -> NewsItemData | None:
        """Find the item holding a revision of the given versioned item.

        Ordered, so that if two sources ever raced and both inserted the same key, every later
        revision keeps landing on the same, oldest, row.

        Args:
            version_key (str): Identity shared by every revision of the item.
            source_ids (Collection[str] | None): Only items of these sources; None: any source.

        Returns:
            The news item data, or None when no revision of it is stored yet.
        """
        query = cls.query.filter(NewsItemData.version_key == version_key)
        if source_ids is not None:
            query = query.filter(NewsItemData.osint_source_id.in_(list(source_ids)))
        return query.order_by(NewsItemData.collected, NewsItemData.id).first()

    @classmethod
    def hash_known(cls, hash_string: str) -> bool:
        """Check whether a revision with this hash is stored, as the current one or in history.

        Checking history too means an older revision sent again - by a second source, or a
        feed that lists it once more - is recognised rather than taken for a new one.

        Args:
            hash_string (str): Hash string

        Returns:
            True when the hash belongs to a stored revision.
        """
        if cls.identical(hash_string):
            return True
        return db.session.query(db.exists().where(NewsItemDataVersion.hash == hash_string)).scalar()

    def holds_revision(self, hash_string: str) -> bool:
        """Check whether this item holds the revision with this hash, as its current one or in history.

        Reads the history through the relationship, so a revision this batch has just moved there
        counts too.

        Args:
            hash_string (str): Hash string

        Returns:
            True when this item already holds that revision.
        """
        return self.hash == hash_string or any(version.hash == hash_string for version in self.versions)

    @classmethod
    def lock_identities(cls, news_items_data: list[NewsItemData]) -> None:
        """Make batches that carry the same item wait for each other until they commit.

        Storing checks that an item's hash, or its version key, is unknown and then inserts it.
        A batch commits only once it is complete, and nothing in the database forbids a second
        row, so two batches carrying the same new item - two sources of one feed, or a chunk sent
        again while core is still storing it - would both store it. A transaction-level advisory
        lock per hash and version key makes the second batch wait, then find the item. The locks
        are taken in one sorted pass, so batches never wait on each other in a cycle.

        Args:
            news_items_data (list[NewsItemData]): The items of the batch.
        """
        lock_ids = _ingest_lock_ids(news_items_data)
        if lock_ids:
            db.session.execute(
                text("SELECT pg_advisory_xact_lock(lock_id) FROM unnest(CAST(:lock_ids AS bigint[])) AS lock_id"),
                {"lock_ids": lock_ids},
            )

    def is_newer(self, incoming: NewsItemData) -> bool:
        """Check whether an incoming revision may replace the one stored here.

        Revisions are ordered by their publication date, not by their version labels, which
        providers write in different schemes (`3`, `1.2.0`). A revision dated before the stored
        one arrived late and must not overwrite it. When either date cannot be read, the
        incoming revision is taken: it was sent because it changed.

        Args:
            incoming (NewsItemData): The revision that just arrived.

        Returns:
            False only when the incoming revision is known to be older.
        """
        current = _published_datetime(self.published)
        candidate = _published_datetime(incoming.published)
        if current is None or candidate is None:
            return True
        return candidate >= current

    def is_same_revision(self, incoming: NewsItemData) -> bool:
        """Check whether an incoming copy is the revision stored here, published again.

        The version label names a revision. Providers republish a document without a new one:
        Red Hat moves the date of its "Last generated version" every few hours. Such a copy is
        the same revision, not a newer one. Without labels on both sides this cannot be told.

        Args:
            incoming (NewsItemData): The copy that just arrived.

        Returns:
            True when both carry the same version label.
        """
        return bool(self.version) and self.version == incoming.version

    def apply_new_version(self, incoming: NewsItemData, *, merge_attributes: bool = True, keep_current: bool = True) -> None:
        """Replace the revision held here with a newer one, keeping the current one as history.

        Args:
            incoming (NewsItemData): The newer revision. It is not stored itself: its fields
                are copied onto this row, so everything that points here keeps doing so.
            merge_attributes (bool): Merge the incoming attributes into these. The remote path
                replaces a node's own attributes instead, so it merges nothing here.
            keep_current (bool): Keep the revision held now as history. A newer copy of the same
                revision replaces it without: history would only repeat it.
        """
        if keep_current:
            self.versions.append(NewsItemDataVersion.snapshot(self))
        for field in ("hash", "version", "title", "review", "content", "link", "published", "author", "collected", "source"):
            setattr(self, field, getattr(incoming, field))
        self.updated = datetime.now(TZ)
        if merge_attributes:
            self._merge_attributes_of_version(incoming.attributes or [])

    def _merge_attributes_of_version(self, incoming_attributes: list[NewsItemAttribute]) -> None:
        """Merge the attributes of a newer revision into the ones stored.

        Attributes describing a single revision (VERSION_SCOPED_ATTRIBUTE_KEYS) are dropped, so
        the item never shows the TLP or integrity result of two revisions at once. Every other
        attribute stays: an attribute added by a user cannot be told apart from one added by
        the collector, and losing the user's would be worse than keeping a stale one.

        Args:
            incoming_attributes (list[NewsItemAttribute]): The attributes of the newer revision.
        """
        existing = set()
        for attribute in self.attributes[:]:
            if attribute.key in VERSION_SCOPED_ATTRIBUTE_KEYS:
                self.attributes.remove(attribute)
                if orm.object_session(attribute) is not None:
                    db.session.delete(attribute)
            else:
                existing.add((attribute.key, attribute.value))
        for attribute in incoming_attributes:
            if (attribute.key, attribute.value) not in existing:
                existing.add((attribute.key, attribute.value))
                self.attributes.append(attribute)

    @classmethod
    def count_all(cls) -> int:
        """Count all news items.

        Returns:
            Number of news items
        """
        return cls.query.count()

    @classmethod
    def count_collected_by_day(cls, number_of_days: int = 7) -> list[dict[str, int | str]]:
        """Count collected news items for each of the most recent calendar days.

        Empty days are included so dashboard clients can render a stable time series.

        Args:
            number_of_days: Number of calendar days to include, ending today.

        Returns:
            Daily ISO dates and their collected news item counts.
        """
        days = max(1, number_of_days)
        today = datetime.now(TZ).date()
        first_day = today - timedelta(days=days - 1)
        collected_day = func.date(cls.collected)

        rows = (
            db.session.query(collected_day.label("collected_day"), func.count(cls.id).label("item_count"))
            .filter(cls.collected.isnot(None), collected_day >= first_day)
            .group_by(collected_day)
            .all()
        )
        counts = {str(day): int(item_count) for day, item_count in rows}

        return [
            {
                "date": (first_day + timedelta(days=offset)).isoformat(),
                "count": counts.get((first_day + timedelta(days=offset)).isoformat(), 0),
            }
            for offset in range(days)
        ]

    @classmethod
    def latest_collected(cls) -> str:
        """Get latest collected news item.

        Returns:
            Latest collected news item
        """
        news_item_data = cls.query.order_by(db.desc(NewsItemData.collected)).limit(1).all()
        if len(news_item_data) > 0:
            return news_item_data[0].collected.strftime("%d.%m.%Y - %H:%M")
        return ""

    @classmethod
    def get_all_news_items_data(cls, limit: str) -> dict:
        """Get all news items data.

        Args:
            limit (str): Limit
        Returns:
            All news items data
        """
        limit = datetime.strptime(limit, "%d.%m.%Y - %H:%M").replace(tzinfo=TZ)
        news_items_data = cls.query.filter(cls.collected >= limit).all()
        news_items_data_schema = NewsItemDataSchema(many=True)
        return news_items_data_schema.dump(news_items_data)

    @classmethod
    def attribute_value_identical(cls, news_item_data_id: int, value: str) -> bool:
        """Check if attribute value is identical.

        Args:
            news_item_data_id (int): ID
            value (str): Value
        Returns:
            True if attribute value is identical, False otherwise
        """
        return (
            NewsItemAttribute.query.join(NewsItemDataNewsItemAttribute)
            .join(NewsItemData)
            .filter(NewsItemData.id == news_item_data_id)
            .filter(NewsItemAttribute.value == value)
            .scalar()
        )

    @classmethod
    def update_news_item_attributes(cls, news_item_id: int, attributes: list[NewsItemAttribute]) -> None:
        """Update news item attributes.

        Args:
            news_item_id (int): News item ID
            attributes (list[NewsItemAttribute]): Attributes
        """
        news_item = cls.query.filter_by(id=news_item_id).first()

        attributes_schema = NewNewsItemAttributeSchema(many=True)
        attributes = attributes_schema.load(attributes)

        for attribute in attributes:
            if not cls.attribute_value_identical(news_item_id, attribute.value):
                news_item.attributes.append(attribute)
                db.session.commit()

    @classmethod
    def get_for_sync(cls, last_synced: datetime, osint_sources: list[OSINTSource]) -> tuple[dict, datetime]:
        """Get news items for sync.

        Args:
            last_synced (datetime): Last synced
            osint_sources (list[OSINTSource]): OSINT sources
        Returns:
            News items for sync
        """
        osint_source_ids = set()
        for osint_source in osint_sources:
            osint_source_ids.add(osint_source.id)

        last_sync_time = datetime.now(TZ)
        query = cls.query.filter(
            NewsItemData.updated >= last_synced,
            NewsItemData.updated <= last_sync_time,
            NewsItemData.osint_source_id.in_(osint_source_ids),
        )

        news_items = query.all()
        news_item_remote_schema = NewsItemRemoteSchema(many=True)
        for news_item in news_items:
            total_relevance = NewsItem.get_total_relevance(news_item.id)
            if total_relevance > 0:
                news_item.relevance = 1
            elif total_relevance < 0:
                news_item.relevance = -1
            else:
                news_item.relevance = 0

        items = news_item_remote_schema.dump(news_items)

        return items, last_sync_time


class NewsItemDataVersion(db.Model):
    """A revision of a versioned news item that a newer revision has replaced.

    The current revision lives in NewsItemData itself, so everything pointing at the item -
    aggregates, votes, reports - follows it to each new revision. This table only keeps the
    ones it replaced, as full copies, for the history shown in the GUI.

    Attributes:
        id (int): ID
        news_item_data_id (str): The item this was a revision of
        hash (str): Hash of this revision, so it is recognised if it is ever sent again
        version (str): The provider's label for this revision
        superseded (datetime): When a newer revision replaced it
    """

    id = db.Column(db.Integer, primary_key=True)
    news_item_data_id = db.Column(db.String(64), db.ForeignKey("news_item_data.id", ondelete="CASCADE"), nullable=False, index=True)
    hash = db.Column(db.String(), index=True)
    version = db.Column(db.String())

    title = db.Column(db.String())
    review = db.Column(db.String())
    author = db.Column(db.String())
    source = db.Column(db.String())
    link = db.Column(db.String())
    content = db.Column(db.String())
    published = db.Column(db.String())
    collected = db.Column(db.DateTime)
    superseded = db.Column(db.DateTime)

    # Read by NewsItemDataVersionSchema: a stored revision is never the current one.
    current = False

    @classmethod
    def snapshot(cls, news_item_data: NewsItemData) -> NewsItemDataVersion:
        """Copy the revision an item holds now, before a newer one replaces it.

        Args:
            news_item_data (NewsItemData): The item about to receive a newer revision.

        Returns:
            The copy, not yet added to the item's history.
        """
        version = cls()
        for field in ("hash", "version", "title", "review", "author", "source", "link", "content", "published", "collected"):
            setattr(version, field, getattr(news_item_data, field))
        version.superseded = datetime.now(TZ)
        return version


class NewNewsItemDataSchema(NewsItemDataSchema):
    """New news item data schema.

    Attributes:
        attributes: News item attributes
    """

    attributes = fields.Nested(NewNewsItemAttributeSchema, many=True)

    @post_load
    def make(self, data: dict, **kwargs) -> NewsItemData:  # noqa: ANN003, ARG002
        """Make news item data.

        Args:
            data: Data to make news item data from
            **kwargs: Additional arguments.

        Returns:
            News item data
        """
        return NewsItemData(**data)


class NewsItem(db.Model):
    """News item model.

    Attributes:
        id: News item ID
        read: Read
        important: Important
        likes: Likes
        dislikes: Dislikes
        relevance: Relevance
        news_item_data_id: News item data ID
        news_item_data: News item data
        news_item_aggregate_id: News item aggregate ID
    """

    id = db.Column(db.Integer, primary_key=True)

    read = db.Column(db.Boolean, default=False)
    important = db.Column(db.Boolean, default=False)

    likes = db.Column(db.Integer, default=0)
    dislikes = db.Column(db.Integer, default=0)
    relevance = db.Column(db.Integer, default=0)

    news_item_data_id = db.Column(db.String, db.ForeignKey("news_item_data.id"), index=True)
    news_item_data = db.relationship("NewsItemData", lazy="selectin")

    news_item_aggregate_id = db.Column(db.Integer, db.ForeignKey("news_item_aggregate.id"), index=True)

    @classmethod
    def find(cls, news_item_id: int) -> NewsItem:
        """Find news item.

        Args:
            news_item_id (int): News item ID
        Returns:
            News item
        """
        return db.session.get(cls, news_item_id)

    @classmethod
    def get_all_with_data(cls, news_item_data_id: int) -> list[NewsItem]:
        """Get all news items with data.

        Args:
            news_item_data_id (int): News item data ID
        Returns:
            All news items with data
        """
        return cls.query.filter_by(news_item_data_id=news_item_data_id).all()

    @classmethod
    def get_detail_json(cls, news_item_data_id: int) -> dict:
        """Get news item detail JSON.

        Args:
            news_item_data_id (int): News item data ID
        Returns:
            News item detail JSON
        """
        news_item = db.session.get(cls, news_item_data_id)
        news_item_schema = NewsItemSchema()
        return news_item_schema.dump(news_item)

    @classmethod
    def get_versions_json(cls, news_item_id: int) -> dict:
        """List every revision of a news item, newest first.

        The current revision comes first, from the item itself, followed by the ones it
        replaced, so the GUI can show one tab per revision the same way.

        Args:
            news_item_id (int): News item ID
        Returns:
            {"items": [...]}, empty when the item does not exist.
        """
        news_item = db.session.get(cls, news_item_id)
        if news_item is None or news_item.news_item_data is None:
            return {"items": []}
        data = news_item.news_item_data
        schema = NewsItemDataVersionSchema()
        current = {
            "id": None,
            "version": data.version,
            "title": data.title,
            "review": data.review,
            "content": data.content,
            "link": data.link,
            "published": data.published,
            "author": data.author,
            "collected": data.collected,
            "superseded": None,
            "current": True,
        }
        return {"items": [schema.dump(current)] + [schema.dump(version) for version in data.versions]}

    @classmethod
    def get_total_relevance(cls, news_item_data_id: int) -> int:
        """Get total relevance.

        Args:
            news_item_data_id (int): News item data ID
        Returns:
            Total relevance
        """
        query = db.session.query(NewsItem.relevance).filter(NewsItem.news_item_data_id == news_item_data_id)
        result = query.all()
        total_relevance = 0
        for row in result:
            total_relevance += int(row[0])

        return total_relevance

    @classmethod
    def get_all_by_group_and_source_query(cls, group_id: str, source_id: int, time_limit: datetime) -> Query:
        """Get all news items by group and source query.

        Args:
            group_id (str): OSINT source group GUID
            source_id (int): Source ID
            time_limit (datetime): Time limit
        Returns:
            All news items by group and source query
        """
        query = cls.query.join(NewsItemData, NewsItemData.id == NewsItem.news_item_data_id)
        query = query.filter(NewsItemData.osint_source_id == source_id, NewsItemData.collected >= time_limit)
        query = query.join(NewsItemAggregate, NewsItemAggregate.id == NewsItem.news_item_aggregate_id)
        return query.filter(NewsItemAggregate.osint_source_group_id == group_id)

    @classmethod
    def allowed_with_acl(cls, news_item_id: int, user: User, see: bool, access: bool, modify: bool) -> bool:
        """Check if user is allowed to access news item.

        Args:
            news_item_id (int): News item ID
            user (User): User
            see (bool): See permission
            access (bool): Access permission
            modify (bool): Modify permission
        Returns:
            True if user is allowed to access news item, False otherwise
        """
        news_item = db.session.get(cls, news_item_id)
        if news_item is None:
            # An id that does not resolve (deleted meanwhile, or never there) allows nothing;
            # it raised AttributeError, a 500 for opening a news item someone just deleted.
            return False
        if news_item.news_item_data.remote_source is not None:
            return True
        query = db.session.query(NewsItem.id).distinct().group_by(NewsItem.id).filter(NewsItem.id == news_item_id)

        query = query.join(NewsItemData, NewsItem.news_item_data_id == NewsItemData.id)
        # LEFT JOIN because when deleting Osint sources -> SET NULL to News items -> ACL right fails
        query = query.outerjoin(OSINTSource, NewsItemData.osint_source_id == OSINTSource.id)
        query = query.outerjoin(NewsItemAggregate, NewsItemAggregate.id == NewsItem.news_item_aggregate_id)
        query = query.outerjoin(ACLEntry, or_(*news_item_acl_conditions()))

        query = ACLEntry.apply_query(query, user, see, access, modify)

        return query.scalar() is not None

    @classmethod
    def get_acl_status(cls, news_item_id: int, user: User) -> tuple[bool, bool, bool]:
        """Get ACL status.

        Args:
            news_item_id (int): News item ID
            user (User): User
        Returns:
             tuple[bool, bool, bool]: Whether the user has see, access and modify permissions.
        """
        news_item = db.session.get(cls, news_item_id)
        if news_item is None:
            return False, False, False
        if news_item.news_item_data.remote_source is not None:
            return True, True, True
        query = (
            db.session.query(
                NewsItem.id,
                func.count().filter(ACLEntry.id > 0).label("acls"),
                func.count().filter(ACLEntry.see.is_(True)).label("see"),
                func.count().filter(ACLEntry.access.is_(True)).label("access"),
                func.count().filter(ACLEntry.modify.is_(True)).label("modify"),
            )
            .distinct()
            .group_by(NewsItem.id)
            .filter(NewsItem.id == news_item_id)
        )

        query = query.join(NewsItemData, NewsItem.news_item_data_id == NewsItemData.id)
        query = query.outerjoin(OSINTSource, NewsItemData.osint_source_id == OSINTSource.id)
        query = query.outerjoin(NewsItemAggregate, NewsItemAggregate.id == NewsItem.news_item_aggregate_id)

        query = query.outerjoin(ACLEntry, or_(*news_item_acl_conditions()))

        query = ACLEntry.apply_query(query, user, see=False, access=False, modify=False)

        result = query.all()
        if not result:
            # Every ACL entry of the item leaves the user out: no row survives the filter. This
            # raised IndexError, failing the whole page an aggregate with such an item was on.
            return False, False, False
        see = result[0].see > 0 or result[0].acls == 0
        access = result[0].access > 0 or result[0].acls == 0
        modify = result[0].modify > 0 or result[0].acls == 0

        return see, access, modify

    @classmethod
    def get_acl_statuses(cls, news_items: list[NewsItem], user: User) -> dict[int, tuple[bool, bool, bool]]:
        """``get_acl_status`` for many news items at once: one query instead of one per item.

        Args:
            news_items (list[NewsItem]): The news items (loaded, with their data).
            user (User): User

        Returns:
            dict[int, tuple[bool, bool, bool]]: See, access and modify per news item ID.
        """
        statuses: dict[int, tuple[bool, bool, bool]] = {}
        local_ids = []
        for news_item in news_items:
            if news_item.news_item_data is not None and news_item.news_item_data.remote_source is not None:
                statuses[news_item.id] = (True, True, True)
            else:
                local_ids.append(news_item.id)
        if not local_ids:
            return statuses

        query = (
            db.session.query(
                NewsItem.id,
                func.count().filter(ACLEntry.id > 0).label("acls"),
                func.count().filter(ACLEntry.see.is_(True)).label("see"),
                func.count().filter(ACLEntry.access.is_(True)).label("access"),
                func.count().filter(ACLEntry.modify.is_(True)).label("modify"),
            )
            .filter(NewsItem.id.in_(local_ids))
            .group_by(NewsItem.id)
        )
        query = query.join(NewsItemData, NewsItem.news_item_data_id == NewsItemData.id)
        query = query.outerjoin(OSINTSource, NewsItemData.osint_source_id == OSINTSource.id)
        query = query.outerjoin(NewsItemAggregate, NewsItemAggregate.id == NewsItem.news_item_aggregate_id)
        query = query.outerjoin(ACLEntry, or_(*news_item_acl_conditions()))
        query = ACLEntry.apply_query(query, user, see=False, access=False, modify=False)

        for row in query.all():
            unrestricted = row.acls == 0
            statuses[row.id] = (row.see > 0 or unrestricted, row.access > 0 or unrestricted, row.modify > 0 or unrestricted)
        # No row: every ACL entry of the item leaves the user out.
        for news_item_id in local_ids:
            statuses.setdefault(news_item_id, (False, False, False))
        return statuses

    def vote(self, data: dict, user_id: int) -> None:
        """Vote.

        Args:
            data (dict): Data
            user_id (int): User ID
        """
        if "vote" in data:
            self.news_item_data.updated = datetime.now(TZ)
            vote = NewsItemVote.find(self.id, user_id)
            if vote is None:
                vote = NewsItemVote(self.id, user_id)
                db.session.add(vote)

            if data["vote"] > 0:
                if vote.like is True:
                    self.likes -= 1
                    self.relevance -= 1
                    vote.like = False
                else:
                    self.likes += 1
                    self.relevance += 1
                    vote.like = True
                    if vote.dislike is True:
                        self.dislikes -= 1
                        self.relevance += 1
                        vote.dislike = False
            elif vote.dislike is True:
                self.dislikes -= 1
                self.relevance += 1
                vote.dislike = False
            else:
                self.dislikes += 1
                self.relevance -= 1
                vote.dislike = True
                if vote.like is True:
                    self.likes -= 1
                    self.relevance -= 1
                    vote.like = False

    @classmethod
    def update(cls, news_item_id: int, data: dict, user_id: int) -> tuple[str, dict, int]:
        """Update.

        Args:
            news_item_id (int): ID
            data (dict): Data
            user_id (int): User ID
        Returns:
            tuple[str, dict, int]: Success message, data and status code
        """
        news_item = cls.find(news_item_id)

        news_item.update_status(data, user_id)

        NewsItemAggregate.update_status(news_item.news_item_aggregate_id)
        db.session.commit()

        osint_source_ids = set()  # used for remote_access SSE event
        if "vote" in data:
            osint_source_ids.add(news_item.news_item_data.osint_source_id)
        return "success", osint_source_ids, HTTPStatus.OK

    def update_status(self, data: dict, user_id: int) -> None:
        """Update status.

        Args:
            data (dict): Data
            user_id (int): User ID
        """
        self.vote(data, user_id)

        if "read" in data:
            self.read = not self.read

        if "important" in data:
            self.important = not self.important

    @classmethod
    def delete(cls, news_item_id: int) -> tuple[str, int]:
        """Delete.

        Args:
            news_item_id (int): News item ID
        Returns:
            tuple[str, int]: Success message and status code
        """
        news_item = cls.find(news_item_id)
        if NewsItemAggregate.action_allowed([{"type": "AGGREGATE", "id": news_item.news_item_aggregate_id}]) is False:
            return "aggregate_in_use", HTTPStatus.INTERNAL_SERVER_ERROR
        aggregate_id = news_item.news_item_aggregate_id
        aggregate = NewsItemAggregate.find(aggregate_id)
        aggregate.news_items.remove(news_item)
        NewsItemVote.delete_all(news_item_id)
        db.session.delete(news_item)
        NewsItemAggregate.update_status(aggregate_id)
        db.session.commit()

        return "success", HTTPStatus.OK

    @classmethod
    def delete_only(cls, news_item: NewsItem) -> None:
        """Delete only.

        Args:
            news_item (NewsItem): News item
        """
        NewsItemVote.delete_all(news_item.id)
        db.session.delete(news_item)


class NewsItemVote(db.Model):
    """News item vote model.

    Attributes:
        id: ID
        like: Like
        dislike: Dislike
        news_item_id: News item ID
        user_id: User ID
        remote_node_id: Remote node ID
        remote_user: Remote user
    """

    id = db.Column(db.Integer, primary_key=True)
    like = db.Column(db.Boolean)
    dislike = db.Column(db.Boolean)
    news_item_id = db.Column(db.Integer, db.ForeignKey("news_item.id"), index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)

    remote_node_id = db.Column(db.Integer, db.ForeignKey("remote_node.id"), nullable=True)
    remote_user = db.Column(db.String())

    def __init__(self, news_item_id: int, user_id: int) -> None:
        """Initialize news item vote."""
        self.id = None
        self.news_item_id = news_item_id
        self.user_id = user_id
        self.like = False
        self.dislike = False

    @classmethod
    def find(cls, news_item_id: int, user_id: int) -> NewsItemVote:
        """Find news item vote.

        Args:
            news_item_id (int): News item ID
            user_id (int): User ID
        Returns:
            News item vote
        """
        return cls.query.filter_by(news_item_id=news_item_id, user_id=user_id).first()

    @classmethod
    def find_for_user(cls, news_item_ids: list[int], user_id: int) -> dict[int, NewsItemVote]:
        """A user's votes on several news items, in one query.

        Args:
            news_item_ids (list[int]): News item IDs
            user_id (int): User ID

        Returns:
            dict[int, NewsItemVote]: The vote per news item ID, for those the user voted on.
        """
        if not news_item_ids:
            return {}
        votes = cls.query.filter(cls.news_item_id.in_(news_item_ids), cls.user_id == user_id).all()
        return {vote.news_item_id: vote for vote in votes}

    @classmethod
    def delete_all(cls, news_item_id: int) -> None:
        """Delete all.

        Args:
            news_item_id (int): News item ID
        """
        votes = cls.query.filter_by(news_item_id=news_item_id).all()
        for vote in votes:
            db.session.delete(vote)

    @classmethod
    def delete_for_remote_node(cls, news_item_id: int, remote_node_id: int) -> int:
        """Delete for remote node.

        Args:
            news_item_id (int): News item ID
            remote_node_id (int): Remote node ID
        Returns:
            int: 1 if like, -1 if dislike, 0 otherwise
        """
        vote = cls.query.filter_by(news_item_id=news_item_id, remote_node_id=remote_node_id).first()
        if vote is not None:
            db.session.delete(vote)
            if vote.like is True:
                return 1
            return -1
        return 0


class NewsItemAggregate(db.Model):
    """News item aggregate model.

    Attributes:
        id: ID
        title: Title
        description: Description
        created: Created
        read: Read
        important: Important
        likes: Likes
        dislikes: Dislikes
        relevance: Relevance
        comments: Comments
        osint_source_group_id: OSINT source group GUID
        news_items: News items
        news_item_attributes: News item attributes
    """

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String())
    description = db.Column(db.String())

    created = db.Column(db.DateTime)

    read = db.Column(db.Boolean, default=False)
    important = db.Column(db.Boolean, default=False)

    likes = db.Column(db.Integer, default=0)
    dislikes = db.Column(db.Integer, default=0)
    relevance = db.Column(db.Integer, default=0)

    comments = db.Column(db.String(), default="")

    osint_source_group_id = db.Column(db.String, db.ForeignKey("osint_source_group.id"), index=True)

    news_items = db.relationship("NewsItem", lazy="joined")

    news_item_attributes = db.relationship("NewsItemAttribute", secondary="news_item_aggregate_news_item_attribute", lazy="selectin")

    # Assess lists aggregates newest first (and pages by created and id), in one group or in all.
    __table_args__ = (
        db.Index("ix_news_item_aggregate_created_id", "created", "id"),
        db.Index("ix_news_item_aggregate_group_created_id", "osint_source_group_id", "created", "id"),
    )

    @classmethod
    def find(cls, news_item_aggregate_id: int) -> NewsItemAggregate:
        """Find news item aggregate.

        Args:
            news_item_aggregate_id (int): News item aggregate ID
        Returns:
            News item aggregate
        """
        return db.session.get(cls, news_item_aggregate_id)

    @classmethod
    def _apply_see_acl(cls, query: Query, user: User, *, group_acl: bool) -> Query:
        """Keep the aggregates the user may see.

        Access is decided by the OSINT source and the collector of each news item in the
        aggregate, and - when `group_acl` is set, as for the "all" view - by the OSINT source
        group too. A single group's view does not check its own group: the group list the
        user picks it from is already filtered by that.

        Args:
            query (Query): Query over news item aggregates
            user (User): User
            group_acl (bool): Whether the OSINT source group ACL applies as well
        Returns:
            Query: The query joined to the ACL entries and filtered by them
        """
        query = query.join(NewsItem, NewsItem.news_item_aggregate_id == NewsItemAggregate.id)
        query = query.join(NewsItemData, NewsItem.news_item_data_id == NewsItemData.id)
        query = query.outerjoin(OSINTSource, NewsItemData.osint_source_id == OSINTSource.id)

        acl_conditions = [
            and_(NewsItemData.osint_source_id == ACLEntry.item_id, ACLEntry.item_type == ItemType.OSINT_SOURCE),
            and_(OSINTSource.collector_id == ACLEntry.item_id, ACLEntry.item_type == ItemType.COLLECTOR),
        ]
        if group_acl:
            acl_conditions.append(
                and_(NewsItemAggregate.osint_source_group_id == ACLEntry.item_id, ACLEntry.item_type == ItemType.OSINT_SOURCE_GROUP),
            )

        query = query.outerjoin(ACLEntry, or_(*acl_conditions))

        return ACLEntry.apply_query(query, user, see=True, access=False, modify=False)

    @classmethod
    def count_unread_by_group(cls, user: User) -> dict[str, int]:
        """Count the unread aggregates the user may see, per OSINT source group and in total.

        Each count is the total a group's Assess list shows with the "unread" filter on, so
        the same ACL decides it. The number of queries does not grow with the number of groups.

        Args:
            user (User): User
        Returns:
            dict[str, int]: Count per OSINT source group ID, and under "all" for every group
                together. Only the groups the user may see are counted; one with nothing
                unread is left out.
        """
        visible_groups, _ = OSINTSourceGroup.get(None, user, acl_check=True)
        visible_group_ids = {group.id for group in visible_groups}
        unread_ids = func.count(NewsItemAggregate.id.distinct())

        per_group = db.session.query(NewsItemAggregate.osint_source_group_id, unread_ids).select_from(NewsItemAggregate)
        per_group = cls._apply_see_acl(per_group.filter(NewsItemAggregate.read.is_(False)), user, group_acl=False)
        counts = {
            group_id: count
            for group_id, count in per_group.group_by(NewsItemAggregate.osint_source_group_id)
            if group_id in visible_group_ids
        }

        every_group = db.session.query(unread_ids).select_from(NewsItemAggregate).filter(NewsItemAggregate.read.is_(False))
        counts["all"] = cls._apply_see_acl(every_group, user, group_acl=True).scalar() or 0

        return counts

    @classmethod
    def get_by_group(cls, group_id: str, filters: dict, offset: int, limit: int, user: User) -> tuple[list[NewsItemAggregate], int]:
        """Get by group.

        Args:
            group_id (str): OSINT source group GUID or "all" for all groups
            filters (dict): Filter
            offset (int): Offset
            limit (int): Limit
            user (User): User
        Returns:
            tuple[list[NewsItemAggregate], int]: News item aggregates and total count
        """
        query = cls.query.distinct().group_by(NewsItemAggregate.id)

        # Only filter by group if not requesting all groups
        if group_id != "all":
            query = query.filter(NewsItemAggregate.osint_source_group_id == group_id)

        query = cls._apply_see_acl(query, user, group_acl=group_id == "all")

        if "search" in filters and filters["search"] != "":
            search_string = "%" + filters["search"].lower() + "%"
            query = query.join(
                NewsItemAggregateSearchIndex,
                NewsItemAggregate.id == NewsItemAggregateSearchIndex.news_item_aggregate_id,
            ).filter(NewsItemAggregateSearchIndex.data.like(search_string))

        if "read" in filters:
            if filters["read"].lower() == "true":
                query = query.filter(NewsItemAggregate.read.is_(True))
            else:
                query = query.filter(NewsItemAggregate.read.is_(False))

        if "important" in filters:
            if filters["important"].lower() == "true":
                query = query.filter(NewsItemAggregate.important.is_(True))
            else:
                query = query.filter(NewsItemAggregate.important.is_(False))

        if "relevant" in filters:
            if filters["relevant"].lower() == "true":
                query = query.filter(NewsItemAggregate.likes > 0)
            else:
                query = query.filter(NewsItemAggregate.dislikes > 0)

        if "in_analyze" in filters and filters["in_analyze"].lower() == "true":
            query = query.join(ReportItemNewsItemAggregate, NewsItemAggregate.id == ReportItemNewsItemAggregate.news_item_aggregate_id)

        if "range" in filters:
            date_limit = datetime.now(TZ).replace(hour=0, minute=0, second=0, microsecond=0)  # "TODAY"
            if filters["range"] == "WEEK":
                date_limit -= timedelta(days=date_limit.weekday())
            elif filters["range"] == "MONTH":
                date_limit = date_limit.replace(day=1)
            elif filters["range"] == "LAST_7_DAYS":
                date_limit = datetime.now(TZ) - timedelta(days=7)
            elif filters["range"] == "LAST_31_DAYS":
                date_limit = datetime.now(TZ) - timedelta(days=31)
            query = query.filter(NewsItemAggregate.created >= date_limit)

        # A window the GUI shows, re-read in place: whichever of these still match. The count is
        # still that of the whole list, which the GUI shows as its total.
        list_query = query
        if filters.get("ids") is not None:
            query = query.filter(NewsItemAggregate.id.in_(filters["ids"]))

        sort = filters.get("sort")
        if sort in SORT_KEYS:
            column, descending = SORT_KEYS[sort]
            if descending:
                query = query.order_by(db.desc(column), db.desc(NewsItemAggregate.id))
            else:
                query = query.order_by(db.asc(column), db.asc(NewsItemAggregate.id))

            # Keyset paging: the items after (or before) a given one in this order. Unlike an
            # offset, it does not shift when items are collected or removed elsewhere in the list.
            for direction in ("after", "before"):
                cursor = parse_cursor(filters.get(direction), sort)
                if cursor is not None:
                    key = tuple_(column, NewsItemAggregate.id)
                    later = descending == (direction == "after")
                    query = query.filter(key < cursor if later else key > cursor)

        total = list_query.count() if filters.get("ids") is not None else query.count()
        return query.offset(offset).limit(limit).all(), total

    @classmethod
    def get_by_group_json(cls, group_id: str, filters: dict, offset: int, limit: int, user: User) -> dict:
        """Get by group JSON.

        Args:
            group_id (str): OSINT source group GUID or "all" for all groups
            filters (dict): Filter
            offset (int): Offset
            limit (int): Limit
            user (User): User
        Returns:
            dict: News item aggregates JSON
        """
        news_item_aggregates, count = cls.get_by_group(group_id, filters, offset, limit, user)

        # Batch-compute report counts for all aggregates on the page in two
        # grouped queries instead of N+1 per-aggregate count() calls.
        aggregate_ids = [nia.id for nia in news_item_aggregates]
        report_counts = ReportItemNewsItemAggregate.counts_for_aggregates(aggregate_ids)

        # The ACL status and the user's vote of every news item on the page, in two queries
        # rather than two per item.
        page_news_items = [news_item for aggregate in news_item_aggregates for news_item in aggregate.news_items]
        acl_statuses = NewsItem.get_acl_statuses(page_news_items, user)
        votes = NewsItemVote.find_for_user([news_item.id for news_item in page_news_items], user.id)

        for news_item_aggregate in news_item_aggregates:
            news_item_aggregate.me_like = False
            news_item_aggregate.me_dislike = False
            for news_item in news_item_aggregate.news_items:
                see, access, modify = acl_statuses[news_item.id]
                news_item.see = see
                news_item.access = access
                news_item.modify = modify
                vote = votes.get(news_item.id)
                if vote is not None:
                    news_item.me_like = vote.like
                    news_item.me_dislike = vote.dislike
                else:
                    news_item.me_like = False
                    news_item.me_dislike = False

                if news_item.me_like is True:
                    news_item_aggregate.me_like = True

                if news_item.me_dislike is True:
                    news_item_aggregate.me_dislike = True

            total_reports, completed_reports = report_counts.get(news_item_aggregate.id, (0, 0))
            news_item_aggregate.in_reports_count = total_reports
            news_item_aggregate.completed_reports_count = completed_reports

        news_item_aggregate_schema = NewsItemAggregateSchema(many=True)
        items = news_item_aggregate_schema.dump(news_item_aggregates)
        sort = filters.get("sort")
        for aggregate, news_item_aggregate in zip(items, news_item_aggregates, strict=True):
            for news_item in aggregate["news_items"][:]:
                if news_item["see"] is False:
                    aggregate["news_items"].remove(news_item)
            # Where the item stands in this order, to page on from it (see get_by_group).
            if sort in SORT_KEYS:
                aggregate["cursor"] = make_cursor(news_item_aggregate, sort)

        return {"total_count": count, "items": items}

    @classmethod
    def create_new_for_all_groups(cls, news_item_data: NewsItemData) -> bool:
        """Create new for all groups. The caller commits.

        Args:
            news_item_data (NewsItemData): News item data
        Returns:
            bool: Whether the item is shown in a group now. False when its source is in none and
                could not be put into the default one (no such source): nothing was created.
        """
        # One query for the source's groups; get_all_with_source loaded every group with all its
        # sources for each item stored.
        groups = OSINTSourceGroup.get_for_osint_source(news_item_data.osint_source_id) if news_item_data.osint_source_id else []
        if not groups and news_item_data.osint_source_id:
            # A source that lost its last group (see OSINTSourceGroup.adopt_orphan) goes back to
            # the default one, here where its next item arrives.
            default_group = OSINTSourceGroup.adopt_orphan(news_item_data.osint_source_id)
            groups = [default_group] if default_group is not None else []
        for group in groups:
            news_item = NewsItem()
            news_item.news_item_data = news_item_data
            db.session.add(news_item)

            aggregate = NewsItemAggregate()
            aggregate.title = news_item_data.title
            aggregate.description = news_item_data.review
            aggregate.created = news_item_data.collected
            aggregate.osint_source_group_id = group.id
            aggregate.news_items.append(news_item)
            db.session.add(aggregate)

            NewsItemAggregateSearchIndex.prepare(aggregate, commit=False)
        return bool(groups)

    @classmethod
    def create_new_for_group(cls, news_item_data: NewsItemData, osint_source_group_id: str) -> NewsItemAggregate:
        """Create new for group. The caller commits.

        Args:
            news_item_data (NewsItemData): News item data
            osint_source_group_id (str): OSINT source group GUID
        Returns:
            NewsItemAggregate: The new aggregate
        """
        news_item = NewsItem()
        news_item.news_item_data = news_item_data
        db.session.add(news_item)

        aggregate = NewsItemAggregate()
        aggregate.title = news_item_data.title
        aggregate.description = news_item_data.review
        aggregate.created = news_item_data.collected
        aggregate.osint_source_group_id = osint_source_group_id
        aggregate.news_items.append(news_item)
        db.session.add(aggregate)

        NewsItemAggregateSearchIndex.prepare(aggregate, commit=False)
        return aggregate

    @classmethod
    def add_news_items(cls, news_items_data_list: list[dict], source_ids: Collection[str] | None = None) -> set[int]:
        """Add news items.

        Args:
            news_items_data_list (list[dict]): News items data list
            source_ids (Collection[str] | None): The sources of the collectors node that sent them.
                A newer revision then updates only an item of one of these sources: another node
                must not be able to rewrite what this one collected, nor keep it at an old revision
                by storing the new one first. None looks at every source.

        Returns:
            set[int]: OSINT source IDs
        """
        news_item_data_schema = NewNewsItemDataSchema(many=True)
        news_items_data = news_item_data_schema.load(news_items_data_list)
        osint_source_ids = set()
        # Counted over the whole batch and written once: large items carry thousands of words.
        tag_cloud_words = Counter()
        NewsItemData.lock_identities(news_items_data)

        for news_item_data in news_items_data:
            known = NewsItemData.hash_known(news_item_data.hash)
            if known and (source_ids is None or not news_item_data.version_key):
                continue

            # A newer revision of an item already stored updates that item rather than
            # becoming a second one. Items without a version key never take this path.
            stored = NewsItemData.find_by_version_key(news_item_data.version_key, source_ids) if news_item_data.version_key else None
            # A known hash may be known only from another node's item: one that delivered this
            # revision first, or posted its hash to freeze ours. It still updates this node's own
            # item, unless that holds it already; without an own item nothing new is stored.
            if known and (stored is None or stored.holds_revision(news_item_data.hash)):
                continue
            if stored is not None:
                if cls._add_new_version(stored, news_item_data):
                    osint_source_ids.update(source_id for source_id in (news_item_data.osint_source_id, stored.osint_source_id) if source_id)
                continue

            if not cls.create_new_for_all_groups(news_item_data):
                # Nothing shows it, so it is not stored either: a stored hash makes every later
                # delivery of the item look known, and it would never be shown.
                logger.warning(f"News item not stored: no group to show it in (source: {news_item_data.osint_source_id})")
                continue
            db.session.add(news_item_data)
            osint_source_ids.add(news_item_data.osint_source_id)

            tag_cloud_words.update(TagCloud.words(news_item_data))

        TagCloud.add_words(tag_cloud_words)
        # The only commit: a batch is stored completely or not at all, and the collector sends
        # it again when it did not get through.
        db.session.commit()

        for source_id in osint_source_ids:
            OSINTSource.update_collected(source_id)

        return osint_source_ids

    @classmethod
    def _add_new_version(cls, stored: NewsItemData, incoming: NewsItemData) -> bool:
        """Store a newer revision of an item on the item itself.

        A newer copy of the revision already stored - the same version label, published again -
        refreshes it in place: nothing goes to history and the item does not resurface. A new
        revision from a source that does not resurface them goes to history like any other, but
        the item is only refreshed.

        The tag cloud is left alone: the words of a revision are mostly those of the one it
        replaces, and counting them again would inflate them.

        Args:
            stored (NewsItemData): The item holding an earlier revision.
            incoming (NewsItemData): The revision that just arrived.

        Returns:
            True when the item was updated, False when the incoming revision is older.
        """
        if not stored.is_newer(incoming):
            logger.info(f"Skipping version {incoming.version} of news item {stored.id}: it is older than the stored version {stored.version}")
            return False
        old_title, old_review = stored.title, stored.review
        same_revision = stored.is_same_revision(incoming)
        stored.apply_new_version(incoming, keep_current=not same_revision)
        if same_revision or not incoming.resurface:
            cls._refresh(stored, old_title, old_review)
        else:
            cls._resurface(stored, old_title, old_review)
        return True

    @staticmethod
    def _follow_new_text(aggregate: NewsItemAggregate, news_item_data: NewsItemData, old_title: str, old_review: str) -> None:
        # A lone item's aggregate copies its title and review. Follow the new revision, unless an
        # analyst renamed it or it groups several items.
        if len(aggregate.news_items) == 1:
            if aggregate.title == old_title:
                aggregate.title = news_item_data.title
            if aggregate.description == old_review:
                aggregate.description = news_item_data.review

    @classmethod
    def _refresh(cls, news_item_data: NewsItemData, old_title: str, old_review: str) -> None:
        """Show the text an item now holds, without resurfacing it.

        Used for a republished copy of the revision the item held, and for a new revision from a
        source that does not resurface them. The aggregates showing it take its text and are
        searched by it; nothing becomes unread or moves in time, and a deleted item stays
        deleted. The caller commits.

        Args:
            news_item_data (NewsItemData): The item, already holding the newer copy.
            old_title (str): Its title before.
            old_review (str): Its review before.
        """
        for news_item in NewsItem.get_all_with_data(news_item_data.id):
            aggregate = cls.find(news_item.news_item_aggregate_id)
            if aggregate is None:
                continue
            cls._follow_new_text(aggregate, news_item_data, old_title, old_review)
            NewsItemAggregateSearchIndex.prepare(aggregate, commit=False)

    @classmethod
    def _resurface(cls, news_item_data: NewsItemData, old_title: str, old_review: str) -> None:
        """Bring an item that received a newer revision back to the analysts' attention.

        Every news item showing it, in every group, becomes unread, and its aggregate moves to
        the time of the new revision, so it is listed with today's items. Votes, importance,
        comments and report links stay: the item is the same one. The caller commits.

        Args:
            news_item_data (NewsItemData): The item, already holding the new revision.
            old_title (str): Its title before the new revision.
            old_review (str): Its review before the new revision.
        """
        news_items = NewsItem.get_all_with_data(news_item_data.id)
        if not news_items:
            # Deleting a news item keeps its data, so a revision can arrive for an item nobody
            # sees any more. A new revision is new information: show it again.
            cls.create_new_for_all_groups(news_item_data)
            return

        for news_item in news_items:
            news_item.read = False
            aggregate = cls.find(news_item.news_item_aggregate_id)
            if aggregate is None:
                continue
            aggregate.created = news_item_data.collected
            cls._follow_new_text(aggregate, news_item_data, old_title, old_review)
            cls.update_status(aggregate.id)
            NewsItemAggregateSearchIndex.prepare(aggregate, commit=False)

    @staticmethod
    def _apply_attribute_extraction(news_item_data: NewsItemData, osint_source_group_id: str | None = None) -> None:
        """Attach attributes found in a manually entered item's text.

        Collected items are processed in the collector, where the text arrives; this covers
        the manual path, which has no collector. Both call the same shared matcher.

        A rule limited to some groups runs for an item entered into one of them: such an item
        has no source, so the group it is entered into decides.

        A failure here must never stop the item being saved: the user typed it, and losing
        their input because a pattern misbehaved would be far worse than missing an
        attribute.

        Args:
            news_item_data (NewsItemData): The sanitized item, before it is persisted.
            osint_source_group_id (str | None): The group the item is entered into.
        """
        try:
            rules = AttributeExtractionRule.get_all_enabled()
            if not bool(rules):
                return
            source = OSINTSource.find(news_item_data.osint_source_id) if news_item_data.osint_source_id else None

            def applies(rule: AttributeExtractionRule) -> bool:
                if source is not None:
                    return rule.applies_to_source(source)
                return rule.applies_to_group(osint_source_group_id)

            applicable = [
                ExtractionRule(
                    name=rule.name,
                    attribute_key=rule.attribute_key,
                    pattern=rule.pattern,
                    capture_group=rule.capture_group,
                    max_matches=rule.max_matches,
                )
                for rule in rules
                if applies(rule)
            ]
            if not applicable:
                return

            existing = {(attribute.key, attribute.value) for attribute in (news_item_data.attributes or [])}
            for key, value in extract_attributes(
                news_item_data.title,
                news_item_data.review,
                news_item_data.content,
                applicable,
                logger=logger,
            ):
                if (key, value) not in existing:
                    existing.add((key, value))
                    # "" rather than None: the GUI shows an attribute as text only when its mime type
                    # is empty, and treats anything else as a file to download. Collectors do the same.
                    news_item_data.attributes.append(NewsItemAttribute(key, value, "", None))
        except Exception as error:
            logger.exception(f"Attribute extraction failed for a manually added news item: {error}")

    @classmethod
    def add_news_item(cls, data: dict, osint_source_group_id: str, user: User) -> NewsItemAggregate:
        """Add a news item a user entered by hand, into the group they chose.

        It has no OSINT source: the group is given, and the item records who entered it. The
        caller checks that the user may add to the group (see OSINTSourceGroup.get_for_entry).

        Args:
            data (dict): The news item as the GUI sends it.
            osint_source_group_id (str): The group to add it to.
            user (User): Who entered it.

        Returns:
            NewsItemAggregate: The new aggregate holding the item.
        """
        news_item_data_schema = NewNewsItemDataSchema()
        news_item_data = news_item_data_schema.load(data)
        # Its identity is made here, whatever was sent. A hash the user chose - or an id, which
        # became the hash of an item sent without one - could be that of an article a source
        # will deliver: collectors skip an item whose hash is stored, so nobody would get it.
        news_item_data.id = str(uuid.uuid4())
        news_item_data.hash = news_item_data.id
        # Nor is it a revision of a provider's item: an item from a remote node that carries the
        # same key would be stored as a new version of this one.
        news_item_data.version_key = None
        # Never a source, whatever was sent: there are no manual sources any more.
        news_item_data.osint_source_id = None
        news_item_data.entered_by = user.name or user.username
        news_item_data.entered_by_user_id = user.id
        # sanitize news item from user manual input
        news_item_data.title = smart_truncate(strip_html(news_item_data.title), 200)
        news_item_data.review = smart_truncate(strip_html(news_item_data.review))
        news_item_data.content = sanitize_content_html(news_item_data.content, news_item_data.link)
        news_item_data.author = strip_html(news_item_data.author)
        # Manually entered items never pass through a collector, so extraction is applied
        # here instead. This is the single place a manual item is created, and the text has
        # just been sanitized above, which is what the rules should see.
        cls._apply_attribute_extraction(news_item_data, osint_source_group_id)
        db.session.add(news_item_data)
        aggregate = cls.create_new_for_group(news_item_data, osint_source_group_id)
        TagCloud.generate_tag_cloud_words(news_item_data)
        db.session.commit()

        return aggregate

    @classmethod
    def reassign_to_new_groups(cls, osint_source_id: int, default_group_id: int) -> None:
        """Reassign to new groups.

        Args:
            osint_source_id (int): OSINT source ID
            default_group_id (int): Default group ID
        """
        time_limit = datetime.now(TZ) - timedelta(days=7)
        news_items_query = NewsItem.get_all_by_group_and_source_query(default_group_id, osint_source_id, time_limit)
        for news_item in news_items_query:
            news_item_data = news_item.news_item_data
            aggregate = NewsItemAggregate.find(news_item.news_item_aggregate_id)
            aggregate.news_items.remove(news_item)
            NewsItemVote.delete_all(news_item.id)
            db.session.delete(news_item)
            NewsItemAggregate.update_status(aggregate.id)
            cls.create_new_for_all_groups(news_item_data)
            db.session.commit()

    @classmethod
    def add_remote_news_items(cls, news_items_data_list: list[dict], remote_node: RemoteNode, osint_source_group_id: str) -> None:
        """Add remote news items.

        Args:
            news_items_data_list (list[dict]): News items data list
            remote_node (RemoteNode): Remote node
            osint_source_group_id (str): OSINT source group GUID
        """
        news_item_data_schema = NewNewsItemDataSchema(many=True)
        news_items_data = news_item_data_schema.load(news_items_data_list)
        NewsItemData.lock_identities(news_items_data)

        # The entry each stored item came from, to count that entry's vote for it below. The votes
        # used to be read by position in a set of the ids, against the positions in the list:
        # another item's vote, as a rule.
        incoming_by_data_id: dict[str, dict] = {}
        tag_cloud_words = Counter()
        for incoming, news_item_data in zip(news_items_data_list, news_items_data, strict=True):
            news_item_data.remote_source = remote_node.name
            for attribute in news_item_data.attributes:
                attribute.remote_node_id = remote_node.id
                attribute.remote_user = remote_node.name

            original_news_item = NewsItemData.find_by_hash(news_item_data.hash)

            # A newer revision of a versioned item updates the stored item, as it does for
            # collected items. Its attributes are then handled below like any update from this
            # node: the node's own attributes are replaced, never merged.
            replaced_revision = None
            same_revision = False
            if original_news_item is None and news_item_data.version_key:
                stored = NewsItemData.find_by_version_key(news_item_data.version_key)
                if stored is not None:
                    if NewsItemData.hash_known(news_item_data.hash) or not stored.is_newer(news_item_data):
                        continue
                    replaced_revision = (stored.title, stored.review)
                    same_revision = stored.is_same_revision(news_item_data)
                    stored.apply_new_version(news_item_data, merge_attributes=False, keep_current=not same_revision)
                    original_news_item = stored

            if original_news_item is None:
                db.session.add(news_item_data)
                cls.create_new_for_group(news_item_data, osint_source_group_id)
                incoming_by_data_id[str(news_item_data.id)] = incoming
                # Items from a remote node are items like any other: the tag cloud counts them.
                tag_cloud_words.update(TagCloud.words(news_item_data))
            else:
                original_news_item.updated = datetime.now(TZ)
                for attribute in original_news_item.attributes[:]:
                    if attribute.remote_node_id == remote_node.id:
                        original_news_item.attributes.remove(attribute)
                        db.session.delete(attribute)

                original_news_item.attributes.extend(news_item_data.attributes)
                incoming_by_data_id[str(original_news_item.id)] = incoming
                if replaced_revision is not None:
                    follow = cls._refresh if same_revision else cls._resurface
                    follow(original_news_item, *replaced_revision)

        TagCloud.add_words(tag_cloud_words)
        db.session.commit()

        aggregate_ids = set()
        for news_item_data_id, incoming in incoming_by_data_id.items():
            news_items = NewsItem.get_all_with_data(news_item_data_id)
            for news_item in news_items:
                had_relevance = NewsItemVote.delete_for_remote_node(news_item.id, remote_node.id)
                news_item.relevance -= had_relevance
                if had_relevance > 0:
                    news_item.likes -= 1
                elif had_relevance < 0:
                    news_item.dislikes -= 1

                if incoming["relevance"] != 0:
                    vote = NewsItemVote(news_item.id, None)
                    vote.remote_node_id = remote_node.id
                    vote.remote_user = remote_node.name
                    if incoming["relevance"] > 0:
                        vote.like = True
                        news_item.relevance += 1
                        news_item.likes += 1
                    else:
                        vote.dislike = True
                        news_item.relevance -= 1
                        news_item.dislikes += 1

                    db.session.add(vote)

                aggregate_ids.add(news_item.news_item_aggregate_id)

        db.session.commit()

        for aggregate_id in aggregate_ids:
            cls.update_status(aggregate_id)

        db.session.commit()

    @classmethod
    def allowed_for(cls, aggregate: NewsItemAggregate | None, user: User, *, modify: bool = False) -> bool:
        """Whether a user may use an aggregate: in a group they may access, with a news item they may access (or change).

        Args:
            aggregate (NewsItemAggregate | None): The aggregate; None (not found) is not allowed.
            user (User): User
            modify (bool): Whether they need to change a news item, not only read it.

        Returns:
            bool: True when allowed.
        """
        if aggregate is None:
            return False
        if aggregate.osint_source_group_id is not None and not OSINTSourceGroup.allowed_with_acl(
            aggregate.osint_source_group_id,
            user,
            see=False,
            access=True,
            modify=False,
        ):
            return False
        return any(
            NewsItem.allowed_with_acl(news_item.id, user, see=False, access=not modify, modify=modify) for news_item in aggregate.news_items
        )

    @classmethod
    def update(cls, news_item_aggregate_id: int, data: dict, user: User) -> tuple[str, set[int], int]:
        """Update.

        Args:
            news_item_aggregate_id (int): ID
            data (dict): Data
            user (User): User
        Returns:
            Success message, OSINT source IDs and status code
        """
        aggregate = cls.find(news_item_aggregate_id)
        if aggregate is None:
            return "aggregate_not_found", set(), HTTPStatus.NOT_FOUND

        # The aggregate's own title, description and comments were changed for any aggregate id,
        # whatever the user may see. Now only in a group the user may access, and when they may
        # change at least one of its news items (the toggles below apply to those only).
        editable = [
            news_item
            for news_item in aggregate.news_items
            if NewsItem.allowed_with_acl(news_item.id, user, see=False, access=False, modify=True)
        ]
        group_allowed = aggregate.osint_source_group_id is None or OSINTSourceGroup.allowed_with_acl(
            aggregate.osint_source_group_id,
            user,
            see=False,
            access=True,
            modify=False,
        )
        if not group_allowed or (aggregate.news_items and not editable):
            return "forbidden", set(), HTTPStatus.FORBIDDEN

        all_important = True
        for news_item in aggregate.news_items:
            if news_item.important is False:
                all_important = False

        osint_source_ids = set()  # used for remote_access SSE event

        for news_item in aggregate.news_items:
            if news_item in editable:
                if "vote" in data:
                    osint_source_ids.add(news_item.news_item_data.osint_source_id)
                    news_item.vote(data, user.id)

                if "read" in data:
                    news_item.read = not aggregate.read

                if "important" in data:
                    news_item.important = not all_important

        if "title" in data:
            aggregate.title = data["title"]

        if "description" in data:
            aggregate.description = data["description"]

        if "comments" in data:
            aggregate.comments = data["comments"]

        NewsItemAggregate.update_status(aggregate.id)
        NewsItemAggregateSearchIndex.prepare(aggregate)

        db.session.commit()

        return "success", osint_source_ids, HTTPStatus.OK

    @classmethod
    def delete(cls, news_item_aggregate_id: int, user: User) -> tuple[str, int]:
        """Delete.

        Args:
            news_item_aggregate_id (int): News item aggregate ID
            user (User): User
        Returns:
            Success message and status code
        """
        if cls.action_allowed([{"type": "AGGREGATE", "id": news_item_aggregate_id}]) is False:
            return "aggregate_in_use", HTTPStatus.INTERNAL_SERVER_ERROR

        aggregate = cls.find(news_item_aggregate_id)
        if aggregate is None:
            return "aggregate_not_found", HTTPStatus.NOT_FOUND
        # Over a copy: removing from the list being walked skips the item after each one removed,
        # so every other news item of a grouped aggregate was left.
        for news_item in aggregate.news_items[:]:
            if NewsItem.allowed_with_acl(news_item.id, user, see=False, access=False, modify=True):
                aggregate.news_items.remove(news_item)
                NewsItem.delete_only(news_item)

        NewsItemAggregate.update_status(aggregate.id)

        db.session.commit()

        return "success", HTTPStatus.OK

    @classmethod
    def action_allowed(cls, items: list[dict]) -> bool:
        """Check if action is allowed.

        Args:
            items (list[dict]): Items
        Returns:
            True if action is allowed, False otherwise
        """
        aggregate_ids = set()
        for item in items:
            if item["type"] == "AGGREGATE":
                aggregate_ids.add(item["id"])
            else:
                news_item = NewsItem.find(item["id"])
                aggregate_ids.add(news_item.news_item_aggregate_id)

        return not any(ReportItemNewsItemAggregate.assigned(aggregate_id) for aggregate_id in aggregate_ids)

    @classmethod
    def group_action(cls, data: dict, user: User) -> tuple[str, set[int], HTTPStatus]:
        """Group action.

        Args:
            data (dict): Data
            user (User): User
        Returns:
            Success message, OSINT source IDs and status code
        """
        osint_source_ids = set()
        if not isinstance(data, dict) or not isinstance(data.get("action"), str) or not isinstance(data.get("items"), list):
            return "Send the action and the items it applies to", osint_source_ids, HTTPStatus.BAD_REQUEST

        if data["action"] == "GROUP":
            if not cls.action_allowed(data["items"]):
                return "aggregate_in_use", osint_source_ids, HTTPStatus.INTERNAL_SERVER_ERROR
            cls.group_aggregate(data["items"], user)
        elif data["action"] == "UNGROUP":
            if not cls.action_allowed(data["items"]):
                return "aggregate_in_use", osint_source_ids, HTTPStatus.INTERNAL_SERVER_ERROR
            cls.ungroup_aggregate(data["items"], user)
        else:
            news_items = set()
            processed_aggregates = set()
            for item in data["items"]:
                if item["type"] == "AGGREGATE":
                    aggregate = NewsItemAggregate.find(item["id"])
                    news_items.update(aggregate.news_items)
                    processed_aggregates.add(aggregate)
                else:
                    news_item = NewsItem.find(item["id"])
                    aggregate = NewsItemAggregate.find(news_item.news_item_aggregate_id)
                    news_items.add(news_item)
                    processed_aggregates.add(aggregate)

            news_items = list(news_items)
            for news_item in news_items[:]:
                if not NewsItem.allowed_with_acl(news_item.id, user, see=False, access=False, modify=True):
                    news_items.remove(news_item)

            status_data = {}
            if data["action"] == "LIKE":
                status_data["vote"] = 1
            elif data["action"] == "DISLIKE":
                status_data["vote"] = -1

            all_important = True
            all_read = True
            for news_item in news_items:
                if news_item.important is False:
                    all_important = False
                if news_item.read is False:
                    all_read = False

            for news_item in news_items:
                if "vote" in status_data:
                    news_item.vote(status_data, user.id)
                    osint_source_ids.add(news_item.news_item_data.osint_source_id)

                if data["action"] == "IMPORTANT":
                    news_item.important = not all_important

                if data["action"] == "READ":
                    news_item.read = not all_read

            cls.update_aggregates(processed_aggregates)
            db.session.commit()

        return "success", osint_source_ids, HTTPStatus.OK

    @classmethod
    def group_action_delete(cls, data: dict, user: User) -> tuple[str, HTTPStatus]:
        """Group action delete.

        Args:
            data (dict): Data
            user (User): User
        Returns:
            Success message and status code
        """
        if not isinstance(data.get("items"), list):
            return "Send the items to delete", HTTPStatus.BAD_REQUEST
        if cls.action_allowed(data["items"]):
            processed_aggregates = set()
            for item in data["items"]:
                if item["type"] == "AGGREGATE":
                    aggregate = NewsItemAggregate.find(item["id"])
                    # Over a copy, as in delete(): the walk skipped every other news item.
                    for news_item in aggregate.news_items[:]:
                        if NewsItem.allowed_with_acl(news_item.id, user, see=False, access=False, modify=True):
                            aggregate.news_items.remove(news_item)
                            NewsItem.delete_only(news_item)

                    processed_aggregates.add(aggregate)
                else:
                    news_item = NewsItem.find(item["id"])
                    if NewsItem.allowed_with_acl(news_item.id, user, see=False, access=False, modify=True):
                        aggregate = NewsItemAggregate.find(news_item.news_item_aggregate_id)
                        aggregate.news_items.remove(news_item)
                        NewsItem.delete_only(news_item)
                        processed_aggregates.add(aggregate)

            cls.update_aggregates(processed_aggregates)
            db.session.commit()
            return "", HTTPStatus.OK
        return "aggregate_in_use", HTTPStatus.INTERNAL_SERVER_ERROR

    @classmethod
    def group_aggregate(cls, items: list[dict], user: User) -> None:
        """Group aggregate.

        Args:
            items (list[dict]): Items
            user (User): User
        """
        new_aggregate = NewsItemAggregate()
        processed_aggregates = set()
        group_id = None
        for item in items:
            if item["type"] == "AGGREGATE":
                aggregate = NewsItemAggregate.find(item["id"])
                group_id = aggregate.osint_source_group_id
                if new_aggregate.title is None:
                    new_aggregate.title = aggregate.title
                    new_aggregate.description = aggregate.description
                    new_aggregate.created = aggregate.created

                for news_item in aggregate.news_items[:]:
                    if user is None or NewsItem.allowed_with_acl(news_item.id, user, see=False, access=False, modify=True):
                        new_aggregate.news_items.append(news_item)
                        aggregate.news_items.remove(news_item)

                processed_aggregates.add(aggregate)
            else:
                news_item = NewsItem.find(item["id"])
                if user is None or NewsItem.allowed_with_acl(news_item.id, user, see=False, access=False, modify=True):
                    aggregate = NewsItemAggregate.find(news_item.news_item_aggregate_id)
                    group_id = aggregate.osint_source_group_id
                    if new_aggregate.title is None:
                        new_aggregate.title = news_item.news_item_data.title
                        new_aggregate.description = news_item.news_item_data.review
                        new_aggregate.created = news_item.news_item_data.collected
                    new_aggregate.news_items.append(news_item)
                    aggregate.news_items.remove(news_item)
                    processed_aggregates.add(aggregate)

        new_aggregate.osint_source_group_id = group_id
        db.session.add(new_aggregate)
        db.session.commit()

        NewsItemAggregate.update_status(new_aggregate.id)
        NewsItemAggregateSearchIndex.prepare(new_aggregate)

        cls.update_aggregates(processed_aggregates)

        db.session.commit()

    @classmethod
    def ungroup_aggregate(cls, items: list[dict], user: User) -> None:
        """Ungroup aggregate.

        Args:
            items (list[dict]): Items
            user (User): User
        """
        processed_aggregates = set()
        for item in items:
            if item["type"] == "AGGREGATE":
                aggregate = NewsItemAggregate.find(item["id"])
                group_id = aggregate.osint_source_group_id
                for news_item in aggregate.news_items[:]:
                    if NewsItem.allowed_with_acl(news_item.id, user, see=False, access=False, modify=True):
                        aggregate.news_items.remove(news_item)
                        cls.create_single_aggregate(news_item, group_id)

                processed_aggregates.add(aggregate)
            else:
                news_item = NewsItem.find(item["id"])
                if NewsItem.allowed_with_acl(news_item.id, user, see=False, access=False, modify=True):
                    aggregate = NewsItemAggregate.find(news_item.news_item_aggregate_id)
                    group_id = aggregate.osint_source_group_id
                    aggregate.news_items.remove(news_item)
                    processed_aggregates.add(aggregate)
                    cls.create_single_aggregate(news_item, group_id)

        cls.update_aggregates(processed_aggregates)

        db.session.commit()

    @classmethod
    def update_aggregates(cls, aggregates: list[NewsItemAggregate]) -> None:
        """Update aggregates.

        Args:
            aggregates (list[NewsItemAggregate]): Aggregates
        """
        for aggregate in aggregates:
            if len(aggregate.news_items) == 0:
                NewsItemAggregateSearchIndex.remove(aggregate)
                db.session.delete(aggregate)
            else:
                NewsItemAggregateSearchIndex.prepare(aggregate)
                NewsItemAggregate.update_status(aggregate.id)

    @classmethod
    def create_single_aggregate(cls, news_item: NewsItem, group_id: str) -> None:
        """Create single aggregate.

        Args:
            news_item (NewsItem): News item
            group_id (str): OSINT source group GUID
        """
        new_aggregate = NewsItemAggregate()
        new_aggregate.title = news_item.news_item_data.title
        new_aggregate.description = news_item.news_item_data.review
        new_aggregate.created = news_item.news_item_data.collected
        new_aggregate.news_items.append(news_item)
        new_aggregate.osint_source_group_id = group_id
        db.session.add(new_aggregate)
        db.session.commit()

        NewsItemAggregateSearchIndex.prepare(new_aggregate)
        NewsItemAggregate.update_status(new_aggregate.id)

    @classmethod
    def update_status(cls, aggregate_id: int) -> None:
        """Update status.

        Args:
            aggregate_id (int): Aggregate ID
        """
        aggregate = cls.find(aggregate_id)

        if len(aggregate.news_items) == 0:
            NewsItemAggregateSearchIndex.remove(aggregate)
            db.session.delete(aggregate)
        else:
            aggregate.relevance = 0
            aggregate.read = True
            aggregate.important = False
            aggregate.likes = 0
            aggregate.dislikes = 0
            for news_item in aggregate.news_items:
                aggregate.relevance += news_item.relevance
                aggregate.likes += news_item.likes
                aggregate.dislikes += news_item.dislikes

                if news_item.important is True:
                    aggregate.important = True

                if news_item.read is False:
                    aggregate.read = False

    @classmethod
    def get_news_items_aggregate(cls, source_group_id: str, limit: dict) -> str:
        """Get news items aggregate.

        Args:
            source_group_id (str): Source group GUID
            limit (dict): The request body; its "limit" is the oldest creation time, as "%d.%m.%Y - %H:%M".

        Returns:
            str: The news item aggregates created after the limit, as JSON.
        """
        since = datetime.strptime(limit["limit"], "%d.%m.%Y - %H:%M").replace(tzinfo=TZ)
        news_item_aggregates = cls.query.filter(cls.osint_source_group_id == source_group_id).filter(cls.created > since).all()
        news_item_aggregate_schema = NewsItemAggregateSchema(many=True)
        return news_item_aggregate_schema.dumps(news_item_aggregates)

    @classmethod
    def get_news_items_aggregate_by_source_group(cls, source_group_id: str) -> list[NewsItemAggregate]:
        """Get news items aggregate by source group.

        Args:
            source_group_id (str): Source group GUID
        Returns:
            list[NewsItemAggregate]: News item aggregates
        """
        return cls.query.filter(cls.osint_source_group_id == source_group_id).all()


# The orders Assess lists aggregates in: the column sorted on, and whether descending. The id
# breaks ties, the same way.
SORT_KEYS: dict[str, tuple] = {
    "DATE_DESC": (NewsItemAggregate.created, True),
    "DATE_ASC": (NewsItemAggregate.created, False),
    "RELEVANCE_DESC": (NewsItemAggregate.relevance, True),
    "RELEVANCE_ASC": (NewsItemAggregate.relevance, False),
}


def make_cursor(aggregate: NewsItemAggregate, sort: str) -> str:
    """Where an aggregate stands in an order: its sort value and id, as ``value|id``.

    Args:
        aggregate (NewsItemAggregate): The aggregate.
        sort (str): One of SORT_KEYS.

    Returns:
        str: The cursor; ``parse_cursor`` reads it back.
    """
    if not sort.startswith("DATE"):
        return f"{aggregate.relevance or 0}|{aggregate.id}"
    created = aggregate.created.isoformat() if aggregate.created else ""
    return f"{created}|{aggregate.id}"


def parse_cursor(cursor: object, sort: str) -> tuple | None:
    """Read a cursor of ``make_cursor`` back, for the given order.

    Args:
        cursor (object): The cursor as the request gave it.
        sort (str): One of SORT_KEYS.

    Returns:
        tuple | None: ``(value, id)``, or None for a missing or malformed cursor.
    """
    if not isinstance(cursor, str) or "|" not in cursor:
        return None
    value, _, aggregate_id = cursor.rpartition("|")
    try:
        key = datetime.fromisoformat(value) if sort.startswith("DATE") else int(value)
        return key, int(aggregate_id)
    except ValueError:
        return None


class NewsItemAggregateSearchIndex(db.Model):
    """News item aggregate search index model.

    Attributes:
        id: ID
        data: Data
        news_item_aggregate_id: News item aggregate ID
    """

    id = db.Column(db.Integer, primary_key=True)
    data = db.Column(db.String)
    news_item_aggregate_id = db.Column(db.Integer, db.ForeignKey("news_item_aggregate.id"), index=True)

    @classmethod
    def remove(cls, aggregate: NewsItemAggregate) -> None:
        """Remove.

        Args:
            aggregate (NewsItemAggregate): Aggregate
        """
        search_index = cls.query.filter_by(news_item_aggregate_id=aggregate.id).first()
        if search_index is not None:
            db.session.delete(search_index)
            db.session.commit()

    @classmethod
    def prepare(cls, aggregate: NewsItemAggregate, *, commit: bool = True) -> None:
        """Prepare.

        Args:
            aggregate (NewsItemAggregate): Aggregate
            commit (bool): Commit the session. Storing collected items commits once per batch.
        """
        # A new aggregate, not flushed yet, cannot have a row: flush it for its id instead of
        # looking one up.
        search_index = None if aggregate.id is None else cls.query.filter_by(news_item_aggregate_id=aggregate.id).first()
        if search_index is None:
            if aggregate.id is None:
                db.session.flush()
            search_index = NewsItemAggregateSearchIndex()
            search_index.news_item_aggregate_id = aggregate.id
            db.session.add(search_index)

        data = aggregate.title
        data += " " + aggregate.description
        data += " " + aggregate.comments

        for news_item in aggregate.news_items:
            data += " " + news_item.news_item_data.title
            data += " " + news_item.news_item_data.review
            data += " " + news_item.news_item_data.content_plaintext
            data += " " + news_item.news_item_data.author
            data += " " + news_item.news_item_data.link

            for attribute in news_item.news_item_data.attributes:
                data += " " + attribute.value

        search_index.data = data.lower()
        if commit:
            db.session.commit()


class NewsItemDataNewsItemAttribute(db.Model):
    """News item data news item attribute model.

    Attributes:
        news_item_data_id: News item data ID
        news_item_attribute_id: News item attribute ID
    """

    news_item_data_id = db.Column(db.String, db.ForeignKey("news_item_data.id"), primary_key=True)
    news_item_attribute_id = db.Column(db.Integer, db.ForeignKey("news_item_attribute.id"), primary_key=True)

    @classmethod
    def find(cls, attribute_id: int) -> NewsItemAttribute | None:
        """Find news item attribute data.

        Args:
            attribute_id (int): Attribute ID
        Returns:
            News item attribute
        """
        return cls.query.filter(NewsItemDataNewsItemAttribute.news_item_attribute_id == attribute_id).scalar()


class NewsItemAggregateNewsItemAttribute(db.Model):
    """News item aggregate news item attribute model.

    Attributes:
        news_item_aggregate_id: News item aggregate ID
        news_item_attribute_id: News item attribute ID
    """

    news_item_aggregate_id = db.Column(db.Integer, db.ForeignKey("news_item_aggregate.id"), primary_key=True)
    news_item_attribute_id = db.Column(db.Integer, db.ForeignKey("news_item_attribute.id"), primary_key=True)


class ReportItemNewsItemAggregate(db.Model):
    """Report item news item aggregate model.

    Attributes:
        report_item_id: Report item ID
        news_item_aggregate_id: News item aggregate ID
    """

    report_item_id = db.Column(db.Integer, db.ForeignKey("report_item.id"), primary_key=True)
    # The primary key leads with the report: finding the reports of an aggregate needs its own index.
    news_item_aggregate_id = db.Column(db.Integer, db.ForeignKey("news_item_aggregate.id"), primary_key=True, index=True)

    @classmethod
    def assigned(cls, aggregate_id: int) -> bool:
        """Check if assigned.

        Args:
            aggregate_id (int): Aggregate ID
        Returns:
            bool: True if assigned, False otherwise
        """
        return db.session.query(db.exists().where(ReportItemNewsItemAggregate.news_item_aggregate_id == aggregate_id)).scalar()

    @classmethod
    def count(cls, aggregate_id: int) -> int:
        """Count.

        Args:
            aggregate_id (int): Aggregate ID
        Returns:
            int: Count
        """
        return cls.query.filter_by(news_item_aggregate_id=aggregate_id).count()

    @classmethod
    def counts_for_reports(cls, report_item_ids: list[int]) -> dict[int, int]:
        """How many aggregates each report item holds, in one query.

        Args:
            report_item_ids: Report item IDs.

        Returns:
            dict mapping report_item_id -> number of aggregates; reports with none are absent.
        """
        if not report_item_ids:
            return {}
        rows = (
            db.session.query(cls.report_item_id, func.count())
            .filter(cls.report_item_id.in_(report_item_ids))
            .group_by(cls.report_item_id)
            .all()
        )
        return dict(rows)

    @classmethod
    def counts_for_aggregates(cls, aggregate_ids: list[int]) -> dict[int, tuple[int, int]]:
        """Batch-compute (total_reports, completed_reports) per aggregate.

        Replaces the previous N+1 pattern of calling ``count()`` once per
        aggregate by issuing a single grouped query over the association
        table joined to ``ReportItem``. The COMPLETED state is resolved once
        via ``StateDefinition`` (matching the semantics used elsewhere, e.g.
        ``ReportItem.get_by_filter``).

        Args:
            aggregate_ids: Aggregate IDs to compute counts for.

        Returns:
            dict mapping aggregate_id -> (total_reports, completed_reports).
            Aggregates with no report items are absent from the dict; callers
            should default missing keys to (0, 0).
        """
        if not aggregate_ids:
            return {}

        # Late import to avoid circular dependency (report_item imports news_item).
        from model.report_item import ReportItem  # noqa: PLC0415
        from model.state import StateDefinition, StateEnum  # noqa: PLC0415

        completed_state = StateDefinition.get_by_name(StateEnum.COMPLETED.value)
        completed_state_id = completed_state.id if completed_state else None

        # Total reports per aggregate (one grouped query).
        total_rows = (
            db.session.query(ReportItemNewsItemAggregate.news_item_aggregate_id, db.func.count(ReportItemNewsItemAggregate.report_item_id))
            .filter(ReportItemNewsItemAggregate.news_item_aggregate_id.in_(aggregate_ids))
            .group_by(ReportItemNewsItemAggregate.news_item_aggregate_id)
            .all()
        )

        result: dict[int, tuple[int, int]] = {}
        for agg_id, total in total_rows:
            result[agg_id] = (total, 0)

        # Completed reports per aggregate (one grouped query on a joined query).
        # Only run when a COMPLETED state exists; otherwise completed stays 0 for all.
        if completed_state_id is not None:
            completed_rows = (
                db.session.query(
                    ReportItemNewsItemAggregate.news_item_aggregate_id,
                    db.func.count(ReportItemNewsItemAggregate.report_item_id),
                )
                .join(ReportItem, ReportItemNewsItemAggregate.report_item_id == ReportItem.id)
                .filter(
                    ReportItemNewsItemAggregate.news_item_aggregate_id.in_(aggregate_ids),
                    ReportItem.state_id == completed_state_id,
                )
                .group_by(ReportItemNewsItemAggregate.news_item_aggregate_id)
                .all()
            )
            for agg_id, completed in completed_rows:
                if agg_id in result:
                    total_existing = result[agg_id][0]
                    result[agg_id] = (total_existing, completed)

        return result
