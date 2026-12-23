"""This module contains the ReportItem class and its associated schema.

The ReportItem class represents a report item, which is a component of a larger report. It contains attributes such as ID, UUID, title,
created timestamp, and more. The class also includes methods for finding report item attributes by ID.

The module also defines several schemas for creating and validating report items and their attributes.
"""

from __future__ import annotations

import base64
import math
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from managers.cve_import import CvdImport
    from model.user import User

import uuid as uuid_generator
from datetime import datetime, timedelta
from http import HTTPStatus

import sqlalchemy
from managers import content_language, cve_publication, gcve_publication, translation_status
from managers.db_manager import db
from managers.link_references import LINK_TYPES, generate_link_key, link_url
from marshmallow import ValidationError, fields, post_load, pre_load
from model.acl_entry import ACLEntry
from model.attribute import Attribute
from model.cve_assignment import CveAssignment
from model.gcve_assignment import GcveAssignment
from model.news_item import NewsItemAggregate, ReportItemNewsItemAggregate
from model.organization_gna import OrganizationGna, cvd_organization_for, cvd_organizations, cvd_targets
from model.report_item_type import DEFAULT_ICON, AttributeGroupItem, ReportItemType, ReportTypeDisabledError
from model.setting import Setting
from model.state import StateDefinition, StateEntityTypeEnum, StateEnum, StateManager
from model.tag import Tag, report_item_tag, set_item_tags
from model.translation import ORIGIN_AI, ORIGIN_MANUAL, TITLE_FIELDS, ReportItemAttributeTranslation, ReportItemTranslation, sql_source_hash
from shared.common import TZ
from shared.gcve import CVD_LANGUAGE, CVD_TYPE_KEY, cvd_fields
from shared.log_manager import logger
from shared.schema.acl_entry import ItemType
from shared.schema.attribute import AttributeType
from shared.schema.news_item import NewsItemAggregateIdSchema, NewsItemAggregateSchema
from shared.schema.report_item import (
    RemoteReportItemSchema,
    ReportItemAttributeBaseSchema,
    ReportItemBaseSchema,
    ReportItemIdSchema,
    ReportItemPresentationSchema,
    ReportItemRemoteSchema,
    ReportItemSchema,
)
from sqlalchemy import and_, func, or_, orm, text
from sqlalchemy.sql.expression import cast

# The plain form of a number: an integer or a decimal, with a point or a comma (see NUMBER_TEXT).
NUMBER_VALUE = re.compile(r"[+-]?\d+(?:[.,]\d+)?")
# The keys of an update request that can change what a report says: its titles, and a value
# (changed, added or deleted). A request with none of them leaves a published record as it is.
CONTENT_EDIT_KEYS = frozenset({"title", "title_prefix", "attribute_id"})
# The title of a report among its fields: the id editors lock it by, and what it is called in a list of fields.
TITLE_FIELD_ID = "title"
TITLE_FIELD_TITLE = "Title"


def number_value_problem(attribute_type: object, title: str | None, value: object) -> str | None:
    """Why a value cannot be stored in a field of this attribute type; None when it can.

    Only Number fields are checked. The form already limits them to numbers, but the API took
    any text, and templates print these values where a number is expected - a chart's data
    inside a script, for one.

    Args:
        attribute_type: The ``AttributeType`` of the field's attribute (None when unknown).
        title: The field's title, to name it in the reason.
        value: The submitted value; an empty one (a row just added, a cleared field) is fine.

    Returns:
        str | None: The reason, or None.
    """
    if attribute_type != AttributeType.NUMBER or value is None or value == "":
        return None
    if _is_number(value):
        return None
    return f"{title or 'The field'}: the value must be a number"


def _group_item_number_problem(group_item: AttributeGroupItem | None, value: object) -> str | None:
    """`number_value_problem` for a value of a field of a report type."""
    if group_item is None or group_item.attribute is None:
        return None
    return number_value_problem(group_item.attribute.type, group_item.title, value)


# What a Number field may hold as text: the plain form, with an exponent when the number is very
# small or very large - JavaScript writes 0.0000001 as "1e-7", and that is what the form's number
# input then sends. ASCII digits only: these values are printed where a number is read.
NUMBER_TEXT = re.compile(NUMBER_VALUE.pattern + r"(?:[eE][+-]?\d+)?", re.ASCII)


def _is_number(value: object) -> bool:
    """Whether a value is a finite number: a JSON number, or text that is one (see NUMBER_TEXT)."""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    if not isinstance(value, str) or not NUMBER_TEXT.fullmatch(value.strip()):
        return False
    return math.isfinite(float(value.strip().replace(",", ".")))


def _number_as_stored(group_item: AttributeGroupItem | None, value: object) -> object:
    """What a Number field stores for a JSON number: its text, as the column holds text.

    Any other value, and any value of another field type, is handed back as it is.
    """
    is_number_field = group_item is not None and group_item.attribute is not None and group_item.attribute.type == AttributeType.NUMBER
    if is_number_field and isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return value


class ReportItemAttribute(db.Model):
    """A class representing an attribute of a report item.

    Attributes:
        id (int): The unique identifier of the attribute.
        value (str): The value of the attribute.
        value_description (str): The description of the attribute value.
        binary_mime_type (str): The MIME type of the binary data, if applicable.
        binary_data (bytes): The binary data associated with the attribute.
        binary_size (int): The size of the binary data in bytes.
        binary_description (str): The description of the binary data.
        created (datetime): The timestamp of when the attribute was created.
        last_updated (datetime): The timestamp of when the attribute was last updated.
        version (int): The version number of the attribute.
        current (bool): Indicates whether the attribute is the current version.
        attribute_group_item_id (int): The ID of the attribute group item that the attribute belongs to.
        attribute_group_item (AttributeGroupItem): The attribute group item that the attribute belongs to.
        attribute_group_item_title (str): The title of the attribute group item.
        report_item_id (int): The ID of the report item that the attribute belongs to.
        report_item (ReportItem): The report item that the attribute belongs to.
        user_id (int): The ID of the user who created the attribute.
        user (User): The user who created the attribute.
        translations (list): The value translated into the report type's languages.
    """

    id = db.Column(db.Integer, primary_key=True)
    value = db.Column(db.String(), nullable=False)
    value_description = db.Column(db.String())
    binary_mime_type = db.Column(db.String())
    binary_data = orm.deferred(db.Column(db.LargeBinary))
    binary_size = db.Column(db.Integer)
    binary_description = db.Column(db.String())
    created = db.Column(db.DateTime, default=datetime.now)
    last_updated = db.Column(db.DateTime, default=datetime.now)

    version = db.Column(db.Integer, default=1)
    current = db.Column(db.Boolean, default=True)

    attribute_group_item_id = db.Column(db.Integer, db.ForeignKey("attribute_group_item.id"))
    # for nice output there should be order_by also for AttributeGroup.index
    # but there is problem reference sub table: AttributeGroupItem.attribute_group.index so we use .id
    attribute_group_item = db.relationship(
        "AttributeGroupItem",
        viewonly=True,
        lazy="joined",
        order_by=lambda: [AttributeGroupItem.index, ReportItemAttribute.id],
    )
    attribute_group_item_title = db.Column(db.String)

    report_item_id = db.Column(db.Integer, db.ForeignKey("report_item.id"), nullable=True, index=True)
    report_item = db.relationship("ReportItem", back_populates="attributes")

    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    user = db.relationship("User")

    # The database deletes them with the value (ON DELETE CASCADE); passive_deletes leaves it to it.
    translations = db.relationship(
        ReportItemAttributeTranslation,
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )

    def translation(self, language: str) -> ReportItemAttributeTranslation | None:
        """The value's translation into ``language``, if there is one.

        Args:
            language (str): ISO 639-1 code.

        Returns:
            ReportItemAttributeTranslation | None: The translation.
        """
        return next((translation for translation in self.translations if translation.language == language), None)

    def __init__(
        self,
        id: int,  #  noqa: A002, ARG002
        value: str,
        value_description: str,
        binary_mime_type: str,
        binary_size: int,
        binary_description: str,
        attribute_group_item_id: int,
        attribute_group_item_title: str,
    ) -> None:
        """Initialize a ReportItem object.

        Args:
            id (int): The ID of the report item.
            value (str): The value of the report item.
            value_description (str): The description of the value.
            binary_mime_type (str): The MIME type of the binary data.
            binary_size (int): The size of the binary data.
            binary_description (str): The description of the binary data.
            attribute_group_item_id (int): The ID of the attribute group item.
            attribute_group_item_title (str): The title of the attribute group item.
        """
        self.id = None
        self.value = value
        self.value_description = value_description
        self.binary_mime_type = binary_mime_type
        self.binary_size = binary_size
        self.binary_description = binary_description
        self.attribute_group_item_id = attribute_group_item_id
        self.attribute_group_item_title = attribute_group_item_title

    @classmethod
    def find(cls, attribute_id: int) -> ReportItemAttribute:
        """Find a report item attribute by its ID.

        Args:
            attribute_id (int): The ID of the attribute to find.

        Returns:
            The report item attribute with the specified ID, or None if not found.

        """
        return db.session.get(cls, attribute_id)


class NewReportItemAttributeSchema(ReportItemAttributeBaseSchema):
    """Schema for creating a new report item attribute.

    This schema is used to validate and deserialize data for creating a new report item attribute.

    Args:
        ReportItemAttributeBaseSchema -- The base schema for report item attributes.

    Returns:
        An instance of the ReportItemAttribute class.
    """

    @pre_load
    def normalize_scalar_value(self, data: dict, **kwargs) -> dict:  # noqa: ARG002, ANN003
        """Normalize the scalar value.

        This method normalizes the scalar value before it is used to create a ReportItemAttribute object.

        Args:
            data (dict): A dictionary containing the data for the report item attribute.
            **kwargs: Additional keyword arguments from marshmallow.

        Returns:
            dict: The normalized data dictionary.
        """
        value = data.get("value")
        if isinstance(value, bool):
            data = {**data, "value": str(value).lower()}
        elif isinstance(value, (int, float)):
            data = {**data, "value": str(value)}
        return data

    @post_load
    def make_report_item_attribute(self, data: dict, **kwargs) -> ReportItemAttribute:  # noqa: ARG002, ANN003
        """Create a report item attribute.

        This method takes in data and creates a ReportItemAttribute object.

        Args:
            data (dict): A dictionary containing the data for the report item attribute.
            **kwargs: Additional keyword arguments from marshmallow.

        Returns:
            ReportItemAttribute: The created report item attribute object.
        """
        return ReportItemAttribute(**data)


class NewReportItemSchema(ReportItemBaseSchema):
    """Schema for creating a new report item.

    This schema defines the structure and validation rules for creating a new report item.

    Args:
        ReportItemBaseSchema -- The base schema for report items.

    Returns:
        An instance of the NewReportItemSchema class.
    """

    news_item_aggregates = fields.Nested(NewsItemAggregateIdSchema, many=True, load_default=[])
    remote_report_items = fields.Nested(ReportItemIdSchema, many=True, load_default=[])
    attributes = fields.Nested(NewReportItemAttributeSchema, many=True)

    @post_load
    def make(self, data: dict, **kwargs) -> ReportItem:  # noqa: ARG002, ANN003
        """Create a new ReportItem object.

        Args:
            data (dict): A dictionary containing the data for the ReportItem.
            **kwargs: Additional keyword arguments from marshmallow.

        Returns:
            ReportItem: A new ReportItem object.
        """
        return ReportItem(**data)


class ReportItemRemoteReportItem(db.Model):
    """A class representing the relationship between a report item and a remote report item.

    Args:
        db -- The database object used for defining the model.
    """

    report_item_id = db.Column(db.Integer, db.ForeignKey("report_item.id"), primary_key=True)
    remote_report_item_id = db.Column(db.Integer, db.ForeignKey("report_item.id"), primary_key=True)


class ReportItem(db.Model):
    """A class representing a report item.

    Attributes:
        id (int): The unique identifier of the report item.
        uuid (str): The UUID of the report item.
        title (str): The title of the report item.
        title_prefix (str): The prefix of the report item title.
        created (datetime): The datetime when the report item was created.
        last_updated (datetime): The datetime when the report item was last updated.
        user_id (int): The ID of the user associated with the report item.
        user (User): The user associated with the report item.
        remote_user (str): The remote user associated with the report item.
        report_item_type_id (int): The ID of the report item type associated with the report item.
        report_item_type (ReportItemType): The report item type associated with the report item.
        news_item_aggregates (list): The list of news item aggregates associated with the report item.
        remote_report_items (list): The list of remote report items associated with the report item.
        attributes (list): The list of attributes associated with the report item.
        report_item_cpes (list): The list of report item CPES associated with the report item.
        language (str): The language the report is written in (ISO 639-1); None while not set.
        translations (list): Its name and name prefix translated into the report type's languages.
        subtitle (str): The subtitle of the report item.
        tag (str): The tag of the report item.
    """

    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(db.String(64))

    title = db.Column(db.String())
    title_prefix = db.Column(db.String())
    language = db.Column(db.String(8), nullable=True)

    created = db.Column(db.DateTime, default=datetime.now)
    last_updated = db.Column(db.DateTime, default=datetime.now)

    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    user = db.relationship("User", foreign_keys=[user_id], viewonly=True)
    remote_user = db.Column(db.String())
    updated_by = db.Column(db.String, nullable=True)

    # A CVD Report's organization (its author's): its GNA number and CVE Services account publish it.
    organization_id = db.Column(db.Integer, db.ForeignKey("organization.id", ondelete="SET NULL"), nullable=True, index=True)
    organization = db.relationship("Organization", viewonly=True)

    report_item_type_id = db.Column(db.Integer, db.ForeignKey("report_item_type.id"), nullable=True)
    report_item_type = db.relationship("ReportItemType", viewonly=True)

    state_id = db.Column(db.Integer, db.ForeignKey("state.id"), nullable=True)
    state = db.relationship(StateDefinition, lazy="select")  # must be "select" to avoid join issues in get()

    news_item_aggregates = db.relationship("NewsItemAggregate", secondary="report_item_news_item_aggregate")

    remote_report_items = db.relationship(
        "ReportItem",
        secondary="report_item_remote_report_item",
        primaryjoin=lambda: ReportItemRemoteReportItem.report_item_id == ReportItem.id,
        secondaryjoin=lambda: ReportItemRemoteReportItem.remote_report_item_id == ReportItem.id,
    )

    # Ordered by id: values of one attribute have no ordering column, so their id order is the
    # order the GUI shows, link citations are numbered in, and reordering in the GUI relies on.
    attributes = db.relationship(
        "ReportItemAttribute",
        back_populates="report_item",
        cascade="all, delete-orphan",
        lazy="joined",
        order_by="ReportItemAttribute.id",
    )

    report_item_cpes = db.relationship("ReportItemCpe", cascade="all, delete-orphan")

    translations = db.relationship(
        ReportItemTranslation,
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )

    # The admin tags people put on it; the built-in ones are worked out (see translation_status).
    tags = db.relationship(Tag, secondary=report_item_tag, viewonly=True, lazy="selectin")

    # The GCVE identifier of a CVD Report (see model.gcve_assignment). It outlives the report:
    # the database unlinks it when the report is deleted.
    gcve_assignment = db.relationship(GcveAssignment, uselist=False, back_populates="report_item", lazy="selectin", passive_deletes=True)
    # The CVE IDs reserved for a CVD Report through CVE Services (see model.cve_assignment), oldest
    # first: rejected ones stay, at most one is live.
    cve_assignments = db.relationship(
        CveAssignment,
        back_populates="report_item",
        lazy="selectin",
        passive_deletes=True,
        order_by=CveAssignment.id,
    )

    def __init__(
        self,
        id: int,  # noqa: A002
        uuid: str,
        title: str,
        title_prefix: str,
        report_item_type_id: int,
        state_id: int,
        news_item_aggregates: list,
        remote_report_items: list,
        attributes: list,
    ) -> None:
        """Initialize a new instance of the ReportItem class."""
        self.id = id

        if uuid is None:
            self.uuid = str(uuid_generator.uuid4())
        else:
            self.uuid = uuid

        self.title = title
        self.title_prefix = title_prefix
        self.report_item_type_id = report_item_type_id
        self.state_id = state_id
        self.attributes = attributes
        self.report_item_cpes = []
        self.subtitle = ""

        self.news_item_aggregates = []
        for news_item_aggregate in news_item_aggregates:
            self.news_item_aggregates.append(NewsItemAggregate.find(news_item_aggregate.id))

        self.remote_report_items = []
        for remote_report_item in remote_report_items:
            self.remote_report_items.append(ReportItem.find(remote_report_item.id))

    @orm.reconstructor
    def reconstruct(self) -> None:
        """Reconstructs the report item."""
        self.subtitle = ""

    @property
    def tag(self) -> str:
        """The icon the report shows: its type's."""
        return self.report_item_type.tag if self.report_item_type is not None else DEFAULT_ICON

    def title_translation(self, language: str, field: str) -> ReportItemTranslation | None:
        """The translation of the name or name prefix into ``language``, if there is one.

        Args:
            language (str): ISO 639-1 code.
            field (str): "title" or "title_prefix".

        Returns:
            ReportItemTranslation | None: The translation.
        """
        return next((row for row in self.translations if row.language == language and row.field == field), None)

    @property
    def title_translations(self) -> dict[str, dict[str, str]]:
        """Translated name and prefix per language, for lists that show the GUI's language.

        Returns:
            dict[str, dict[str, str]]: ``{language: {"title": ..., "title_prefix": ...}}``.
        """
        result: dict[str, dict[str, str]] = {}
        for row in self.translations:
            if row.value:
                result.setdefault(row.language, {})[row.field] = row.value
        return result

    @property
    def tag_ids(self) -> list[int]:
        """The ids of the admin tags on the report."""
        return [tag.id for tag in self.tags]

    @property
    def translation_status(self) -> dict[str, str]:
        """Its translation status per language, as built-in tag keys (see managers/translation_status.py)."""
        return translation_status.report_status(self)

    @property
    def type_languages(self) -> list[str]:
        """The languages of the report's type, for products to offer as their language tabs.

        Returns:
            list[str]: ISO 639-1 codes.
        """
        return list(self.report_item_type.languages or []) if self.report_item_type is not None else []

    def variant_languages(self) -> list[str]:
        """The languages this report is translated into: its type's, minus its own.

        Returns:
            list[str]: ISO 639-1 codes; empty while the report's own language is not set.
        """
        if not self.language or self.report_item_type is None:
            return []
        return [language for language in self.report_item_type.languages or [] if language != self.language]

    @property
    def gcve_id(self) -> str | None:
        """The GCVE identifier of a CVD Report; None for any other report."""
        return self.gcve_assignment.gcve_id if self.gcve_assignment is not None else None

    @property
    def cve_assignment(self) -> CveAssignment | None:
        """The live CVE ID reserved for it through CVE Services; None when it has none."""
        return next((assignment for assignment in getattr(self, "cve_assignments", None) or [] if assignment.live), None)

    @property
    def cve_status(self) -> dict | None:
        """Where its CVE record stands, as the GUI shows it: the live ID, else the last rejected one."""
        assignments = getattr(self, "cve_assignments", None) or []
        shown = self.cve_assignment or (assignments[-1] if assignments else None)
        return shown.to_json() if shown is not None else None

    @property
    def is_cvd(self) -> bool:
        """Whether it is a CVD Report (the shipped type that publishes GCVE records)."""
        return self.report_item_type is not None and self.report_item_type.system_key == CVD_TYPE_KEY

    @property
    def cvd_organization(self) -> dict | None:
        """What a CVD Report's organization publishes it as (see model.organization_gna.cvd_targets); None for others."""
        organization = getattr(self, "organization", None)
        return cvd_targets(organization) if organization is not None else None

    @property
    def gna_short_name(self) -> str | None:
        """The short name of the GNA its GCVE identifier is from (else of its organization's); None while unknown."""
        assignment = getattr(self, "gcve_assignment", None)
        gna = OrganizationGna.find_by_gna(assignment.gna_id) if assignment is not None else None
        gna = gna or OrganizationGna.for_organization(getattr(self, "organization_id", None))
        return gna.short_name if gna is not None else None

    @property
    def has_publication_ids(self) -> bool:
        """Whether it holds a GCVE identifier or a live CVE ID (its organization is fixed from then on)."""
        return getattr(self, "gcve_assignment", None) is not None or self.cve_assignment is not None

    @staticmethod
    def _link_type(attribute_group_item_id: int | None) -> str | None:
        """The type of a citable link attribute group item (LINK, or a CVD Report's REFERENCE); None otherwise."""
        group_item = AttributeGroupItem.find(attribute_group_item_id) if attribute_group_item_id is not None else None
        type_name = group_item.attribute.type.name if group_item and group_item.attribute and group_item.attribute.type else None
        return type_name if type_name in LINK_TYPES else None

    @classmethod
    def _is_link_attribute(cls, attribute_group_item_id: int | None) -> bool:
        """Tell whether values of the attribute group item are citable links (type LINK or REFERENCE)."""
        return cls._link_type(attribute_group_item_id) is not None

    def _link_attributes(self) -> list[ReportItemAttribute]:
        """Return the LINK values of this report item in display order: by group, group item and id."""

        def position(attribute: ReportItemAttribute) -> tuple:
            group_item = attribute.attribute_group_item
            group = group_item.attribute_group if group_item else None
            return (
                getattr(group, "index", None) or 0,
                getattr(group_item, "index", None) or 0,
                attribute.id is None,
                attribute.id or 0,
            )

        return sorted(
            (attribute for attribute in self.attributes if self._is_link_attribute(attribute.attribute_group_item_id)),
            key=position,
        )

    @property
    def links(self) -> list[dict]:
        """The citable links of this report item ({key, url}), in display order."""
        links = []
        for attribute in self._link_attributes():
            url = link_url(self._link_type(attribute.attribute_group_item_id), attribute.value)
            if url:
                links.append({"key": attribute.value_description, "url": url})
        return links

    def ensure_link_keys(self) -> None:
        """Give every LINK value a stable key (kept in value_description) that text can cite.

        Keys the values already have are kept; a missing key, or one an earlier value already
        uses, is replaced by a fresh one.
        """
        link_attributes = self._link_attributes()
        taken = {attribute.value_description for attribute in link_attributes if attribute.value_description}
        seen: set[str] = set()
        for attribute in link_attributes:
            if not attribute.value_description or attribute.value_description in seen:
                attribute.value_description = generate_link_key(taken | seen)
            seen.add(attribute.value_description)

    @classmethod
    def find(cls, report_item_id: int) -> ReportItem:
        """Find a report item by its ID.

        Args:
            report_item_id (int): The ID of the report item.

        Returns:
            The report item with the specified ID.
        """
        return db.session.get(cls, report_item_id)

    @classmethod
    def find_by_uuid(cls, report_item_uuid: str) -> ReportItem:
        """Find a report item by its UUID.

        Args:
            report_item_uuid (str): The UUID of the report item.

        Returns:
            The report item with the specified UUID.
        """
        return cls.query.filter_by(uuid=report_item_uuid).first()

    @classmethod
    def allowed_with_acl(cls, report_item_id: int, user: User, see: bool, access: bool, modify: bool) -> bool:
        """Check if the user is allowed to perform actions on a report item based on ACL.

        Args:
            report_item_id (int): The ID of the report item.
            user (User): The user object.
            see (bool): Whether the user can see the report item.
            access (bool): Whether the user can access the report item.
            modify (bool): Whether the user can modify the report item.

        Returns:
            bool: True if the user is allowed, False otherwise.
        """
        query = db.session.query(ReportItem.id).distinct().group_by(ReportItem.id).filter(ReportItem.id == report_item_id)

        query = query.outerjoin(
            ACLEntry,
            and_(
                cast(ReportItem.report_item_type_id, sqlalchemy.String) == ACLEntry.item_id,
                ACLEntry.item_type == ItemType.REPORT_ITEM_TYPE,
            ),
        )

        query = ACLEntry.apply_query(query, user, see, access, modify)

        return query.scalar() is not None

    @classmethod
    def get_for_sync(cls, last_synced: datetime, report_item_types: list) -> tuple[list, datetime]:
        """Retrieve report items for synchronization.

        This method retrieves report items that have been updated since the last synchronization time,
        and belong to the specified report item types.

        Args:
            last_synced (datetime): The last synchronization time.
            report_item_types (list): A list of report item types.

        Returns:
            tuple: A tuple containing two elements:
                - items (list): A list of report items that need to be synchronized.
                - last_sync_time (datetime): The current synchronization time.
        """
        report_item_type_ids = set()
        for report_item_type in report_item_types:
            report_item_type_ids.add(report_item_type.id)

        last_sync_time = datetime.now(TZ)

        query = cls.query.filter(
            ReportItem.last_updated >= last_synced,
            ReportItem.last_updated <= last_sync_time,
            ReportItem.report_item_type_id.in_(report_item_type_ids),
        )

        report_items = query.all()

        for report_item in report_items:
            for attribute in report_item.attributes:
                attribute.attribute_group_item_title = attribute.attribute_group_item.title

        report_item_remote_schema = ReportItemRemoteSchema(many=True)
        items = report_item_remote_schema.dump(report_items)

        return items, last_sync_time

    @classmethod
    def get(cls, group: str, filter: dict, offset: int, limit: int, user: User) -> tuple[list, int]:  # noqa: A002
        """Retrieve report items based on specified criteria.

        Args:
            group (str): The remote user group.
            filter (dict): The filter criteria.
            offset (int): The offset for pagination.
            limit (int): The limit for pagination.
            user (str): The user performing the query.

        Returns:
            tuple: A tuple containing the list of report items and the total count.
        """
        query = (
            db.session.query(
                ReportItem,
                func.count().filter(ACLEntry.id > 0).label("acls"),
                func.count().filter(ACLEntry.access.is_(True)).label("access"),
                func.count().filter(ACLEntry.modify.is_(True)).label("modify"),
            )
            .distinct()
            .group_by(ReportItem.id)
        )

        query = query.filter(ReportItem.remote_user == group) if group else query.filter(ReportItem.remote_user.is_(None))

        query = query.outerjoin(
            ACLEntry,
            and_(
                cast(ReportItem.report_item_type_id, sqlalchemy.String) == ACLEntry.item_id,
                ACLEntry.item_type == ItemType.REPORT_ITEM_TYPE,
            ),
        )
        query = ACLEntry.apply_query(query, user, see=True, access=False, modify=False)

        search_string = filter.get("search", "")
        if search_string:
            search_string = f"%{search_string}%"
            query = query.join(ReportItemAttribute, ReportItem.id == ReportItemAttribute.report_item_id).filter(
                or_(
                    ReportItemAttribute.value.ilike(search_string),
                    ReportItem.title.ilike(search_string),
                    ReportItem.title_prefix.ilike(search_string),
                    # Translations count too, so a report is found by its name in any language.
                    sqlalchemy.exists().where(
                        and_(
                            ReportItemTranslation.report_item_id == ReportItem.id,
                            ReportItemTranslation.value.ilike(search_string),
                        ),
                    ),
                    sqlalchemy.exists().where(
                        and_(
                            ReportItemAttributeTranslation.report_item_attribute_id == ReportItemAttribute.id,
                            ReportItemAttributeTranslation.value.ilike(search_string),
                        ),
                    ),
                ),
            )

        if filter.get("type"):
            query = query.filter(
                ReportItem.report_item_type_id.in_(db.session.query(ReportItemType.id).filter(ReportItemType.system_key == filter["type"])),
            )

        if filter.get("report_item_type_id"):
            query = query.filter(ReportItem.report_item_type_id == filter["report_item_type_id"])

        if "completed" in filter:
            completed_state = StateDefinition.get_by_name(StateEnum.COMPLETED.value)
            if completed_state:
                if filter["completed"].lower() == "true":
                    query = query.filter(ReportItem.state_id == completed_state.id)
                else:
                    query = query.filter(or_(ReportItem.state_id != completed_state.id, ReportItem.state_id.is_(None)))

        query = cls._filter_tags_and_translation(query, filter)

        if "range" in filter:
            date_limit = datetime.now(TZ)
            if filter["range"] == "TODAY":
                date_limit = date_limit.replace(hour=0, minute=0, second=0, microsecond=0)

            if filter["range"] == "WEEK":
                # Monday of this week, which may lie in the month before: a day number below 1 is no date.
                date_limit = (date_limit - timedelta(days=date_limit.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)

            if filter["range"] == "MONTH":
                date_limit = date_limit.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

            if filter["range"] == "LAST_7_DAYS":
                date_limit = date_limit - timedelta(days=7)

            if filter["range"] == "LAST_31_DAYS":
                date_limit = date_limit - timedelta(days=31)

            query = query.filter(ReportItem.created >= date_limit)

        if "sort" in filter:
            if filter["sort"] == "DATE_DESC":
                query = query.order_by(db.desc(ReportItem.created))

            elif filter["sort"] == "DATE_ASC":
                query = query.order_by(db.asc(ReportItem.created))

        return query.offset(offset).limit(limit).all(), query.count()

    @classmethod
    def _filter_tags_and_translation(cls, query: orm.Query, filter: dict) -> orm.Query:  # noqa: A002
        """Narrow the list to reports with any of ``filter["tags"]``, and by translation status.

        ``filter["translation"]`` is ``needs`` or ``unreviewed`` (with ``translation_language``),
        or ``not_set`` for reports whose language is not set.
        """
        tag_ids = filter.get("tags")
        if tag_ids:
            query = query.filter(
                sqlalchemy.exists().where(report_item_tag.c.report_item_id == ReportItem.id, report_item_tag.c.tag_id.in_(tag_ids)),
            )
        kind = filter.get("translation")
        if kind == "not_set":
            return query.filter(ReportItem.language.is_(None))
        language = filter.get("translation_language")
        if kind in ("needs", "unreviewed") and language:
            query = query.filter(cls.translation_condition(language, needs=kind == "needs"))
        return query

    @staticmethod
    def translation_condition(language: str, *, needs: bool) -> sqlalchemy.ColumnElement[bool]:
        """SQL for a report that its type offers in ``language`` and that, in that language, ...

        - with ``needs``: has a field without a current translation - its name, its prefix or a
          translatable field with a value (missing, partly translated or outdated);
        - otherwise: has a current translation that AI made and nobody has edited since.

        Its tables are aliased, so it never correlates with the joins of the query it goes in.

        Args:
            language (str): ISO 639-1 code.
            needs (bool): Which of the two.

        Returns:
            The condition.
        """
        report_type = orm.aliased(ReportItemType)
        title_row = orm.aliased(ReportItemTranslation)
        value = orm.aliased(ReportItemAttribute)
        value_row = orm.aliased(ReportItemAttributeTranslation)
        group_item = orm.aliased(AttributeGroupItem)
        attribute = orm.aliased(Attribute)

        def current_title(field: str) -> sqlalchemy.ColumnElement[bool]:
            conditions = [
                title_row.report_item_id == ReportItem.id,
                title_row.language == language,
                title_row.field == field,
                func.coalesce(title_row.value, "") != "",
                title_row.source_hash == sql_source_hash(getattr(ReportItem, field)),
            ]
            if not needs:
                conditions.append(title_row.origin == ORIGIN_AI)
            return sqlalchemy.exists().where(*conditions)

        current_value = [
            value_row.report_item_attribute_id == value.id,
            value_row.language == language,
            func.coalesce(value_row.value, "") != "",
            value_row.source_hash == sql_source_hash(value.value),
        ]
        if not needs:
            current_value.append(value_row.origin == ORIGIN_AI)
        translatable = [
            value.report_item_id == ReportItem.id,
            func.coalesce(value.value, "") != "",
            group_item.id == value.attribute_group_item_id,
            group_item.translate.is_(True),
            attribute.id == group_item.attribute_id,
            attribute.type.in_([AttributeType[name] for name in content_language.TRANSLATABLE_TYPES]),
        ]
        offered = and_(
            ReportItem.language.isnot(None),
            ReportItem.language != language,
            sqlalchemy.exists().where(report_type.id == ReportItem.report_item_type_id, report_type.languages.contains([language])),
        )
        if needs:
            untranslated = or_(
                ~current_title("title"),
                and_(func.coalesce(ReportItem.title_prefix, "") != "", ~current_title("title_prefix")),
                sqlalchemy.exists().where(*translatable, ~sqlalchemy.exists().where(*current_value)),
            )
            return and_(offered, untranslated)
        by_ai = or_(
            current_title("title"),
            current_title("title_prefix"),
            sqlalchemy.exists().where(*translatable, sqlalchemy.exists().where(*current_value)),
        )
        return and_(offered, by_ai)

    @classmethod
    def identical(cls, uuid: str) -> bool:
        """Check if a report item with the given UUID exists.

        Args:
            uuid (str): The UUID of the report item to check.

        Returns:
            True if a report item with the given UUID exists, False otherwise.
        """
        return db.session.query(db.exists().where(ReportItem.uuid == uuid)).scalar()

    @classmethod
    def get_by_cpe(cls, cpes: list[str]) -> list[str]:
        """Retrieve report items by Common Platform Enumeration (CPE).

        This method queries the database to retrieve report items that match the provided CPEs.

        Args:
            cpes (list): A list of CPEs to search for.

        Returns:
            list: A list of report item IDs that match the provided CPEs.
        """
        if len(cpes) > 0:
            query_string = "SELECT DISTINCT report_item_id FROM report_item_cpe WHERE value LIKE ANY(:cpes) OR {}"
            params = {"cpes": cpes}
            inner_query = ""
            for i in range(len(cpes)):
                if i > 0:
                    inner_query += " OR "
                param = "cpe" + str(i)
                inner_query += ":" + param + " LIKE value"
                params[param] = cpes[i]

            result = db.session.execute(text(query_string.format(inner_query)), params)
            return [row[0] for row in result]

        return []

    @classmethod
    def get_json(cls, group: str, filter: dict, offset: int, limit: int, user: User) -> dict:  # noqa: A002
        """Get the JSON representation of report items.

        This method retrieves report items based on the provided parameters and returns them in JSON format.

        Args:
            group (str): The group parameter.
            filter (str): The filter parameter.
            offset (int): The offset parameter.
            limit (int): The limit parameter.
            user (str): The user parameter.

        Returns:
            dict: A dictionary containing the total count of report items and a list of report items in JSON format.
        """
        results, count = cls.get(group, filter, offset, limit, user)
        report_items = []
        initial_state = StateDefinition.get_initial_state(StateEntityTypeEnum.REPORT_ITEM.value)
        # The news item count of every report on the page in one query, not by loading each
        # report's aggregates (with their news items) one report at a time.
        news_items_counts = ReportItemNewsItemAggregate.counts_for_reports([result.ReportItem.id for result in results])

        for result in results:
            report_item = result.ReportItem
            report_item.see = True
            report_item.access = result.access > 0 or result.acls == 0
            # Synchronized report items are always read-only, even if their local
            # report-item type ACL would otherwise permit modification.
            report_item.modify = False if group else result.modify > 0 or result.acls == 0
            report_item.news_items_count = news_items_counts.get(report_item.id, 0)
            if not report_item.state and initial_state:
                report_item.state = initial_state
            report_items.append(report_item)

        report_items_schema = ReportItemPresentationSchema(many=True)
        return {"total_count": count, "items": report_items_schema.dump(report_items)}

    @classmethod
    def get_detail_json(cls, id: str) -> dict:  # noqa: A002
        """Get the detailed JSON representation of a report item.

        Args:
            id (str): The ID of the report item.

        Returns:
            The detailed JSON representation of the report item.
        """
        report_item = db.session.get(cls, id)
        in_reports = ReportItemNewsItemAggregate.counts_for_aggregates([nia.id for nia in report_item.news_item_aggregates])
        for nia in report_item.news_item_aggregates:
            nia.in_reports_count = in_reports.get(nia.id, (0, 0))[0]

        report_item_schema = ReportItemSchema()
        data = report_item_schema.dump(report_item)
        # Core only: translations stay out of ReportItemSchema, which is also the presenter input.
        translations = report_item.translations_json()
        data["variant_languages"] = report_item.variant_languages()
        data["translations"] = translations["translations"]
        data["tags"] = report_item.tag_ids
        data["translation_status"] = report_item.translation_status
        for attribute in data.get("attributes", []):
            attribute["translations"] = translations["attributes"].get(attribute.get("id"), {})
        return data

    @classmethod
    def get_groups(cls, user: User) -> list:
        """Get the distinct groups associated with the report items.

        Returns:
            list: A list of distinct groups.
        """
        query = (
            db.session.query(ReportItem.remote_user).distinct().group_by(ReportItem.remote_user).filter(ReportItem.remote_user.is_not(None))
        )
        query = query.outerjoin(
            ACLEntry,
            and_(
                cast(ReportItem.report_item_type_id, sqlalchemy.String) == ACLEntry.item_id,
                ACLEntry.item_type == ItemType.REPORT_ITEM_TYPE,
            ),
        )
        result = ACLEntry.apply_query(query, user, see=True, access=False, modify=False).all()
        groups = set()
        for row in result:
            groups.add(row[0])

        return list(groups)

    @classmethod
    def get_by_aggregate(cls, aggregate_id: int, user: User) -> list[dict]:
        """Get report items that contain a specific news item aggregate.

        Args:
            aggregate_id (int): The ID of the news item aggregate.
            user (User): The user requesting the report items.

        Returns:
            list[dict]: A list of report items containing the aggregate.
        """
        # Build query with ACL checking similar to the get() method
        query = (
            db.session.query(
                cls,
                func.count().filter(ACLEntry.id > 0).label("acls"),
                func.count().filter(ACLEntry.access.is_(True)).label("access"),
                func.count().filter(ACLEntry.modify.is_(True)).label("modify"),
            )
            .distinct()
            .group_by(cls.id)
        )

        # Join with the aggregate relationship table
        query = query.join(ReportItemNewsItemAggregate, cls.id == ReportItemNewsItemAggregate.report_item_id)
        query = query.filter(ReportItemNewsItemAggregate.news_item_aggregate_id == aggregate_id)

        # Filter for local report items (not remote)
        query = query.filter(cls.remote_user.is_(None))

        # Join with ACL entries
        query = query.outerjoin(
            ACLEntry,
            and_(
                cast(cls.report_item_type_id, sqlalchemy.String) == ACLEntry.item_id,
                ACLEntry.item_type == ItemType.REPORT_ITEM_TYPE,
            ),
        )

        # Apply ACL filtering
        query = ACLEntry.apply_query(query, user, see=True, access=False, modify=False)

        # Execute query
        results = query.all()

        report_items = []
        for result in results:
            report_item = result.ReportItem
            has_access = result.access > 0 or result.acls == 0
            has_modify = result.modify > 0 or result.acls == 0

            # Only include if user has access
            if has_access:
                report_item.see = True
                report_item.access = has_access
                report_item.modify = has_modify
                report_items.append(report_item)

        # Use the same presentation schema as get_json for consistency
        report_items_schema = ReportItemPresentationSchema(many=True)
        return report_items_schema.dump(report_items)

    @classmethod
    def add_report_item(cls, report_item_data: dict, user: User) -> tuple[ReportItem, HTTPStatus]:
        """Add a report item to the database.

        This method takes in report_item_data and user as arguments and adds a new report item to the database.
        It performs authorization checks to ensure that the user has the necessary permissions to add the report item.

        Args:
            report_item_data (dict): The data for the report item; ``language`` is the one it is
                written in, the author's default language when left out.
            user (User): The user adding the report item.

        Returns:
            tuple: A tuple containing the added report item and the HTTP status code.

        Raises:
            ValueError: If ``language`` is not an ISO 639-1 code, or ``tag_ids`` names a tag that
                cannot be put on reports.
        """
        if not isinstance(report_item_data, dict):
            raise ValidationError({"_schema": ["Send the report item as an object."]})
        # The language picked in the form, and its tags, checked before anything is built.
        language = content_language.clean_language(report_item_data.get("language"))
        tag_ids = Tag.assignable(StateEntityTypeEnum.REPORT_ITEM.value, report_item_data.get("tag_ids"))
        report_item_schema = NewReportItemSchema()
        report_item = report_item_schema.load(report_item_data)
        for attribute in report_item.attributes:
            reason = _group_item_number_problem(AttributeGroupItem.find(attribute.attribute_group_item_id), attribute.value)
            if reason is not None:
                # Nothing is stored; the API answers 400 with the reason.
                raise ValueError(reason)

        if not ReportItemType.allowed_with_acl(report_item.report_item_type_id, user, see=False, access=False, modify=True):
            return "Unauthorized access to report item type", HTTPStatus.UNAUTHORIZED
        report_type = ReportItemType.find(report_item.report_item_type_id) if report_item.report_item_type_id is not None else None
        if report_type is not None and not report_type.enabled:
            raise ReportTypeDisabledError(report_type.title)
        # A CVD Report is published as a GCVE record, a CVE record or both, by its author's
        # organization: it needs the GNA number or the CVE Services account. With the GNA number it
        # gets its GCVE identifier now.
        gna_id = None
        organization_id = None
        is_cvd = report_type is not None and report_type.system_key == CVD_TYPE_KEY
        if is_cvd:
            organization_id = cvd_organization_for(user, report_item_data.get("organization_id"))
            gna = OrganizationGna.for_organization(organization_id)
            gna_id = gna.gna_id if gna is not None else None
        # As when adding them later: only news items and reports the user may read.
        report_item.news_item_aggregates = [
            aggregate for aggregate in report_item.news_item_aggregates if NewsItemAggregate.allowed_for(aggregate, user)
        ]
        report_item.remote_report_items = [
            remote
            for remote in report_item.remote_report_items
            if remote is not None and ReportItem.allowed_with_acl(remote.id, user, see=False, access=True, modify=False)
        ]

        report_item.user_id = user.id
        report_item.organization_id = organization_id
        report_item.updated_by = user.name
        report_item.language = language or cls._author_language(user)
        if is_cvd:
            # Written in English: the CVE Record Format requires an English description.
            report_item.language = CVD_LANGUAGE
        for attribute in report_item.attributes:
            attribute.user_id = user.id
        report_item.ensure_link_keys()

        # Assign initial state if not provided
        if not report_item.state_id:
            initial_state = StateDefinition.get_initial_state(StateEntityTypeEnum.REPORT_ITEM.value)
            if initial_state:
                report_item.state_id = initial_state.id

        report_item.update_cpes()

        db.session.add(report_item)
        if gna_id is not None:
            # In this transaction: a report that fails to be stored gives its number back.
            GcveAssignment.allocate(report_item, gna_id)
        if tag_ids:
            db.session.flush()
            set_item_tags(StateEntityTypeEnum.REPORT_ITEM.value, report_item.id, tag_ids, user.id)
        db.session.commit()

        return report_item, HTTPStatus.OK

    @classmethod
    def set_tags(cls, report_item_id: int, tag_ids: object, user: User) -> list[int]:
        """Make ``tag_ids`` the admin tags of a report.

        Args:
            report_item_id (int): The report.
            tag_ids (object): The submitted tag ids.
            user (User): Who tags it.

        Returns:
            list[int]: Its tags now.

        Raises:
            ValueError: If one is not an admin tag offered for reports.
        """
        report_item = cls.find(report_item_id)
        # Those the report carries are kept without being asked about, though one may have been switched off since.
        kept = report_item.tag_ids if report_item is not None else ()
        wanted = Tag.assignable(StateEntityTypeEnum.REPORT_ITEM.value, tag_ids, kept=kept)
        set_item_tags(StateEntityTypeEnum.REPORT_ITEM.value, report_item_id, wanted, user.id)
        db.session.commit()
        return wanted

    @classmethod
    def add_remote_report_items(cls, report_item_data: list, remote_node_name: str) -> None:
        """Add remote report items to the database.

        This method takes a list of report item data and a remote node name,
        and adds the report items to the database. If a report item with the
        same UUID already exists, it updates the existing report item with the
        new data.

        Args:
            report_item_data (list): A list of report item data.
            remote_node_name (str): The name of the remote node.
        """
        # JP: It looks that this function is unfinished. New data creates just "report_item_attribute" records
        # but not "attribute_group_item" records, so on GUI you can't see report content.
        # It's because there is no enough information in source data to correctly build groups and items.
        # You miss this info: Group name, Group order, Group items, Group items order
        # TODO(Jan): this needs to be finished if we have enough source data
        # or create way to correctly display data with our internal definition based on name matching (performance)
        schema = NewReportItemSchema()
        initial_state = StateDefinition.get_initial_state(StateEntityTypeEnum.REPORT_ITEM.value)
        for item_data in report_item_data:
            new_report_item = schema.load(item_data)  # this create new record!
            for attribute, serialized_attribute in zip(
                new_report_item.attributes,
                item_data.get("attributes", []),
                strict=False,
            ):
                binary_value = serialized_attribute.get("binary_value")
                if binary_value:
                    try:
                        attribute.binary_data = base64.b64decode(binary_value, validate=True)
                    except (ValueError, TypeError):
                        logger.warning("Ignoring invalid base64 data in synchronized report attachment")
            existing_report_item = cls.find_by_uuid(new_report_item.uuid)
            if existing_report_item is None:
                # print("New report item:", vars(new_report_item), flush=True)
                new_report_item.remote_user = remote_node_name
                # Assign initial state if not provided
                if not new_report_item.state_id and initial_state:
                    new_report_item.state_id = initial_state.id
                db.session.add(new_report_item)
            elif existing_report_item.remote_user is None:
                # A report of this Taranis with the same UUID: a remote copy must not overwrite it
                # (it would lose its type, and a CVD Report its GCVE identifier).
                logger.warning(f"Ignoring a remote report from {remote_node_name} with the UUID of a local one ({new_report_item.uuid})")
                if new_report_item in db.session:
                    db.session.expunge(new_report_item)
            else:
                # print("Updating existing report item:", vars(existing_report_item), flush=True)
                # Beware! input data doesnt't contain ID (it's from remote system) so schema.load() ALWAYS create new record!
                # This is workaround to avoid of creating duplicity data
                new_report_item.id = existing_report_item.id
                new_report_item.last_updated = datetime.now(TZ)
                db.session.merge(new_report_item)
                # this code we can use for future attribute parsing:
                # for key, value in item_data.items():
                #     if key == "attributes":
                #         existing_report_item.attributes.clear()
                #         for attr in value:
                #             attribute = AttributeModel.find_or_create(attr)
                #             existing_report_item.attributes.append(attribute)
                #     elif key != "id":
                #         setattr(existing_report_item, key, value)

        db.session.commit()

    @classmethod
    def _cascade_mark_news_items_read_status(cls, report_item_id: int, new_state_id: int, user: User) -> None:
        """Cascade mark news items as read/unread based on report state transition.

        When a report transitions to a FINAL state, mark all its news items as READ.
        When a report transitions to a non-FINAL state, mark all its news items as UNREAD.

        Args:
            report_item_id: The report item ID
            new_state_id: The new state ID
            user: The user performing the update

        Returns:
            None
        """
        try:
            # Check if cascade states feature is enabled
            if not StateManager.is_cascade_states_enabled(user):
                return

            # Determine if news items should be marked as read
            should_mark_read = StateManager.should_mark_as_read(new_state_id, StateEntityTypeEnum.REPORT_ITEM.value)

            # Mark all news items as read or unread
            report_item = cls.find(report_item_id)
            if report_item and report_item.news_item_aggregates:
                for news_item_aggregate in report_item.news_item_aggregates:
                    news_item_aggregate.read = should_mark_read
                db.session.commit()

        except Exception as error:
            logger.exception(f"Failed to cascade mark news items read status: {error}")
            # Rollback on error to maintain data consistency
            db.session.rollback()

    @staticmethod
    def _author_language(user: User) -> str | None:
        """The language a new report of ``user`` is written in: their content language setting.

        Args:
            user (User): The author.

        Returns:
            str | None: ISO 639-1 code, or None when the setting holds no valid code.
        """
        try:
            return content_language.clean_language(Setting.get_setting(user, "CONTENT_DEFAULT_LANGUAGE", ""))
        except ValueError:
            return None

    @staticmethod
    def _translated_languages(report_item: ReportItem) -> set[str]:
        """The languages the report already has translations in.

        Args:
            report_item (ReportItem): The report item.

        Returns:
            set[str]: ISO 639-1 codes.
        """
        languages = {row.language for row in report_item.translations}
        languages.update(row.language for attribute in report_item.attributes for row in attribute.translations)
        return languages

    @classmethod
    def _set_source_language(cls, report_item: ReportItem, value: object) -> str | None:
        """Set the language the report is written in.

        A language the report already has translations in cannot become its own: those
        translations would silently stand for the original.

        Args:
            report_item (ReportItem): The report item.
            value (object): The submitted language.

        Returns:
            str | None: Why it was refused, or None when it was set.
        """
        try:
            language = content_language.clean_language(value)
        except ValueError as error:
            return str(error)
        if language is None:
            return "A report's language cannot be unset"
        if language != report_item.language and language in cls._translated_languages(report_item):
            return f"The report is already translated into {content_language.language_name(language)}"
        report_item.language = language
        return None

    @classmethod
    def _update_language_fields(cls, report_item: ReportItem, data: dict, user: User) -> tuple[bool, dict]:
        """Handle an update of the report's language or of one of its translations.

        Args:
            report_item (ReportItem): The report item.
            data (dict): The update payload: ``source_language``, or ``language`` naming a variant.
            user (User): Who edits it.

        Returns:
            tuple[bool, dict]: Whether anything changed, and the payload (with ``error`` or
                ``conflict`` when nothing was written).
        """
        if "source_language" not in data:
            return cls._update_translation(report_item, data, user)

        error = cls._set_source_language(report_item, data["source_language"])
        if error is not None:
            data["error"] = error
            return False, data
        report_item.last_updated = datetime.now(TZ)
        report_item.updated_by = user.name
        data["user_id"] = user.id
        data["report_item_id"] = int(report_item.id)
        db.session.commit()
        return True, data

    @classmethod
    def _update_translation(cls, report_item: ReportItem, data: dict, user: User) -> tuple[bool, dict]:
        """Write a person's edit of one translated field (name, prefix, or attribute value).

        Args:
            report_item (ReportItem): The report item.
            data (dict): The update payload, with ``language`` naming the variant.
            user (User): Who edits it.

        Returns:
            tuple[bool, dict]: Whether anything changed, and the payload. It carries an ``error``
                when the edit is not allowed, or a ``conflict`` when the translation changed since
                the client read it; nothing is written then.
        """
        language = data["language"]
        if not report_item.language:
            data["error"] = "Set the report's language before translating it"
            return False, data
        if language not in report_item.variant_languages():
            data["error"] = f"The report type is not translated into {content_language.language_name(language)}"
            return False, data

        modified = False
        for field in TITLE_FIELDS:
            if field not in data:
                continue
            row = report_item.title_translation(language, field)
            value = data[field] or ""
            if row is None:
                row = ReportItemTranslation(language=language, field=field, value="", version=0)
                report_item.translations.append(row)
            if row.value != value or not row.version:
                row.write(value, getattr(report_item, field), ORIGIN_MANUAL, user.id)
                modified = True
            data[field] = ""

        if "attribute_id" in data:
            attribute = cls._find_attribute(report_item, data["attribute_id"])
            if attribute is None:
                return False, data
            group_item = attribute.attribute_group_item
            if group_item is None or not group_item.is_translated:
                data["error"] = "This field is not translated"
                return False, data
            row = attribute.translation(language)
            current_version = row.version if row is not None else 0
            base_version = data.get("base_version")
            if base_version is not None and int(base_version) != current_version:
                data["conflict"] = {
                    "attribute_id": attribute.id,
                    "current_version": current_version,
                    "current_value": row.value if row is not None else "",
                    "current_value_description": None,
                    "last_updated": row.last_updated.strftime("%d.%m.%Y - %H:%M") if row is not None and row.last_updated else None,
                    "user": row.user.name if row is not None and row.user else None,
                }
                return False, data
            value = data.get("attribute_value") or ""
            if row is None:
                row = ReportItemAttributeTranslation(language=language, value="", version=0)
                attribute.translations.append(row)
            if row.value != value or not row.version:
                row.write(value, attribute.value, ORIGIN_MANUAL, user.id)
                modified = True
            data["attribute_version"] = row.version

        if modified:
            report_item.last_updated = datetime.now(TZ)
            report_item.updated_by = user.name
            data["user_id"] = user.id
            data["report_item_id"] = int(report_item.id)
        db.session.commit()
        return modified, data

    @classmethod
    def _update_attribute(cls, report_item: ReportItem, data: dict, user: User) -> tuple[bool, str | None]:
        """Write a value of the report (``attribute_id``) as ``data`` gives it.

        Returns:
            tuple[bool, str | None]: Whether it changed, and why it was refused (nothing written).
        """
        attribute = cls._find_attribute(report_item, data["attribute_id"])
        if attribute is None:
            return False, None
        reason = cls._structured_value_problem(attribute, data.get("attribute_value"))
        if reason is None and "attribute_value" in data:
            reason = cve_publication.cve_field_locked(report_item, attribute, data["attribute_value"])
        if reason is not None:
            return False, reason
        attribute_modified = False
        if "attribute_value" in data and attribute.value != data["attribute_value"]:
            attribute_modified = True
            attribute.value = data["attribute_value"]
        # A description cleared to "" is stored too (it used to be ignored); "" and
        # None are the same, so sending one for the other changes nothing.
        if "value_description" in data and (attribute.value_description or "") != (data["value_description"] or ""):
            attribute_modified = True
            attribute.value_description = data["value_description"]

        if attribute_modified:
            attribute.user = user
            attribute.last_updated = datetime.now(TZ)
            # Bump the version so a client editing the previous one is told about
            # this change instead of overwriting it (see _detect_update_conflict).
            attribute.version = (attribute.version or 1) + 1
            data["attribute_version"] = attribute.version
        return attribute_modified, None

    @staticmethod
    def _organization_change_refused(report_item: ReportItem, organization_id: object, user: User) -> str | None:
        """Why a CVD Report cannot move to another organization; None when it can.

        Its identifiers are its organization's: once it holds one, it stays where it is.
        """
        if report_item.has_publication_ids:
            return "The CVD Report holds a GCVE identifier or a CVE ID of its organization: its organization cannot change"
        try:
            wanted = int(organization_id)
        except (TypeError, ValueError):
            wanted = None
        if wanted not in {target["id"] for target in cvd_organizations(user)}:
            return "A CVD Report belongs to one of your organizations that has a GNA number or a CVE Services account"
        return None

    @staticmethod
    def _published_record_problems(report_item: ReportItem, data: dict | None = None) -> list[str] | None:
        """What is wrong with the report's published GCVE record as it is stored, before an edit.

        Asked before anything is changed, for :meth:`_update_published_record` to tell what the
        edit adds: afterwards the report holds the edited values only.

        Args:
            report_item: The report about to be edited.
            data: The update request, when there is one: only one that can change what the report
                says (its titles, a value) is worth the check.

        Returns:
            list[str] | None: The problems; None when the report has no published GCVE record, or
                the request leaves what it says alone.
        """
        assignment = getattr(report_item, "gcve_assignment", None)
        if assignment is None or not assignment.published:
            return None
        if data is not None and not CONTENT_EDIT_KEYS.intersection(data):
            return None
        return gcve_publication.problems(report_item, report_item.gna_short_name)

    @staticmethod
    def _update_published_record(report_item: ReportItem, data: dict, before: list[str] | None = None) -> bool:
        """Carry an edit into the report's published records: its GCVE record, and its CVE record.

        The GCVE record changes with the report, so it must stay a valid record: an edit that would
        make it invalid is rolled back, and ``data`` says why. A record that was invalid before the
        edit (published under an earlier rule, or left relating to nothing) is held to less, or it
        could never be repaired: such an edit is refused only for the problems it adds. A published
        CVE record is only noted out of date: the next publication of a CVE Record product sends it
        again.

        Args:
            report_item: The report, with the edit applied.
            data: The answer of the edit.
            before: What :meth:`_published_record_problems` found before the edit.

        Returns:
            bool: False when the edit was rolled back.
        """
        cve_assignment = getattr(report_item, "cve_assignment", None)
        if cve_assignment is not None and cve_assignment.published:
            cve_assignment.changed()
            data["cve_record_out_of_date"] = True
        assignment = getattr(report_item, "gcve_assignment", None)
        if assignment is None or not assignment.published:
            return True
        found = gcve_publication.added_problems(before, gcve_publication.problems(report_item, report_item.gna_short_name))
        if found:
            db.session.rollback()
            what = "add to what is wrong with its record" if before else "make its record invalid"
            data["error"] = f"{assignment.gcve_id} is published, and this change would {what}: " + "; ".join(found)
            return False
        assignment.touch()
        data["gcve_record_updated"] = True
        return True

    @staticmethod
    def _holds_content(attribute: ReportItemAttribute) -> bool:
        """Whether a value says something: rich text with text in it, a structured value with a part."""
        value = attribute.value or ""
        group_item = getattr(attribute, "attribute_group_item", None)
        kind = getattr(getattr(group_item, "attribute", None), "type", None)
        attribute_type = getattr(kind, "name", None)
        if attribute_type == "RICH_TEXT":
            return bool(gcve_publication.html_to_text(value))
        if attribute_type in gcve_publication.STRUCTURED_TYPES:
            return bool(gcve_publication.parse_value(value))
        return bool(value.strip())

    @classmethod
    def fill_cvd_fields(cls, report_item: ReportItem, imported: CvdImport, user: User, locks: dict) -> dict:
        """Fill the empty fields of a CVD Report from a CVE record (see managers.cve_import), at once.

        A field that holds something stays as it is, and so does one another user is editing
        (``locks``, as sse_manager keeps them). An empty field takes the record's values: in the
        empty values it has (a required field starts with one, and a reference keeps the key
        texts cite it by), then in new ones. An empty title takes the record's, unless another
        user is editing it. The published records of the report follow, as for any edit: an
        edit that would make a published GCVE record invalid is rolled back.

        Returns:
            dict: ``filled`` and ``kept`` (field titles; a filled title is listed as "Title"),
                ``skipped`` (values the record had that no field took), ``events`` (one per value
                written, for the SSE clients) and ``gcve_record_updated``; or ``error`` when
                nothing was written.
        """
        group_items = {
            item.title: item
            for group in (report_item.report_item_type.attribute_groups if report_item.report_item_type else [])
            for item in group.attribute_group_items
        }
        fields = cvd_fields()
        edited = {str(field_id).split(":")[0] for field_id, lock in locks.items() if lock.get("user_id") != user.id}
        now = datetime.now(TZ)
        # A published GCVE record as it stands before the fill: the fill answers for what it adds.
        record_problems = cls._published_record_problems(report_item)
        filled: list[str] = []
        kept: list[str] = []
        written: list[tuple[str, ReportItemAttribute]] = []
        for key, values in imported.fields.items():
            cvd_field = fields.get(key)
            group_item = group_items.get(cvd_field.title) if cvd_field is not None else None
            if group_item is None:
                continue
            own = [attribute for attribute in report_item.attributes if attribute.attribute_group_item_id == group_item.id]
            if any(cls._holds_content(attribute) or str(attribute.id) in edited for attribute in own) or any(
                cve_publication.cve_field_locked(report_item, attribute, values[0].value) for attribute in own
            ):
                kept.append(cvd_field.title)
                continue
            empty = list(own)
            # A link's description is the key texts cite it by: an empty row keeps the one it has.
            is_link = getattr(getattr(getattr(group_item, "attribute", None), "type", None), "name", None) in LINK_TYPES
            for imported_value in values:
                if empty:
                    attribute = empty.pop(0)
                    attribute.value = imported_value.value
                    attribute.value_description = imported_value.value_description or (attribute.value_description if is_link else None) or ""
                    attribute.version = (attribute.version or 1) + 1
                    written.append(("update", attribute))
                else:
                    attribute = ReportItemAttribute(
                        None,
                        imported_value.value,
                        imported_value.value_description or "",
                        None,
                        0,
                        None,
                        group_item.id,
                        None,
                    )
                    report_item.attributes.append(attribute)
                    written.append(("add", attribute))
                attribute.user = user
                attribute.last_updated = now
            filled.append(cvd_field.title)
        # The title is a field like the others: left to another user who is typing it, and listed when filled.
        title_set = bool(imported.title) and not (report_item.title or "").strip() and TITLE_FIELD_ID not in edited
        if title_set:
            report_item.title = imported.title
            filled.insert(0, TITLE_FIELD_TITLE)
        result: dict = {"filled": filled, "kept": kept, "skipped": list(imported.skipped), "events": [], "gcve_record_updated": False}
        if not written and not title_set:
            return result

        report_item.ensure_link_keys()
        report_item.last_updated = now
        report_item.updated_by = user.name
        report_item.update_cpes()
        data: dict = {}
        if not cls._update_published_record(report_item, data, record_problems):
            return {"error": data["error"]}
        db.session.commit()

        base = {"report_item_id": report_item.id, "user_id": user.id}
        result["events"] = [
            {action: True, "attribute_id": attribute.id, "attribute_group_item_id": attribute.attribute_group_item_id, **base}
            for action, attribute in written
        ]
        if title_set:
            result["events"].append({"update": True, "title": "", **base})
        result["gcve_record_updated"] = bool(data.get("gcve_record_updated"))
        return result

    @staticmethod
    def _structured_value_problem(attribute: ReportItemAttribute, value: object) -> str | None:
        """Why a value cannot be stored in a structured attribute (CVD Report fields); None if it can."""
        group_item = getattr(attribute, "attribute_group_item", None)
        if not isinstance(value, str) or group_item is None or group_item.attribute is None or group_item.attribute.type is None:
            return None
        reason = gcve_publication.validate_value(group_item.attribute.type.name, value, group_item.attribute.validator_parameter)
        return f"{group_item.title}: {reason}" if reason is not None else None

    @staticmethod
    def _find_attribute(report_item: ReportItem, attribute_id: int | str) -> ReportItemAttribute | None:
        """Find an attribute of a report item by its ID.

        Args:
            report_item (ReportItem): The report item to search in.
            attribute_id (int | str): The ID of the attribute, as int or str.

        Returns:
            ReportItemAttribute | None: The matching attribute, or None if there is none.
        """
        for attribute in report_item.attributes:
            # convert ID to string, we compare types: int & int or int & str
            if str(attribute.id) == str(attribute_id):
                return attribute

        return None

    @classmethod
    def find_attachment(cls, report_item_id: int, attribute_id: int | str) -> ReportItemAttribute | None:
        """Find a binary attribute only within its owning report item."""
        report_item = cls.find(report_item_id)
        attribute = cls._find_attribute(report_item, attribute_id) if report_item is not None else None
        if attribute is None or attribute.binary_mime_type is None:
            return None
        return attribute

    @classmethod
    def _detect_update_conflict(cls, report_item: ReportItem, data: dict) -> dict | None:
        """Detect that an attribute value was changed by somebody else since the client read it.

        A client that wants to be protected against overwriting a concurrent change sends
        `base_version`: the attribute version its edit is based on. If that no longer matches
        the stored version, the value changed in the meantime and the write must be refused
        instead of silently discarding the other change.

        Requests without `base_version` (older clients) keep the previous last-write-wins
        behaviour, so this stays backwards compatible.

        Args:
            report_item (ReportItem): The report item being updated.
            data (dict): The update payload.

        Returns:
            dict | None: Details of the conflicting value, or None if the write may proceed.
        """
        base_version = data.get("base_version")
        if base_version is None or "attribute_id" not in data:
            return None

        attribute = cls._find_attribute(report_item, data["attribute_id"])
        if attribute is None:
            return None

        # Read the version again under a row lock, held until this request commits: two saves
        # based on the same version would otherwise both pass this check, and the second would
        # silently overwrite the first.
        db.session.refresh(attribute, attribute_names=["version"], with_for_update=True)
        current_version = attribute.version or 1
        if int(base_version) == current_version:
            return None

        return {
            "attribute_id": attribute.id,
            "current_version": current_version,
            "current_value": attribute.value,
            "current_value_description": attribute.value_description,
            "last_updated": attribute.last_updated.strftime("%d.%m.%Y - %H:%M") if attribute.last_updated else None,
            "user": attribute.user.name if attribute.user else None,
        }

    @classmethod
    def update_report_item(cls, id: int, data: dict, user: User) -> tuple[bool, dict]:  # noqa: A002
        """Update a report item with the given data.

        Args:
            id (int): The ID of the report item.
            data (dict): The data to update the report item with.
            user (User): The user performing the update.

        Returns:
            tuple: A tuple containing a boolean indicating whether the report item was modified and the updated data.
                When the update was refused because the value changed meanwhile, the data contains a "conflict" entry
                and nothing was written.
        """
        modified = False
        # What the report says changed (not only its state or the news items it holds): a
        # published GCVE record of a CVD Report is then updated too.
        content_modified = False
        new_attribute = None
        state_id_changed = False
        new_state_id = None
        report_item = db.session.get(cls, id)
        if report_item is not None:
            if "update" in data and ("source_language" in data or (data.get("language") or report_item.language) != report_item.language):
                if getattr(report_item, "is_cvd", False):
                    data["error"] = "A CVD Report is written in English"
                    return False, data
                return cls._update_language_fields(report_item, data, user)

            # A published GCVE record as it stands before the edit: the edit answers for what it adds.
            record_problems = cls._published_record_problems(report_item, data)

            if "update" in data:
                conflict = cls._detect_update_conflict(report_item, data)
                if conflict is not None:
                    data["conflict"] = conflict
                    return False, data

                if "attribute_id" in data and "attribute_value" in data:
                    attribute = cls._find_attribute(report_item, data["attribute_id"])
                    reason = _group_item_number_problem(getattr(attribute, "attribute_group_item", None), data["attribute_value"])
                    if reason is not None:
                        # Checked before anything is changed, so a refused value writes nothing.
                        data["error"] = reason
                        return False, data
                    data["attribute_value"] = _number_as_stored(getattr(attribute, "attribute_group_item", None), data["attribute_value"])

                if "title" in data and report_item.title != data["title"]:
                    modified = content_modified = True
                    report_item.title = data["title"]
                    data["title"] = ""
                if "title_prefix" in data and report_item.title_prefix != data["title_prefix"]:
                    modified = content_modified = True
                    report_item.title_prefix = data["title_prefix"]
                    data["title_prefix"] = ""
                if (
                    "organization_id" in data
                    and getattr(report_item, "is_cvd", False)
                    and report_item.organization_id != data["organization_id"]
                ):
                    reason = cls._organization_change_refused(report_item, data["organization_id"], user)
                    if reason is not None:
                        data["error"] = reason
                        return False, data
                    modified = True
                    report_item.organization_id = int(data["organization_id"])
                    data["cvd_organization"] = report_item.cvd_organization
                if "state_id" in data and report_item.state_id != data["state_id"]:
                    modified = True
                    state_id_changed = True
                    new_state_id = data["state_id"]
                    report_item.state_id = data["state_id"]
                    data["state_id"] = ""
                if "attribute_id" in data:
                    attribute_modified, reason = cls._update_attribute(report_item, data, user)
                    if reason is not None:
                        data["error"] = reason
                        return False, data
                    if attribute_modified:
                        modified = content_modified = True

            if "add" in data:
                if "attribute_id" in data:
                    modified = content_modified = True
                    # Start the new value at the attribute's configured default instead of blank,
                    # so "Default Value" in the attribute configuration actually reaches the form.
                    group_item = AttributeGroupItem.find(data["attribute_group_item_id"])
                    default_value = (group_item.attribute.default_value if group_item and group_item.attribute else None) or ""
                    new_attribute = ReportItemAttribute(None, default_value, "", None, 0, None, data["attribute_group_item_id"], None)
                    new_attribute.user = user
                    report_item.attributes.append(new_attribute)
                    # A new link gets its citation key right away; get_updated_data hands it back.
                    report_item.ensure_link_keys()

                if "aggregate_ids" in data or "remote_report_item_ids" in data:
                    modified = True
                    cls._link_readable(report_item, data, user)

            if "delete" in data:
                if "attribute_id" in data:
                    attribute_to_delete = None
                    for attribute in report_item.attributes:
                        # convert ID to string, we compare types: int & int or int & str
                        if str(attribute.id) == str(data["attribute_id"]):
                            attribute_to_delete = attribute
                            break

                    if attribute_to_delete is not None:
                        reason = cve_publication.cve_field_locked(report_item, attribute_to_delete)
                        if reason is not None:
                            data["error"] = reason
                            return False, data
                        modified = content_modified = True
                        report_item.attributes.remove(attribute_to_delete)

                if cls._unlink(report_item, data):
                    modified = True

            if modified:
                report_item.last_updated = datetime.now(TZ)
                report_item.updated_by = user.name
                data["user_id"] = user.id
                data["report_item_id"] = int(id)
                report_item.update_cpes()

            if content_modified and not cls._update_published_record(report_item, data, record_problems):
                return False, data

            db.session.commit()

            # Handle cascade state changes for news items if state changed
            if state_id_changed and new_state_id and user:
                cls._cascade_mark_news_items_read_status(id, new_state_id, user)

            if new_attribute is not None:
                data["attribute_id"] = new_attribute.id

        return modified, data

    @staticmethod
    def _unlink(report_item: ReportItem, data: dict) -> bool:
        """Remove the news item (``aggregate_id``) and the report (``remote_report_item_id``) ``data`` names.

        Returns:
            bool: Whether the report held either.
        """
        unlinked = False
        if "aggregate_id" in data:
            aggregate = next((held for held in report_item.news_item_aggregates if held.id == data["aggregate_id"]), None)
            if aggregate is not None:
                report_item.news_item_aggregates.remove(aggregate)
                unlinked = True
        if "remote_report_item_id" in data:
            remote = next((held for held in report_item.remote_report_items if held.id == data["remote_report_item_id"]), None)
            if remote is not None:
                report_item.remote_report_items.remove(remote)
                unlinked = True
        return unlinked

    @staticmethod
    def _link_readable(report_item: ReportItem, data: dict, user: User) -> None:
        """Add the news items (``aggregate_ids``) and reports (``remote_report_item_ids``) a user may read.

        What a report holds, anyone who may read the report reads too; any id used to be taken.

        Args:
            report_item (ReportItem): The report.
            data (dict): The request, with the ids.
            user (User): Who adds them.
        """
        for aggregate_id in data.get("aggregate_ids", []):
            aggregate = NewsItemAggregate.find(aggregate_id)
            if NewsItemAggregate.allowed_for(aggregate, user) and aggregate not in report_item.news_item_aggregates:
                report_item.news_item_aggregates.append(aggregate)
        for remote_report_item_id in data.get("remote_report_item_ids", []):
            remote = ReportItem.find(remote_report_item_id)
            if (
                remote is not None
                and remote not in report_item.remote_report_items
                and ReportItem.allowed_with_acl(remote.id, user, see=False, access=True, modify=False)
            ):
                report_item.remote_report_items.append(remote)

    @classmethod
    def get_updated_data(cls, id: int, data: dict) -> dict:  # noqa: A002
        """Get the updated data for a report item.

        This method retrieves the updated data for a report item based on the provided ID and data.

        Args:
            cls (class): The class object.
            id (int): The ID of the report item.
            data (dict): The data containing the updates.

        Returns:
            dict: The updated data for the report item.
        """
        report_item = db.session.get(cls, id)
        if report_item is not None:
            language = data.get("language")
            if language and language != report_item.language:
                return cls._get_updated_translation(report_item, language, data)

            if "update" in data:
                if "source_language" in data:
                    data["source_language"] = report_item.language
                    data["variant_languages"] = report_item.variant_languages()

                if "title" in data:
                    data["title"] = report_item.title

                if "title_prefix" in data:
                    data["title_prefix"] = report_item.title_prefix

                if "state_id" in data:
                    data["state_id"] = report_item.state_id

                if "attribute_id" in data:
                    for attribute in report_item.attributes:
                        if str(attribute.id) == data["attribute_id"]:
                            data["attribute_value"] = attribute.value
                            data["attribute_value_description"] = attribute.value_description
                            data["attribute_last_updated"] = attribute.last_updated.strftime("%d.%m.%Y - %H:%M")
                            data["attribute_user"] = attribute.user.name
                            data["attribute_version"] = attribute.version or 1
                            break

            if "add" in data:
                # Only what this report holds: the ids come from the request, and any other
                # aggregate or report was handed out whole to whoever may read this one.
                if "aggregate_ids" in data:
                    schema = NewsItemAggregateSchema()
                    linked = {str(aggregate.id): aggregate for aggregate in report_item.news_item_aggregates}
                    data["news_item_aggregates"] = [
                        schema.dump(linked[str(aggregate_id)]) for aggregate_id in data["aggregate_ids"] if str(aggregate_id) in linked
                    ]

                if "remote_report_item_ids" in data:
                    schema = RemoteReportItemSchema()
                    linked = {str(remote.id): remote for remote in report_item.remote_report_items}
                    data["remote_report_items"] = [
                        schema.dump(linked[str(remote_id)]) for remote_id in data["remote_report_item_ids"] if str(remote_id) in linked
                    ]

                if "attribute_id" in data:
                    for attribute in report_item.attributes:
                        if str(attribute.id) == data["attribute_id"]:
                            data["attribute_value"] = attribute.value
                            data["attribute_value_description"] = attribute.value_description
                            data["binary_mime_type"] = attribute.binary_mime_type
                            data["binary_size"] = attribute.binary_size
                            data["binary_description"] = attribute.binary_description
                            data["attribute_last_updated"] = attribute.last_updated.strftime("%d.%m.%Y - %H:%M")
                            data["attribute_user"] = attribute.user.name
                            break

        return data

    @staticmethod
    def _get_updated_translation(report_item: ReportItem, language: str, data: dict) -> dict:
        """Fill in the current translated values the update payload names.

        Args:
            report_item (ReportItem): The report item.
            language (str): The variant.
            data (dict): The update notification.

        Returns:
            dict: The payload with the translated values and their state.
        """
        for field in TITLE_FIELDS:
            if field in data:
                row = report_item.title_translation(language, field)
                data[field] = row.value if row is not None else ""
                data[f"{field}_translation"] = row.to_dict(getattr(report_item, field)) if row is not None else None

        if "attribute_id" in data:
            attribute = ReportItem._find_attribute(report_item, data["attribute_id"])
            row = attribute.translation(language) if attribute is not None else None
            if attribute is not None:
                state = row.to_dict(attribute.value) if row is not None else None
                data["attribute_value"] = row.value if row is not None else ""
                data["attribute_version"] = row.version if row is not None else 0
                data["attribute_last_updated"] = state["last_updated"] if state else None
                data["attribute_user"] = state["user"] if state else None
                data["attribute_translation"] = state

        return data

    def translations_json(self) -> dict:
        """The report's translations for the edit form: names per language, and per attribute.

        Returns:
            dict: ``{"translations": {language: {field: state}}, "attributes": {attribute_id: {language: state}}}``,
                each state holding value, origin, version, outdated, user and last_updated.
        """
        titles: dict[str, dict[str, dict]] = {}
        for row in self.translations:
            titles.setdefault(row.language, {})[row.field] = row.to_dict(getattr(self, row.field, None))
        attributes = {
            attribute.id: {row.language: row.to_dict(attribute.value) for row in attribute.translations}
            for attribute in self.attributes
            if attribute.translations
        }
        return {"translations": titles, "attributes": attributes}

    @staticmethod
    def _attachment_field(report_item: ReportItem, attribute_group_item_id: object) -> AttributeGroupItem | None:
        """The attachment field of the report's type that an id names.

        Args:
            report_item (ReportItem): The report.
            attribute_group_item_id (object): The id of the field, as a number or as text (a form sends text).

        Returns:
            AttributeGroupItem | None: The field; None when the report's type has no such field, or
                the field holds something else than attachments.
        """
        for group in getattr(getattr(report_item, "report_item_type", None), "attribute_groups", None) or []:
            for group_item in group.attribute_group_items:
                if str(group_item.id) == str(attribute_group_item_id):
                    attribute = getattr(group_item, "attribute", None)
                    return group_item if attribute is not None and attribute.type == AttributeType.ATTACHMENT else None
        return None

    @classmethod
    def add_attachment(cls, id: int, attribute_group_item_id: int, user: User, file: object, description: str) -> dict:  # noqa: A002
        """Add an attachment to a report item.

        A file goes into an attachment field of the report's type only: anywhere else its name
        would become a value of that field (a CVSS vector, the CVE ID). The published records of
        the report follow, as for any edit (see :meth:`_update_published_record`).

        Args:
            id (int): The ID of the report item.
            attribute_group_item_id (int): The ID of the attribute group item.
            user (User): The user who is adding the attachment.
            file (FileStorage): The file to be attached.
            description (str): The description of the attachment.

        Returns:
            dict: A dictionary containing information about the attachment.
                - "add" (bool): True if the attachment was added successfully.
                - "user_id" (int): The ID of the user who added the attachment.
                - "report_item_id" (int): The ID of the report item.
                - "attribute_id" (int): The ID of the newly created attribute.
                Or ``{"error"}`` when it was refused; nothing was stored.
        """
        report_item = db.session.get(cls, id)
        group_item = cls._attachment_field(report_item, attribute_group_item_id)
        if group_item is None:
            return {"error": "A file is attached to an attachment field of the report's type"}
        # A published GCVE record as it stands before the upload: the upload answers for what it adds.
        record_problems = cls._published_record_problems(report_item)
        file_data = file.read()
        new_attribute = ReportItemAttribute(
            None,
            file.filename,
            "",
            file.mimetype,
            len(file_data),
            description,
            group_item.id,
            None,
        )
        new_attribute.user = user
        new_attribute.binary_data = file_data
        report_item.attributes.append(new_attribute)
        report_item.last_updated = datetime.now(TZ)

        data = {}
        if not cls._update_published_record(report_item, data, record_problems):
            return {"error": data["error"]}

        db.session.commit()

        data["add"] = True
        data["user_id"] = user.id
        data["report_item_id"] = int(id)
        data["attribute_id"] = new_attribute.id

        return data

    @classmethod
    def remove_attachment(cls, id: int, attribute_id: int, user: User) -> dict:  # noqa: A002
        """Remove an attachment from a report item.

        Only a value that holds a file is removed here, and under the rules of any other removal
        (see :meth:`update_report_item`): the reserved CVE ID stays in its field, and a published
        GCVE record stays valid.

        Args:
            cls (ReportItem): The class object.
            id (int): The ID of the report item.
            attribute_id (int): The ID of the attribute to be removed.
            user (User): The user performing the action.

        Returns:
            dict: A dictionary containing information about the deletion.
                - delete (bool): Indicates whether the attribute was successfully deleted.
                - user_id (int): The ID of the user performing the action.
                - report_item_id (int): The ID of the report item.
                - attribute_id (int): The ID of the attribute that was deleted.
                Or ``{"error"}`` when it was refused; nothing was removed.
        """
        report_item = db.session.get(cls, id)
        attribute_to_delete = None
        for attribute in report_item.attributes:
            if attribute.id == attribute_id:
                attribute_to_delete = attribute
                break

        data = {}
        if attribute_to_delete is not None:
            if attribute_to_delete.binary_mime_type is None:
                return {"error": "Only an attachment is removed here"}
            reason = cve_publication.cve_field_locked(report_item, attribute_to_delete)
            if reason is not None:
                return {"error": reason}
            # A published GCVE record as it stands before the removal: the removal answers for what it adds.
            record_problems = cls._published_record_problems(report_item)
            report_item.attributes.remove(attribute_to_delete)
            if not cls._update_published_record(report_item, data, record_problems):
                return {"error": data["error"]}

        report_item.last_updated = datetime.now(TZ)

        data["delete"] = True
        data["user_id"] = user.id
        data["report_item_id"] = int(id)
        data["attribute_id"] = attribute_id

        db.session.commit()

        return data

    @classmethod
    def update_attachment_description(
        cls,
        report_item_id: int,
        attribute_id: int,
        user: User,
        description: str,
    ) -> dict | None:
        """Update an attachment's human-readable description.

        The attachment resource already owns upload, download, and deletion. Keeping the
        description update on that resource avoids treating binary metadata as an ordinary
        text attribute while extending the API without changing any existing contract.
        """
        report_item = db.session.get(cls, report_item_id)
        attribute = cls._find_attribute(report_item, attribute_id) if report_item is not None else None
        if attribute is None or attribute.binary_mime_type is None:
            return None

        if attribute.binary_description != description:
            attribute.binary_description = description
            attribute.user = user
            attribute.last_updated = datetime.now(TZ)
            attribute.version = (attribute.version or 1) + 1
            report_item.last_updated = datetime.now(TZ)
            db.session.commit()

        return {
            "update": True,
            "user_id": user.id,
            "report_item_id": report_item_id,
            "attribute_id": attribute.id,
            "binary_description": attribute.binary_description,
            "attribute_version": attribute.version or 1,
        }

    @classmethod
    def delete_report_item(cls, id: int) -> tuple[str, int] | None:  # noqa: A002
        """Delete a report item by its ID.

        Args:
            id (int): The ID of the report item to be deleted.

        Returns:
            tuple: A tuple containing the status message and the HTTP status code.
        """
        report_item = db.session.get(cls, id)
        if report_item is None:
            return "Report item not found", HTTPStatus.NOT_FOUND
        # A CVE ID reserved for it is the CNA's: it is rejected (with a reason) before the report goes.
        cve_assignment = getattr(report_item, "cve_assignment", None)
        if cve_assignment is not None:
            if cve_assignment.published:
                return (
                    f"{cve_assignment.cve_id} is published at CVE Services and cannot be deleted; reject it to withdraw it",
                    HTTPStatus.CONFLICT,
                )
            return f"{cve_assignment.cve_id} is reserved for this report; reject it before deleting the report", HTTPStatus.CONFLICT
        assignment = report_item.gcve_assignment
        if assignment is not None:
            if assignment.published:
                # A published GCVE record never disappears (GCVE-BCP-06); it is withdrawn instead.
                return (
                    f"{assignment.gcve_id} is published and cannot be deleted; set its Record type to 'deprecation' to withdraw it",
                    HTTPStatus.CONFLICT,
                )
            # Never published: the identifier stays allocated, unused, and is never given again.
            assignment.reject()
        # With direct state_id foreign key, no additional cleanup needed
        db.session.delete(report_item)
        db.session.commit()
        return "success", HTTPStatus.OK

    def update_cpes(self) -> None:
        """Update the list of CPES for the report item.

        This method clears the existing list of CPES and populates it with new CPES
        based on the attributes of the report item. Only attributes of type CPE are considered.
        """
        self.report_item_cpes = []
        from model.state import StateManager  # noqa: PLC0415 Must be here, because circular import error

        if StateManager.is_this_state_same_as(self.state_id, StateEnum.COMPLETED):
            for attribute in self.attributes:
                item = AttributeGroupItem.find(attribute.attribute_group_item_id)
                if item.attribute.type == AttributeType.CPE:
                    self.report_item_cpes.append(ReportItemCpe(attribute.value))

    @classmethod
    def count_by_states(cls) -> dict[str, dict]:
        """Count report items by their states.

        Returns:
            dict: Dictionary with state names as keys and counts as values
        """
        try:
            state_counts = {}
            result = (
                db.session.query(
                    cls.state_id,
                    db.func.count(cls.id).label("count"),
                    StateDefinition.display_name,
                    StateDefinition.color,
                    StateDefinition.icon,
                )
                .outerjoin(StateDefinition, StateDefinition.id == cls.state_id)
                .group_by(
                    cls.state_id,
                    StateDefinition.display_name,
                    StateDefinition.color,
                    StateDefinition.icon,
                )
                .order_by(db.asc(func.count(cls.id)))
                .all()
            )
            for _state_id, count, display_name, color, icon in result:
                disp = "no_state" if display_name is None else display_name
                col = "#9E9E9E" if color is None else color
                ico = "mdi-help" if icon is None else icon

                state_counts[disp] = {
                    "count": count,
                    "display_name": disp,
                    "color": col,
                    "icon": ico,
                }
            return state_counts

        except Exception as error:
            logger.exception(f"Error counting report items by states: {error}")
            return {}


class ReportItemCpe(db.Model):
    """A class representing a CPE (Common Platform Enumeration) report item.

    Attributes:
        id (int): The unique identifier of the report item.
        value (str): The value of the report item.
        report_item_id (int): The foreign key referencing the parent report item.

    Args:
        db (object): The database object.
    """

    id = db.Column(db.Integer, primary_key=True)
    value = db.Column(db.String())
    report_item_id = db.Column(db.Integer, db.ForeignKey("report_item.id"))

    def __init__(self, value: str) -> None:
        """Initialize a ReportItemCpe object."""
        self.id = None
        self.value = value
