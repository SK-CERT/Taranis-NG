"""Schemas and models for the value a preset or source gives to a parameter."""

from marshmallow import Schema, fields, post_load

from shared.schema.parameter import Parameter, ParameterExport, ParameterExportSchema, ParameterSchema


class ParameterValueSchema(Schema):
    """Schema for a parameter value together with the parameter it belongs to."""

    value = fields.Str(load_default="")
    parameter = fields.Nested(ParameterSchema)

    @post_load
    def make_parameter_value(self, data: dict, **_kwargs: object) -> "ParameterValue":
        """Create a `ParameterValue` from the deserialized data.

        Args:
            data (dict): The deserialized data.
            **_kwargs: The arguments marshmallow passes to every hook.

        Returns:
            ParameterValue: The parameter value.
        """
        return ParameterValue(**data)


class ParameterValue:
    """The value given to a parameter."""

    def __init__(self, value: str, parameter: Parameter) -> None:
        """Initialize a parameter value.

        Args:
            value (str): The value.
            parameter (Parameter): The parameter the value is for.
        """
        self.value = value
        self.parameter = parameter


class ParameterValueExportSchema(Schema):
    """Schema for a parameter value in an export."""

    value = fields.Str(load_default="")
    parameter = fields.Nested(ParameterExportSchema)

    @post_load
    def make(self, data: dict, **_kwargs: object) -> "ParameterValueExport":
        """Create a `ParameterValueExport` from the deserialized data.

        Args:
            data (dict): The deserialized data.
            **_kwargs: The arguments marshmallow passes to every hook.

        Returns:
            ParameterValueExport: The exported parameter value.
        """
        return ParameterValueExport(**data)


class ParameterValueExport:
    """The value given to a parameter, as exported."""

    def __init__(self, value: str, parameter: ParameterExport) -> None:
        """Initialize an exported parameter value.

        Args:
            value (str): The value.
            parameter (ParameterExport): The exported parameter the value is for.
        """
        self.value = value
        self.parameter = parameter
