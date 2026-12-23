"""Schemas describing a collector."""

from marshmallow import Schema, fields, post_load

from shared.schema.parameter import ParameterSchema


class CollectorSchema(Schema):
    """Schema for a collector with its parameters."""

    id = fields.Str()
    type = fields.Str()
    name = fields.Str()
    description = fields.Str()
    parameters = fields.List(fields.Nested(ParameterSchema))


class CollectorSchemaWithOutParameters(Schema):
    """Schema for a collector without its parameters."""

    id = fields.Str()
    type = fields.Str()
    name = fields.Str()
    description = fields.Str()


class CollectorExportSchema(Schema):
    """Schema for a collector in an export."""

    type = fields.Str()

    @post_load
    def make(self, data: dict, **_kwargs: object) -> "CollectorExport":
        """Create a `CollectorExport` from the deserialized data.

        Args:
            data (dict): The deserialized data.
            **_kwargs: The arguments marshmallow passes to every hook.

        Returns:
            CollectorExport: The exported collector.
        """
        return CollectorExport(**data)


class CollectorExport:
    """A collector, as exported."""

    def __init__(self, type: str) -> None:  # noqa: A002 - filled by CollectorExportSchema from the "type" key
        """Initialize an exported collector.

        Args:
            type (str): The collector type.
        """
        self.type = type
