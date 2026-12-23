"""Collector model."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from managers.db_manager import db
from marshmallow import fields, post_load
from model.parameter import NewParameterSchema
from shared.schema.collector import CollectorSchema

if TYPE_CHECKING:
    from model.parameter import Parameter


class NewCollectorSchema(CollectorSchema):
    """New collector schema.

    Attributes:
        parameters: List of parameters
    """

    parameters = fields.List(fields.Nested(NewParameterSchema))

    @post_load
    def make_collector(self, data: dict, **kwargs) -> Collector:  # noqa: ANN003, ARG002 - marshmallow passes many/partial to post_load hooks
        """Create a new collector.

        Args:
            data (dict): Collector data.
            **kwargs: Extra arguments marshmallow passes to post_load hooks.

        Returns:
            Collector: New collector.
        """
        return Collector(**data)


class Collector(db.Model):
    """Collector model: one collector of a collectors node.

    Attributes:
        id: Collector GUID
        name: Collector name
        description: Collector description
        type: Collector type
        parameters: List of parameters
        node_id: Collectors node GUID
        node: Collectors node
        sources: The OSINT sources using this collector
    """

    id = db.Column(db.String(64), primary_key=True)
    name = db.Column(db.String(), nullable=False)
    description = db.Column(db.String())

    type = db.Column(db.String(), nullable=False)

    parameters = db.relationship("Parameter", secondary="collector_parameter")

    node_id = db.Column(db.String, db.ForeignKey("collectors_node.id"))
    node = db.relationship("CollectorsNode", back_populates="collectors")

    sources = db.relationship("OSINTSource", back_populates="collector")

    def __init__(self, name: str, description: str, type: str, parameters: list[Parameter]) -> None:  # noqa: A002 - the schema field marshmallow unpacks into the constructor
        """Initialize collector."""
        self.id = str(uuid.uuid4())
        self.name = name
        self.description = description
        self.type = type
        self.parameters = parameters

    @classmethod
    def create_all(cls, collectors_data: list[dict]) -> list[Collector]:
        """Create collectors from their data.

        Args:
            collectors_data (list[dict]): Collectors data.

        Returns:
            list[Collector]: New collectors.
        """
        new_collector_schema = NewCollectorSchema(many=True)
        return new_collector_schema.load(collectors_data)


class CollectorParameter(db.Model):
    """Collector parameter model.

    Attributes:
        collector_id: Collector GUID
        parameter_id: Parameter id
    """

    collector_id = db.Column(db.String, db.ForeignKey("collector.id"), primary_key=True)
    parameter_id = db.Column(db.Integer, db.ForeignKey("parameter.id"), primary_key=True)
