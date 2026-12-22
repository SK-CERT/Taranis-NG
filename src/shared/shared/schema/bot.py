"""Schema describing a bot."""

from marshmallow import Schema, fields

from shared.schema.parameter import ParameterSchema


class BotSchema(Schema):
    """Schema for a bot with its parameters."""

    id = fields.Str()
    type = fields.Str()
    name = fields.Str()
    description = fields.Str()
    parameters = fields.List(fields.Nested(ParameterSchema))
