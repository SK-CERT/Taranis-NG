"""OSINT Source model and schema definitions."""

from __future__ import annotations

from http import HTTPStatus
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from model.collectors_node import CollectorsNode
    from model.user import User

import uuid
from datetime import datetime, timedelta

from managers import run_state_cache
from managers.db_manager import db
from managers.stored_secrets import keep_secret_parameter
from marshmallow import fields, post_load
from model.acl_entry import ACLEntry
from model.collector import Collector
from model.parameter import Parameter
from model.parameter_value import NewParameterValueSchema, ParameterValue
from model.word_list import WordList
from shared.common import TZ
from shared.schema.acl_entry import ItemType
from shared.schema.osint_source import (
    OSINTSourceGroupIdSchema,
    OSINTSourceGroupPresentationSchema,
    OSINTSourceGroupSchema,
    OSINTSourceIdSchema,
    OSINTSourcePresentationSchema,
    OSINTSourceSchema,
)
from shared.schema.word_list import WordListIdSchema
from sqlalchemy import and_, func, or_, orm
from sqlalchemy.types import JSON


class OSINTSource(db.Model):
    """OSINT Source model.

    Attributes:
        id (str): Source ID.
        name (str): Source name.
        description (str): Source description.
        collector_id (str): Collector ID.
        collector (Collector): Collector object.
        parameter_values (List[ParameterValue]): List of parameter values.
        word_lists (List[WordList]): List of word lists.
        modified (datetime): Last modified date.
        last_collected (datetime): Last collected date.
        last_attempted (datetime): Last attempted date.
        state (int): State of the source.
        last_error_message (str): Last error message.
        last_data (JSON): Last collected data.
        enabled (bool): Whether the collector should collect this source at all.
        status (str): Status of the source (not mapped to the database).
    """

    id = db.Column(db.String(64), primary_key=True)
    name = db.Column(db.String(), nullable=False)
    description = db.Column(db.String())

    collector_id = db.Column(db.String, db.ForeignKey("collector.id"))
    collector = db.relationship("Collector", back_populates="sources")

    parameter_values = db.relationship("ParameterValue", secondary="osint_source_parameter_value", cascade="all")

    word_lists = db.relationship("WordList", secondary="osint_source_word_list")

    modified = db.Column(db.DateTime, default=datetime.now(TZ))
    last_collected = db.Column(db.DateTime, default=None)
    last_attempted = db.Column(db.DateTime, default=None)
    state = db.Column(db.SmallInteger, default=0)
    last_error_message = db.Column(db.String, default=None)
    last_data = db.Column(JSON, default=None)
    enabled = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    collecting = None
    next_run = None
    status = None

    def __init__(
        self,
        id: str,  # noqa: A002, ARG002
        name: str,
        description: str,
        collector_id: str,
        parameter_values: list[ParameterValue],
        word_lists: list[WordList],
        osint_source_groups: list[OSINTSourceGroup],
        enabled: bool = True,
    ) -> None:
        """Initialize OSINT source object.

        Args:
            id (str): Source GUID.
            name (str): Source name.
            description (str): Source description.
            collector_id (str): Collector GUID.
            parameter_values (list[ParameterValue]): List of parameter values.
            word_lists (list[WordList]): List of word lists.
            osint_source_groups (list[OSINTSourceGroup]): List of OSINT source groups.
            enabled (bool): Whether the collector should collect this source. Last argument with a
                default, because import_new() builds a source positionally.
        """
        self.id = str(uuid.uuid4())
        self.enabled = enabled
        self.name = name
        self.description = description
        self.collector_id = collector_id
        self.parameter_values = parameter_values
        self.tag = ""

        self.word_lists = []
        for word_list in word_lists:
            self.word_lists.append(WordList.find(word_list.id))

        self.osint_source_groups = []
        for osint_source_group in osint_source_groups:
            group = OSINTSourceGroup.find(osint_source_group.id)
            if not group.default:
                self.osint_source_groups.append(group)

    @orm.reconstructor
    def reconstruct(self) -> None:
        """Reconstruct the object after being loaded from the database."""
        self.tag = "mdi-animation-outline"

    @classmethod
    def find(cls, source_id: str) -> OSINTSource:
        """Find OSINT source by ID.

        Args:
            source_id (str): Source ID.

        Returns:
            OSINTSource: OSINT source object.
        """
        return db.session.get(cls, source_id)

    @classmethod
    def get_all(cls) -> list[OSINTSource]:
        """Get all OSINT sources.

        Returns:
            List[OSINTSource]: List of OSINT sources.
        """
        return cls.query.order_by(db.asc(OSINTSource.name)).all()

    @classmethod
    def get(cls, search: str) -> tuple[list[OSINTSource], int]:
        """Get OSINT sources.

        Args:
            search (str): Search string.

        Returns:
            Tuple[List[OSINTSource], int]: List of OSINT sources and count.
        """
        query = cls.query

        if search is not None:
            search_string = f"%{search}%"
            query = query.join(Collector, OSINTSource.collector_id == Collector.id).filter(
                or_(
                    OSINTSource.name.ilike(search_string),
                    OSINTSource.description.ilike(search_string),
                    Collector.type.ilike(search_string),
                ),
            )

        return query.order_by(func.lower(OSINTSource.name)).all(), query.count()

    @classmethod
    def get_all_json(cls, search: str) -> dict:
        """Get all OSINT sources in JSON format.

        Args:
            search (str): Search string.

        Returns:
            dict: JSON response.
        """
        sources, count = cls.get(search)
        # Only a running collector node knows when a source is next due, so it is cached rather
        # than stored; a source with no cached value simply has no countdown.
        source_ids = [source.id for source in sources]
        next_runs = run_state_cache.get_next_runs(source_ids)
        collecting = run_state_cache.get_collecting(source_ids)
        for source in sources:
            source.next_run = next_runs.get(source.id)
            source.collecting = source.id in collecting
            source.osint_source_groups = OSINTSourceGroup.get_for_osint_source(source.id)
            source.status = "green"
            if not source.enabled:
                source.status = "gray"  # switched off, nothing else about it matters
            for param in source.parameter_values:  # list, we can't access item by key
                if param.parameter.key == "REFRESH_INTERVAL" and (param.value in {"", "0"}):
                    source.status = "gray"
                    break  # don't check other parameters - high priority
                if (
                    param.parameter.key == "WARNING_INTERVAL"
                    and param.value not in {"", "0"}
                    and source.last_collected
                    and (source.last_collected.replace(tzinfo=TZ) + timedelta(days=int(param.value))) < datetime.now(TZ)
                ):
                    source.status = "orange"
                # don't break, we need to check also REFRESH_INTERVAL because has higher priority
            if source.last_error_message and source.status != "gray":
                source.status = "red"  # disabled has higher priority, overwrite other status

        schema = OSINTSourcePresentationSchema(many=True)
        items = schema.dump(sources)
        return {"total_count": count, "items": items}

    @classmethod
    def get_all_for_collector_json(cls, collector_node: CollectorsNode, collector_type: str) -> dict | None:
        """Get all OSINT sources for a collector in JSON format.

        Args:
            collector_node (CollectorNode): Collector node object.
            collector_type (str): Collector type.

        Returns:
            dict: JSON response.
        """
        for collector in collector_node.collectors:
            if collector.type == collector_type:
                sources_schema = OSINTSourceSchema(many=True)
                sources = sources_schema.dump(collector.sources)
                # What this node may fetch from an internal network (see shared.url_guard). It is
                # the node's setting, written here and nowhere else: a source cannot carry its own.
                allowed = getattr(collector_node, "allowed_private_targets", None) or ""
                for source in sources:
                    source["allowed_private_targets"] = allowed
                return sources
        return None

    @classmethod
    def add_new(cls, data: dict) -> OSINTSource:
        """Add a new OSINT source.

        Args:
            data (dict): OSINT source data.

        Returns:
            OSINTSource: New OSINT source object.
        """
        new_osint_source_schema = NewOSINTSourceSchema()
        osint_source = new_osint_source_schema.load(data)
        db.session.add(osint_source)

        if len(osint_source.osint_source_groups) > 0:
            for osint_source_group in osint_source.osint_source_groups:
                osint_source_group.osint_sources.append(osint_source)
        else:
            default_group = OSINTSourceGroup.get_default()
            default_group.osint_sources.append(osint_source)

        db.session.commit()

        return osint_source

    @classmethod
    def import_new(cls, osint_source: OSINTSource, collector: Collector) -> None:
        """Import an existing OSINT source.

        Args:
            osint_source (OSINTSource): Existing OSINT source object.
            collector (Collector): Collector object.
        """
        parameter_values = []
        for parameter_value in osint_source.parameter_values:
            for parameter in collector.parameters:
                if parameter.key == parameter_value.parameter.key:
                    new_parameter_value = ParameterValue(parameter_value.value, parameter)
                    parameter_values.append(new_parameter_value)
                    break
        # create missing parameters (old export)
        key_param_lookup = {param.parameter.key: param for param in osint_source.parameter_values}
        for def_par in collector.parameters:
            if def_par.key not in key_param_lookup:
                new_parameter_value = ParameterValue(def_par.default_value, def_par)
                parameter_values.append(new_parameter_value)

        news_osint_source = OSINTSource("", osint_source.name, osint_source.description, collector.id, parameter_values, [], [])

        db.session.add(news_osint_source)
        default_group = OSINTSourceGroup.get_default()
        default_group.osint_sources.append(news_osint_source)
        db.session.commit()

    @classmethod
    def delete(cls, osint_source_id: str) -> None:
        """Delete an OSINT source.

        Args:
            osint_source_id (str): OSINT source ID.
        """
        osint_source = db.session.get(cls, osint_source_id)
        db.session.delete(osint_source)
        db.session.commit()

    @classmethod
    def update(cls, osint_source_id: str, data: dict) -> tuple[OSINTSource, OSINTSourceGroup]:
        """Update an OSINT source.

        Args:
            osint_source_id (str): OSINT source ID.
            data (dict): OSINT source data.

        Returns:
            Tuple[OSINTSource, OSINTSourceGroup]: Updated OSINT source and default group.
        """
        new_osint_source_schema = NewOSINTSourceSchema()
        updated_osint_source = new_osint_source_schema.load(data)
        osint_source = db.session.get(cls, osint_source_id)
        osint_source.name = updated_osint_source.name
        osint_source.description = updated_osint_source.description

        # `enabled` is deliberately not copied here. The edit payload does not carry it, so the
        # schema would default it to True and saving any other field would switch a disabled
        # source back on. set_enabled() is the only writer.

        if updated_osint_source.collector_id and updated_osint_source.collector_id != osint_source.collector_id:
            target_collector = db.session.get(Collector, updated_osint_source.collector_id)
            if target_collector is None:
                msg = f"Target collector {updated_osint_source.collector_id} not found"
                raise ValueError(msg)
            osint_source.collector_id = target_collector.id

        # existing parameters are updated
        for value in osint_source.parameter_values:
            for updated_value in updated_osint_source.parameter_values:
                if value.parameter_id == updated_value.parameter_id:
                    # A secret saved empty keeps its value: the GUI never receives it.
                    value.value = keep_secret_parameter(
                        value.parameter.key,
                        value.value,
                        updated_value.value,
                        clear=getattr(updated_value, "clear_stored", False),
                    )
        # create missing parameters (re-save old version, re-assigning no new type)
        id_param_lookup = {param.parameter.id: param for param in osint_source.parameter_values}
        for par in updated_osint_source.parameter_values:
            if par.parameter_id not in id_param_lookup:
                param = Parameter.find(par.parameter_id)
                new_parameter_value = ParameterValue(par.value, param)
                osint_source.parameter_values.append(new_parameter_value)
        # delete removed parameters
        for value in osint_source.parameter_values:
            for updated_value in updated_osint_source.parameter_values:
                if value.parameter_id == updated_value.parameter_id:
                    break
            else:
                db.session.delete(value)

        osint_source.word_lists = updated_osint_source.word_lists

        current_groups = OSINTSourceGroup.get_for_osint_source(osint_source_id)
        default_group = None
        for group in current_groups:
            if group.default:
                default_group = group

            for source in group.osint_sources:
                if source.id == osint_source_id:
                    group.osint_sources.remove(source)
                    break

        if len(updated_osint_source.osint_source_groups) > 0:
            for osint_source_group in updated_osint_source.osint_source_groups:
                osint_source_group.osint_sources.append(osint_source)
        else:
            default_group = OSINTSourceGroup.get_default()
            default_group.osint_sources.append(osint_source)

        db.session.commit()

        return osint_source, default_group

    @classmethod
    def set_enabled(cls, osint_source_id: str, enabled: bool) -> None:
        """Switch a source on or off.

        A run already in progress is not interrupted; there is no way to cancel one.

        Args:
            osint_source_id (str): Osint source Id.
            enabled (bool): Whether the collector should collect this source.
        """
        osint_source = db.session.get(cls, osint_source_id)
        osint_source.enabled = enabled
        db.session.commit()

    @classmethod
    def mark_collection_started(cls, osint_source_id: str) -> None:
        """Record that a collector has begun collecting a source.

        Called for every run, scheduled or on demand, from the callback the collector already
        makes when it starts.

        Args:
            osint_source_id (str): Osint source Id.
        """
        osint_source = db.session.get(cls, osint_source_id)
        osint_source.last_attempted = datetime.now(TZ)
        db.session.commit()
        run_state_cache.mark_collecting(osint_source_id)

    @classmethod
    def mark_collection_finished(cls, osint_source_id: str, error_message: str | None) -> None:
        """Record that a collector has finished collecting a source.

        Called for every run from the callback the collector makes at the end, which reports an
        empty message when the run succeeded.

        Args:
            osint_source_id (str): Osint source Id.
            error_message (str): What went wrong, empty or None when nothing did.
        """
        osint_source = db.session.get(cls, osint_source_id)
        osint_source.last_error_message = error_message
        db.session.commit()
        run_state_cache.clear_collecting(osint_source_id)

    @classmethod
    def update_collected(cls, osint_source_id: str) -> None:
        """Update collector's "last collected" record with current datetime (only when some data is collected).

        Args:
            osint_source_id (int): Osint source Id.
        """
        osint_source = db.session.get(cls, osint_source_id)
        osint_source.last_collected = datetime.now(TZ)
        db.session.commit()

    @classmethod
    def update_last_attempt(cls, osint_source_id: str) -> None:
        """Update collector's "last attempted" record with the current datetime.

        Args:
            osint_source_id (int): Osint source Id.
        """
        osint_source = db.session.get(cls, osint_source_id)
        osint_source.last_attempted = datetime.now(TZ)
        db.session.commit()

    @classmethod
    def update_last_error_message(cls, osint_source_id: str, error_message: str) -> None:
        """Update collector's "last error message" with the current one.

        Args:
            osint_source_id (int): Osint source Id.
            error_message (str): Error message.
        """
        osint_source = db.session.get(cls, osint_source_id)
        osint_source.last_error_message = error_message
        db.session.commit()


class OSINTSourceParameterValue(db.Model):
    """OSINT Source Parameter Value model.

    Attributes:
        osint_source_id (str): OSINT source ID.
        parameter_value_id (int): Parameter value ID.
    """

    osint_source_id = db.Column(db.String, db.ForeignKey("osint_source.id"), primary_key=True)
    parameter_value_id = db.Column(db.Integer, db.ForeignKey("parameter_value.id"), primary_key=True)


class OSINTSourceWordList(db.Model):
    """OSINT Source Word List model.

    Attributes:
        osint_source_id (str): OSINT source ID.
        word_list_id (int): Word list ID.
    """

    osint_source_id = db.Column(db.String, db.ForeignKey("osint_source.id"), primary_key=True)
    word_list_id = db.Column(db.Integer, db.ForeignKey("word_list.id"), primary_key=True)


class NewOSINTSourceSchema(OSINTSourceSchema):
    """Schema for creating a new OSINT source.

    Attributes:
        parameter_values (List[NewParameterValueSchema]): List of parameter values.
        word_lists (List[WordListIdSchema]): List of word list IDs.
        osint_source_groups (List[OSINTSourceGroupIdSchema]): List of OSINT source group IDs.
    """

    parameter_values = fields.List(fields.Nested(NewParameterValueSchema))
    word_lists = fields.List(fields.Nested(WordListIdSchema))
    osint_source_groups = fields.List(fields.Nested(OSINTSourceGroupIdSchema))

    @post_load
    def make_osint_source(self, data: dict, **kwargs) -> OSINTSource:  # noqa: ARG002, ANN003
        """Create a new OSINT source object from the schema data.

        Args:
            data (dict): Schema data.
            kwargs: Arbitrary keyword arguments.

        Returns:
            OSINTSource: New OSINT source object.
        """
        return OSINTSource(**data)


class OSINTSourceGroup(db.Model):
    """OSINT Source Group model.

    Attributes:
        id (str): Group GUID.
        name (str): Group name.
        description (str): Group description.
        default (bool): Default group flag.
        osint_sources (List[OSINTSource]): List of OSINT sources.
    """

    id = db.Column(db.String(64), primary_key=True)
    name = db.Column(db.String(), nullable=False)
    description = db.Column(db.String())
    default = db.Column(db.Boolean(), default=False)

    osint_sources = db.relationship("OSINTSource", secondary="osint_source_group_osint_source")

    def __init__(
        self,
        id: str,  # noqa: A002, ARG002
        name: str,
        description: str,
        default: bool,  # noqa: ARG002
        osint_sources: list[OSINTSource],
    ) -> None:
        """Initialize OSINT source group object."""
        self.id = str(uuid.uuid4())
        self.name = name
        self.description = description
        self.default = False
        self.osint_sources = []
        self.tag = ""
        for osint_source in osint_sources:
            self.osint_sources.append(OSINTSource.find(osint_source.id))

    @orm.reconstructor
    def reconstruct(self) -> None:
        """Reconstruct the object after being loaded from the database."""
        self.tag = "mdi-folder-multiple"

    @classmethod
    def find(cls, group_id: str) -> OSINTSourceGroup:
        """Find OSINT source group by ID.

        Args:
            group_id (str): Group GUID.

        Returns:
            OSINTSourceGroup: OSINT source group object.
        """
        return db.session.get(cls, group_id)

    @classmethod
    def get_all(cls) -> list[OSINTSourceGroup]:
        """Get all OSINT source groups.

        Returns:
            List[OSINTSourceGroup]: List of OSINT source groups.
        """
        return cls.query.order_by(db.asc(OSINTSourceGroup.name)).all()

    @classmethod
    def get_for_osint_source(cls, osint_source_id: str) -> list[OSINTSourceGroup]:
        """Get OSINT source groups for a source.

        Args:
            osint_source_id (str): Source GUID.

        Returns:
            List[OSINTSourceGroup]: List of OSINT source groups.
        """
        return cls.query.join(
            OSINTSourceGroupOSINTSource,
            and_(
                OSINTSourceGroupOSINTSource.osint_source_id == osint_source_id,
                OSINTSourceGroup.id == OSINTSourceGroupOSINTSource.osint_source_group_id,
            ),
        ).all()

    @classmethod
    def get_default(cls) -> OSINTSourceGroup:
        """Get the default OSINT source group.

        Returns:
            OSINTSourceGroup: Default OSINT source group object.
        """
        return cls.query.filter(OSINTSourceGroup.default.is_(True)).first()

    @classmethod
    def adopt_orphan(cls, osint_source_id: str, leaving_group_id: str | None = None) -> OSINTSourceGroup | None:
        """Put a source that is in no group into the default group. The caller commits.

        A source in no group is still collected, but its items have no group to be shown in.

        Args:
            osint_source_id (str): Source GUID.
            leaving_group_id (str | None): A group the source is being taken out of, or that is
                being deleted: it does not count as one of its groups.

        Returns:
            OSINTSourceGroup | None: The default group when the source was put into it; None when
                the source is in another group, or there is no such source or no default group.
        """
        if any(group.id != leaving_group_id for group in cls.get_for_osint_source(osint_source_id)):
            return None
        source = OSINTSource.find(osint_source_id)
        default_group = cls.get_default()
        if source is None or default_group is None:
            return None
        default_group.osint_sources.append(source)
        return default_group

    @classmethod
    def allowed_with_acl(cls, group_id: str, user: User, see: bool, access: bool, modify: bool) -> bool:
        """Check if the user is allowed to access the group.

        Args:
            group_id (str): Group ID.
            user (User): User object.
            see (bool): See permission.
            access (bool): Access permission.
            modify (bool): Modify permission.

        Returns:
            bool: True if the user is allowed to access the group, False otherwise.
        """
        query = db.session.query(OSINTSourceGroup.id).distinct().group_by(OSINTSourceGroup.id).filter(OSINTSourceGroup.id == group_id)

        query = query.outerjoin(ACLEntry, and_(OSINTSourceGroup.id == ACLEntry.item_id, ACLEntry.item_type == ItemType.OSINT_SOURCE_GROUP))

        query = ACLEntry.apply_query(query, user, see, access, modify)

        return query.scalar() is not None

    @classmethod
    def get(cls, search: str, user: User, acl_check: bool) -> tuple[list[OSINTSourceGroup], int]:
        """Get OSINT source groups.

        Args:
            search (str): Search string.
            user (User): User object.
            acl_check (bool): ACL check flag.

        Returns:
            Tuple[List[OSINTSourceGroup], int]: List of OSINT source groups and count
        """
        query = cls.query.distinct().group_by(OSINTSourceGroup.id)

        if acl_check is True:
            query = query.outerjoin(
                ACLEntry,
                and_(OSINTSourceGroup.id == ACLEntry.item_id, ACLEntry.item_type == ItemType.OSINT_SOURCE_GROUP),
            )
            query = ACLEntry.apply_query(query, user, see=True, access=False, modify=False)

        if search is not None:
            search_string = f"%{search}%"
            query = query.filter(or_(OSINTSourceGroup.name.ilike(search_string), OSINTSourceGroup.description.ilike(search_string)))

        return query.order_by(db.asc(OSINTSourceGroup.default), db.asc(OSINTSourceGroup.name)).all(), query.count()

    @classmethod
    def get_all_json(cls, search: str, user: User, acl_check: bool) -> dict:
        """Get all OSINT source groups in JSON format.

        Args:
            search (str): Search string.
            user (User): User object.
            acl_check (bool): ACL check flag.

        Returns:
            dict: JSON response.
        """
        groups, count = cls.get(search, user, acl_check)
        group_schema = OSINTSourceGroupPresentationSchema(many=True)
        return {"total_count": count, "items": group_schema.dump(groups)}

    @classmethod
    def get_for_entry(cls, user: User) -> list[OSINTSourceGroup]:
        """The groups a user may enter news items into by hand: those they may access.

        Args:
            user (User): User object.

        Returns:
            List[OSINTSourceGroup]: The groups, the default one first.
        """
        query = cls.query.distinct().group_by(OSINTSourceGroup.id)
        query = query.outerjoin(ACLEntry, and_(OSINTSourceGroup.id == ACLEntry.item_id, ACLEntry.item_type == ItemType.OSINT_SOURCE_GROUP))
        query = ACLEntry.apply_query(query, user, see=False, access=True, modify=False)
        return query.order_by(db.desc(OSINTSourceGroup.default), db.asc(OSINTSourceGroup.name)).all()

    @classmethod
    def get_for_entry_json(cls, user: User) -> list[dict]:
        """The groups a user may enter news items into, for the Add news item dialog.

        Args:
            user (User): User object.

        Returns:
            list[dict]: ``{id, name, default}`` of each group.
        """
        return [{"id": group.id, "name": group.name, "default": bool(group.default)} for group in cls.get_for_entry(user)]

    @classmethod
    def add(cls, data: dict) -> None:
        """Add a new OSINT source group.

        Args:
            data (dict): OSINT source group data.
        """
        new_osint_source_group_schema = NewOSINTSourceGroupSchema()
        osint_source_group = new_osint_source_group_schema.load(data)
        db.session.add(osint_source_group)
        db.session.commit()

    @classmethod
    def delete(cls, osint_source_group_id: str) -> tuple[dict, HTTPStatus]:
        """Delete an OSINT source group.

        Args:
            osint_source_group_id (str): OSINT source group GUID.

        Returns:
            Tuple[str, int]: Message and status code.
        """
        from model.attribute_extraction_rule import AttributeExtractionRule  # noqa: PLC0415 Must be here, because circular import error
        from model.news_item import NewsItemAggregate  # noqa: PLC0415 Must be here, because circular import error

        osint_source_group = db.session.get(cls, osint_source_group_id)
        if osint_source_group.default is False:
            AttributeExtractionRule.disable_rules_scoped_only_to(osint_source_group_id)
            # Its sources that are in no other group go to the default one: left in none, they
            # would be collected into nowhere.
            for source in list(osint_source_group.osint_sources):
                cls.adopt_orphan(source.id, osint_source_group_id)
            db.session.delete(osint_source_group)
            db.session.commit()
            # Checking multiple source group assignments is problematic due to the existence of more NewsItemsAggregate records
            # and the source assignment may change over time. Let's move them to the default group.
            default_group = cls.get_default()
            news_item_aggregates = NewsItemAggregate.get_news_items_aggregate_by_source_group(None)  # we use db delete rule: set null
            for item in news_item_aggregates:
                item.osint_source_group_id = default_group.id
            db.session.commit()
            return "", HTTPStatus.OK
        return {"message": "could_not_delete_default_group"}, HTTPStatus.BAD_REQUEST

    @classmethod
    def update(cls, osint_source_group_id: str, data: dict) -> tuple[set, dict, HTTPStatus]:
        """Update an OSINT source group.

        Args:
            osint_source_group_id (str): OSINT source group ID.
            data (dict): OSINT source group data.

        Returns:
            Tuple[Set[OSINTSource], str, int]: Set of sources in the default group, message and status code.
        """
        new_osint_source_group_schema = NewOSINTSourceGroupSchema()
        updated_osint_source_group = new_osint_source_group_schema.load(data)
        osint_source_group = db.session.get(cls, osint_source_group_id)
        if osint_source_group.default is False:
            previous_sources = list(osint_source_group.osint_sources)
            osint_source_group.name = updated_osint_source_group.name
            osint_source_group.description = updated_osint_source_group.description
            osint_source_group.osint_sources = updated_osint_source_group.osint_sources

            sources_in_default_group = set()
            for source in osint_source_group.osint_sources:
                current_groups = OSINTSourceGroup.get_for_osint_source(source.id)
                for current_group in current_groups:
                    if current_group.default:
                        current_group.osint_sources.remove(source)
                        sources_in_default_group.add(source)
                        break

            # A source taken out of the group that is in no other one goes to the default group:
            # left in none, it would be collected into nowhere.
            kept_ids = {source.id for source in osint_source_group.osint_sources}
            for source in previous_sources:
                if source.id not in kept_ids:
                    cls.adopt_orphan(source.id, osint_source_group_id)

            db.session.commit()

            return sources_in_default_group, "", HTTPStatus.OK
        return None, {"message": "could_not_modify_default_group"}, HTTPStatus.BAD_REQUEST


class OSINTSourceGroupOSINTSource(db.Model):
    """OSINT Source Group OSINT Source model.

    Attributes:
        osint_source_group_id (str): OSINT source group ID.
        osint_source_id (str): OSINT source ID.
    """

    osint_source_group_id = db.Column(db.String, db.ForeignKey("osint_source_group.id"), primary_key=True)
    osint_source_id = db.Column(db.String, db.ForeignKey("osint_source.id"), primary_key=True)


class NewOSINTSourceGroupSchema(OSINTSourceGroupSchema):
    """Schema for creating a new OSINT source group.

    Attributes:
        osint_sources (List[OSINTSourceIdSchema]): List of OSINT source IDs.
    """

    osint_sources = fields.Nested(OSINTSourceIdSchema, many=True)

    @post_load
    def make(self, data: dict, **kwargs) -> OSINTSourceGroup:  # noqa: ARG002, ANN003
        """Create a new OSINT source group object from the schema data.

        Args:
            data (dict): Schema data.
            kwargs: Arbitrary keyword arguments.

        Returns:
            OSINTSourceGroup: New OSINT source group object.
        """
        return OSINTSourceGroup(**data)
