"""Remote Access and Remote Node models."""

import uuid as uuid_generator
from datetime import datetime
from typing import TYPE_CHECKING, Any

from managers.db_manager import db
from managers.log_manager import logger
from marshmallow import fields, post_load
from model.osint_source import OSINTSource
from model.report_item_type import ReportItemType
from shared.schema.osint_source import OSINTSourceIdSchema
from shared.schema.remote import RemoteAccessPresentationSchema, RemoteAccessSchema, RemoteNodePresentationSchema, RemoteNodeSchema
from shared.schema.report_item_type import ReportItemTypeIdSchema
from sqlalchemy import and_, or_, orm

if TYPE_CHECKING:
    from shared.schema.osint_source import OSINTSourceId
    from shared.schema.report_item_type import ReportItemTypeId

# The remote sync exchanges its timestamps as naive text in this format, and the columns store them naive.
SYNC_TIME_FORMAT = "%Y-%m-%d %H:%M:%S.%f"


class NewRemoteAccessSchema(RemoteAccessSchema):
    """Marshmallow schema for creating a new Remote Access.

    Args:
        RemoteAccessSchema: Base schema for Remote Access.

    Attributes:
        osint_sources: List of OSINT sources.
        report_item_types: List of report item types.
    """

    osint_sources = fields.Nested(OSINTSourceIdSchema, many=True)
    report_item_types = fields.Nested(ReportItemTypeIdSchema, many=True)

    @post_load
    def make(self, data: dict, **kwargs) -> "RemoteAccess":  # noqa: ANN003, ARG002 - marshmallow passes many/partial to post_load hooks
        """Create a new Remote Access object from the schema data.

        Args:
            data (dict): Schema data.
            **kwargs: Extra arguments marshmallow passes to post_load hooks.

        Returns:
            RemoteAccess: New Remote Access object.
        """
        return RemoteAccess(**data)


class RemoteAccess(db.Model):
    """Model for Remote Access.

    Attributes:
        id: Unique identifier.
        name: Name of the Remote Access.
        description: Description of the Remote Access.
        enabled: Whether the Remote Access is enabled.
        connected: Whether the Remote Access is connected.
        api_key: API key for the Remote Access.
        osint_sources: List of OSINT sources.
        report_item_types: List of report item types.
        event_id: Unique identifier for the Remote Access.
        last_synced_news_items: Last time news items were synced.
        last_synced_report_items: Last time report items were synced.
    """

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(), nullable=False)
    description = db.Column(db.String())

    enabled = db.Column(db.Boolean)
    connected = db.Column(db.Boolean, default=False)
    api_key = db.Column(db.String(), unique=True)

    osint_sources = db.relationship("OSINTSource", secondary="remote_access_osint_source")
    report_item_types = db.relationship("ReportItemType", secondary="remote_access_report_item_type")

    event_id = db.Column(db.String(64), unique=True)
    # The default is the naive time the module was imported at, as it always has been.
    last_synced_news_items = db.Column(db.DateTime, default=datetime.now())  # noqa: DTZ005 - naive column, see above
    last_synced_report_items = db.Column(db.DateTime, default=datetime.now())  # noqa: DTZ005 - naive column, see above

    def __init__(
        self,
        id: int | None,  # noqa: A002, ARG002 - the schema field marshmallow unpacks into the constructor
        name: str,
        description: str | None,
        enabled: bool | None,
        api_key: str | None,
        osint_sources: "list[OSINTSourceId]",
        report_item_types: "list[ReportItemTypeId]",
    ) -> None:
        """Initialize a new Remote Access object."""
        self.id = None
        self.name = name
        self.description = description
        self.enabled = enabled
        self.api_key = api_key
        self.event_id = str(uuid_generator.uuid4())
        self.title = ""
        self.subtitle = ""
        self.tag = ""
        self.status = ""

        self.osint_sources = []
        for osint_source in osint_sources:
            self.osint_sources.append(OSINTSource.find(osint_source.id))

        self.report_item_types = []
        for report_item_type in report_item_types:
            self.report_item_types.append(ReportItemType.find(report_item_type.id))

    @orm.reconstructor
    def reconstruct(self) -> None:
        """Reconstruct the Remote Access object."""
        self.title = self.name
        self.subtitle = self.description
        self.tag = "mdi-remote-desktop"
        if self.enabled is False:
            self.status = "red"
        elif self.connected is True:
            self.status = "green"
        else:
            self.status = "orange"

    @classmethod
    def get_by_api_key(cls, api_key: str) -> "RemoteAccess | None":
        """Get a Remote Access by API key.

        Args:
            api_key (str): The API key.

        Returns:
            RemoteAccess | None: The Remote Access with that key, if any.
        """
        return cls.query.filter_by(api_key=api_key).first()

    @classmethod
    def get(cls, search: str | None) -> "tuple[list[RemoteAccess], int]":
        """Get all Remote Accesses.

        Args:
            search (str | None): Search string.

        Returns:
            tuple[list[RemoteAccess], int]: The Remote Accesses and their number.
        """
        query = cls.query

        if search is not None:
            search_string = f"%{search}%"
            query = query.filter(or_(RemoteAccess.name.ilike(search_string), RemoteAccess.description.ilike(search_string)))

        return query.order_by(db.asc(RemoteAccess.name)).all(), query.count()

    @classmethod
    def get_all_json(cls, search: str | None) -> dict[str, Any]:
        """Get all Remote Accesses as JSON.

        Args:
            search (str | None): Search string.

        Returns:
            dict[str, Any]: JSON object containing Remote Accesses.
        """
        remote_accesses, count = cls.get(search)
        schema = RemoteAccessPresentationSchema(many=True)
        return {"total_count": count, "items": schema.dump(remote_accesses)}

    @classmethod
    def get_relevant_for_news_items(cls, osint_source_ids: list[str]) -> list[str]:
        """Get Remote Accesses relevant for news items.

        Args:
            osint_source_ids (list[str]): List of OSINT source IDs.

        Returns:
            list[str]: Event IDs of the Remote Accesses.
        """
        query = db.session.query(RemoteAccess.event_id).join(
            RemoteAccessOSINTSource,
            and_(RemoteAccessOSINTSource.remote_access_id == RemoteAccess.id, RemoteAccessOSINTSource.osint_source_id.in_(osint_source_ids)),
        )

        response = query.all()
        ids = set()
        for rows in response:
            ids.add(rows[0])

        return list(ids)

    @classmethod
    def get_relevant_for_report_item(cls, report_type_id: int) -> list[str]:
        """Get Remote Accesses relevant for a report item type.

        Args:
            report_type_id (int): Report item type ID.

        Returns:
            list[str]: Event IDs of the Remote Accesses.
        """
        query = db.session.query(RemoteAccess.event_id).join(
            RemoteAccessReportItemType,
            and_(
                RemoteAccessReportItemType.remote_access_id == RemoteAccess.id,
                RemoteAccessReportItemType.report_item_type_id == report_type_id,
            ),
        )

        response = query.all()
        ids = set()
        for rows in response:
            ids.add(rows[0])

        return list(ids)

    @classmethod
    def add(cls, data: dict) -> None:
        """Add a new Remote Access.

        Args:
            data (dict): Data for the new Remote Access.
        """
        schema = NewRemoteAccessSchema()
        remote_access = schema.load(data)
        db.session.add(remote_access)
        db.session.commit()

    @classmethod
    def delete(cls, remote_access_id: int) -> None:
        """Delete a Remote Access.

        Args:
            remote_access_id (int): ID of the Remote Access to delete.
        """
        remote_access = db.session.get(cls, remote_access_id)
        db.session.delete(remote_access)
        db.session.commit()

    @classmethod
    def update(cls, remote_access_id: int, data: dict) -> tuple[str, bool]:
        """Update a Remote Access.

        Args:
            remote_access_id (int): ID of the Remote Access to update.
            data (dict): Data to update the Remote Access with.

        Returns:
            tuple[str, bool]: Event ID of the Remote Access, and whether the Remote Access should be disconnected.
        """
        schema = NewRemoteAccessSchema()
        updated_remote_access = schema.load(data)
        remote_access = db.session.get(cls, remote_access_id)
        remote_access.name = updated_remote_access.name
        remote_access.description = updated_remote_access.description
        remote_access.osint_sources = updated_remote_access.osint_sources
        remote_access.report_item_types = updated_remote_access.report_item_types

        disconnect = False
        event_id = remote_access.event_id

        if remote_access.enabled and not updated_remote_access.enabled:
            remote_access.enabled = False
            if remote_access.connected:
                remote_access.connected = False
                disconnect = True
        else:
            remote_access.enabled = updated_remote_access.enabled

        if remote_access.api_key != updated_remote_access.api_key or not remote_access.enabled:
            disconnect = True
            remote_access.connected = False
            remote_access.event_id = str(uuid_generator.uuid4())

        remote_access.api_key = updated_remote_access.api_key
        db.session.commit()

        return event_id, disconnect

    def connect(self) -> dict[str, Any] | tuple[dict[str, str], int]:
        """Remote Access is connecting.

        Returns:
            dict[str, Any] | tuple[dict[str, str], int]: Information about the connection,
                or an error and its HTTP status code.
        """
        try:
            logger.info(f"Remote Access is connecting: {self.name}")
            if self.enabled:
                self.connected = True
                db.session.commit()
                return {
                    "event_id": self.event_id,
                    "last_synced_news_items": format(self.last_synced_news_items),
                    "last_synced_report_items": format(self.last_synced_report_items),
                    "news_items_provided": len(self.osint_sources) > 0,
                    "report_items_provided": len(self.report_item_types) > 0,
                }

        except Exception as ex:
            msg = f"Remote Access connecting failed: {ex}"
            logger.exception(msg)
            return {"error": msg}, 400

        else:
            return {"error": "unauthorized"}, 401

    def disconnect(self) -> dict:
        """Disconnecting Remote Access.

        Returns:
            dict: An empty response.
        """
        logger.info(f"Disconnecting Remote Access: {self.name}")
        self.connected = False
        db.session.commit()
        return {}

    def update_news_items_sync(self, data: dict) -> None:
        """Update the last time news items were synced.

        Args:
            data (dict): Data containing the last sync time.
        """
        self.last_synced_news_items = datetime.strptime(data["last_sync_time"], SYNC_TIME_FORMAT)  # noqa: DTZ007 - naive by design
        db.session.commit()

    def update_report_items_sync(self, data: dict) -> None:
        """Update the last time report items were synced.

        Args:
            data (dict): Data containing the last sync time.
        """
        self.last_synced_report_items = datetime.strptime(data["last_sync_time"], SYNC_TIME_FORMAT)  # noqa: DTZ007 - naive by design
        db.session.commit()


class RemoteAccessOSINTSource(db.Model):
    """Model for Remote Access OSINT Source.

    Attributes:
        remote_access_id: ID of the Remote Access.
        osint_source_id: ID of the OSINT source.
    """

    remote_access_id = db.Column(db.Integer, db.ForeignKey("remote_access.id"), primary_key=True)
    osint_source_id = db.Column(db.String, db.ForeignKey("osint_source.id"), primary_key=True)


class RemoteAccessReportItemType(db.Model):
    """Model for Remote Access Report Item Type.

    Attributes:
        remote_access_id: ID of the Remote Access.
        report_item_type_id: ID of the report item type.
    """

    remote_access_id = db.Column(db.Integer, db.ForeignKey("remote_access.id"), primary_key=True)
    report_item_type_id = db.Column(db.Integer, db.ForeignKey("report_item_type.id"), primary_key=True)


class NewRemoteNodeSchema(RemoteNodeSchema):
    """Marshmallow schema for creating a new Remote Node."""

    @post_load
    def make(self, data: dict, **kwargs) -> "RemoteNode":  # noqa: ANN003, ARG002 - marshmallow passes many/partial to post_load hooks
        """Create a new Remote Node object from the schema data.

        Args:
            data (dict): Schema data.
            **kwargs: Extra arguments marshmallow passes to post_load hooks.

        Returns:
            RemoteNode: New Remote Node object.
        """
        return RemoteNode(**data)


class RemoteNode(db.Model):
    """Model for Remote Node.

    Attributes:
        id: Unique identifier.
        name: Name of the Remote Node.
        description: Description of the Remote Node.
        enabled: Whether the Remote Node is enabled.
        remote_url: URL of the Remote Node.
        events_url: URL of the Remote Node events.
        api_key: API key for the Remote Node.
        sync_news_items: Whether to sync news items.
        osint_source_group_id: ID of the OSINT source group.
        sync_report_items: Whether to sync report items.
        event_id: Unique identifier for the Remote Node.
        last_synced_news_items: Last time news items were synced.
        last_synced_report_items: Last time report items were synced.
    """

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(), nullable=False)
    description = db.Column(db.String())

    enabled = db.Column(db.Boolean)
    remote_url = db.Column(db.String())
    events_url = db.Column(db.String())
    api_key = db.Column(db.String())

    sync_news_items = db.Column(db.Boolean)
    osint_source_group_id = db.Column(db.String, db.ForeignKey("osint_source_group.id"))
    sync_report_items = db.Column(db.Boolean)

    event_id = db.Column(db.String(64), unique=True)
    last_synced_news_items = db.Column(db.DateTime)
    last_synced_report_items = db.Column(db.DateTime)

    def __init__(
        self,
        id: int | None,  # noqa: A002, ARG002 - the schema field marshmallow unpacks into the constructor
        name: str,
        description: str | None,
        enabled: bool | None,
        remote_url: str | None,
        events_url: str | None,
        api_key: str | None,
        sync_news_items: bool | None,
        sync_report_items: bool | None,
        osint_source_group_id: str | None,
    ) -> None:
        """Initialize a new Remote Node object."""
        self.id = None
        self.name = name
        self.description = description
        self.remote_url = remote_url
        self.events_url = events_url
        self.enabled = enabled
        self.api_key = api_key
        self.sync_news_items = sync_news_items
        self.sync_report_items = sync_report_items
        self.osint_source_group_id = osint_source_group_id
        self.title = ""
        self.subtitle = ""
        self.tag = ""
        self.status = ""

    @orm.reconstructor
    def reconstruct(self) -> None:
        """Reconstruct the Remote Node object."""
        self.title = self.name
        self.subtitle = self.description
        self.tag = "mdi-share-variant"
        if self.enabled is False or not self.event_id:
            self.status = "red"
        else:
            self.status = "green"

    @classmethod
    def find(cls, node_id: int) -> "RemoteNode | None":
        """Find a Remote Node by ID.

        Args:
            node_id (int): ID of the Remote Node to find.

        Returns:
            RemoteNode | None: Remote Node object.
        """
        return db.session.get(cls, node_id)

    @classmethod
    def get(cls, search: str | None) -> "tuple[list[RemoteNode], int]":
        """Get all Remote Nodes.

        Args:
            search (str | None): Search string.

        Returns:
            tuple[list[RemoteNode], int]: The Remote Nodes and their number.
        """
        query = cls.query

        if search is not None:
            search_string = f"%{search}%"
            query = query.filter(or_(RemoteNode.name.ilike(search_string), RemoteNode.description.ilike(search_string)))

        return query.order_by(db.asc(RemoteNode.name)).all(), query.count()

    @classmethod
    def get_all_json(cls, search: str | None) -> dict[str, Any]:
        """Get all Remote Nodes as JSON.

        Args:
            search (str | None): Search string.

        Returns:
            dict[str, Any]: JSON object containing Remote Nodes.
        """
        remote_nodes, count = cls.get(search)
        schema = RemoteNodePresentationSchema(many=True)
        return {"total_count": count, "items": schema.dump(remote_nodes)}

    @classmethod
    def add(cls, data: dict) -> None:
        """Add a new Remote Node.

        Args:
            data (dict): Data for the new Remote Node.
        """
        schema = NewRemoteNodeSchema()
        remote_node = schema.load(data)
        db.session.add(remote_node)
        db.session.commit()

    @classmethod
    def delete(cls, remote_node_id: int) -> None:
        """Delete a Remote Node.

        Args:
            remote_node_id (int): ID of the Remote Node to delete.
        """
        remote_node = db.session.get(cls, remote_node_id)
        db.session.delete(remote_node)
        db.session.commit()

    @classmethod
    def update(cls, remote_node_id: int, data: dict) -> bool | None:
        """Update a Remote Node.

        Args:
            remote_node_id (int): ID of the Remote Node to update.
            data (dict): Data to update the Remote Node with.

        Returns:
            bool | None: Whether the Remote Node is enabled.
        """
        schema = NewRemoteNodeSchema()
        updated_remote_node = schema.load(data)
        remote_node = db.session.get(cls, remote_node_id)
        remote_node.name = updated_remote_node.name
        remote_node.description = updated_remote_node.description
        remote_node.enabled = updated_remote_node.enabled
        remote_node.remote_url = updated_remote_node.remote_url
        remote_node.events_url = updated_remote_node.events_url
        remote_node.api_key = updated_remote_node.api_key
        remote_node.sync_news_items = updated_remote_node.sync_news_items
        remote_node.sync_report_items = updated_remote_node.sync_report_items
        remote_node.osint_source_group_id = updated_remote_node.osint_source_group_id
        if remote_node.enabled is False:
            remote_node.event_id = None
        db.session.commit()
        return remote_node.enabled

    def connect(self, access_info: dict) -> None:
        """Connect to a Remote Node.

        Args:
            access_info (dict): Information about the connection.
        """
        self.event_id = access_info["event_id"]
        self.last_synced_news_items = datetime.strptime(access_info["last_synced_news_items"], SYNC_TIME_FORMAT)  # noqa: DTZ007 - naive by design
        self.last_synced_report_items = datetime.strptime(access_info["last_synced_report_items"], SYNC_TIME_FORMAT)  # noqa: DTZ007 - naive by design
        db.session.commit()

    def disconnect(self) -> None:
        """Disconnect from a Remote Node."""
        self.event_id = None
        db.session.commit()
