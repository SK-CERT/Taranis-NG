"""Schema for a postal address."""

from marshmallow import Schema, fields


class AddressSchema(Schema):
    """Schema for a postal address."""

    street = fields.Str()
    city = fields.Str()
    zip = fields.Str()
    country = fields.Str()
