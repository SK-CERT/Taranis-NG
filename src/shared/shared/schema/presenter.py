"""Schema for presenters.

Returns:
    _type_: _description_
"""

from marshmallow import EXCLUDE, Schema, fields, post_load, pre_load

from shared.schema.message_header import MessageHeaderSchema
from shared.schema.parameter import ParameterSchema
from shared.schema.parameter_value import ParameterValueSchema
from shared.schema.report_item import ReportItemSchema
from shared.schema.report_item_type import ReportItemTypeSchema
from shared.schema.user import UserSchemaBase


class PresenterSchema(Schema):
    """Schema for presenter.

    Args:
        Schema (Any): Base schema class.
    """

    id = fields.Str()
    type = fields.Str()
    name = fields.Str()
    description = fields.Str()
    parameters = fields.List(fields.Nested(ParameterSchema))


class PresenterInputProduct:
    """Real data holding object presented by PresenterInputProductSchema."""

    def __init__(
        self,
        title: str,
        description: str,
        product_format: str,
        product_format_description: str,
        user: UserSchemaBase,
        id: str,  # noqa: A002
        links: list[str] | None = None,
        language: str | None = None,
    ) -> None:
        """Initialize the "presenter input product".

        Args:
            title (str): Title of the product.
            description (str): Description of the product.
            product_format (str): Title of the format the product is rendered in.
            product_format_description (str): Description of that format.
            user (UserSchemaBase): Data about the user who created the product.
            id (str): Id.
            links (list[str]): All sources of the product, numbered by position: ``links[0]`` is
                what ``[1]`` in the texts refers to. Core fills it in when it renders the citations.
            language (str | None): The language the product is rendered in (ISO 639-1); None for
                the content as written.
        """
        self.title = title
        self.description = description
        self.product_format = product_format
        self.product_format_description = product_format_description
        self.user = user
        self.id = id
        self.links = links
        self.language = language

    @classmethod
    def make_from_product(cls, product: "PresenterInputProductSchema", product_format: object) -> "PresenterInputProduct":
        """Make a PresenterInputProduct object from a Product object.

        Args:
            product (PresenterInputProductSchema): Product object.
            product_format: The format the product is rendered in (one of its product preset's).

        Returns:
            PresenterInputProduct: Object.
        """
        return PresenterInputProduct(
            product.title,
            product.description,
            product_format.title,
            product_format.description,
            product.user,
            product.id,
        )


class PresenterInputProductSchema(Schema):
    """Schema for "presenter input product".

    Args:
        Schema (Any): Base schema class.
    """

    class Meta:  # ty: ignore[incompatible-attribute-override]
        """Ignore fields this node does not know yet, so a newer core can add some."""

        unknown = EXCLUDE

    title = fields.Str()
    description = fields.Str()
    product_format = fields.Str()
    product_format_description = fields.Str()
    user = fields.Nested(UserSchemaBase, exclude=("password",))
    id = fields.Str()
    links = fields.List(fields.Str(), load_default=list, allow_none=True)
    language = fields.Str(load_default=None, allow_none=True)

    @pre_load
    def read_product_type(self, data: dict, **kwargs) -> dict:  # noqa: ANN003, ARG002
        """Take the format from the keys a core from before product formats sends.

        Presenter nodes are upgraded before core, so for a while they get those keys.

        Args:
            data (dict): JSON data.
            **kwargs: Additional arguments.

        Returns:
            dict: The data, with the format under its current keys.
        """
        legacy = {"product_format": "product_type", "product_format_description": "product_type_description"}
        return {**{key: data[old] for key, old in legacy.items() if old in data}, **data}

    @post_load
    def make(self, data: dict, **kwargs) -> PresenterInputProduct:  # noqa: ANN003, ARG002
        """Make a PresenterInputProduct object from JSON data.

        Args:
            data (dict): JSON data.
            **kwargs: Additional arguments.

        Returns:
            PresenterInputProduct: Object.
        """
        return PresenterInputProduct(**data)


class PresenterInput:
    """Class for "presenter input"."""

    def __init__(
        self,
        type: str,  # noqa: A002
        product: PresenterInputProductSchema,
        parameter_values: list | None = None,
        reports: list | None = None,
        report_types: list | None = None,
        product_format: object | None = None,
    ) -> None:
        """Initialize the "presenter input".

        Args:
            type (str): Which presenter to use (e.g. PDF presenter)
            product (PresenterInputProductSchema): Product consisting of report items.
            parameter_values (list, optional): Arguments for the presenter (e.g. template path). Defaults to None.
            reports (list, optional): Report items themselves. Defaults to None.
            report_types (list, optional): Description of the report item types used. Defaults to None.
            product_format (optional): When creating from objects, the format to render the product
                in - a product is rendered once per format of its product preset.
        """
        # Creating from JSON data.
        if parameter_values is not None:
            self.load(type, product, parameter_values, reports, report_types)
            return
        # Creating from OBJECTS
        self.type = type
        self.parameter_values = product_format.parameter_values
        self.reports = product.report_items
        report_types = {}
        for report in self.reports:
            report_types[report.report_item_type.id] = report.report_item_type
        self.report_types = list(report_types.values())
        self.product = PresenterInputProduct.make_from_product(product, product_format)

    def load(
        self,
        type: str,  # noqa: A002
        product: PresenterInputProductSchema,
        parameter_values: list,
        reports: list,
        report_types: list,
    ) -> None:
        """Load data from JSON.

        Args:
            type (str): Type
            product (PresenterInputProductSchema): Product
            parameter_values (list): The same arguments, parsed differently.
            reports (list): Reports
            report_types (list): Report types
        """
        self.type = type
        self.parameter_values = parameter_values
        self.param_key_values = {}
        for pv in parameter_values:
            self.param_key_values.update({pv.parameter.key: pv.value})
        self.reports = reports
        self.report_types = report_types
        self.product = product


class PresenterInputSchema(Schema):
    """Schema for "presenter input".

    Args:
        Schema (Any): Base schema class.
    """

    class Meta:  # ty: ignore[incompatible-attribute-override]
        """Ignore fields this node does not know yet, so a newer core can add some."""

        unknown = EXCLUDE

    type = fields.Str()
    parameter_values = fields.List(fields.Nested(ParameterValueSchema))
    reports = fields.List(fields.Nested(ReportItemSchema))
    report_types = fields.List(fields.Nested(ReportItemTypeSchema))
    product = fields.Nested(PresenterInputProductSchema)

    @post_load
    def make(self, data: dict, **kwargs) -> PresenterInput:  # noqa: ANN003, ARG002
        """Make a PresenterInput object from JSON data.

        Args:
            data (dict): JSON data.
            **kwargs: Additional arguments.

        Returns:
            PresenterInput: Object.
        """
        return PresenterInput(**data)


class PresenterOutput:
    """Class for "presenter output"."""

    def __init__(
        self,
        mime_type: str,
        data: str,
        message_body: str,
        message_title: str,
        att_file_name: str,
        message_body_mime_type: str = "text/plain",
        message_headers: list | None = None,
        error: str | None = None,
    ) -> None:
        """Initialize the "presenter output".

        Args:
            mime_type (str): MIME type of the output (the attachment, when there is one).
            data (str): The data itself.
            message_body (str): Body of the message.
            message_title (str): Title of the message.
            att_file_name (str): Attached file name.
            message_body_mime_type (str): MIME type of the message body itself. Defaults to "text/plain".
            message_headers (list | None): Custom mail headers as {name, value} pairs, already
                sanitized by the presenter. Empty when no headers template is configured.
            error (str | None): Why the render failed; None when it did not. The output of a failed
                render carries the error as readable text (for a preview), and must not be published.
        """
        self.mime_type = mime_type
        self.data = data
        self.message_body = message_body
        self.message_title = message_title
        self.att_file_name = att_file_name
        self.message_body_mime_type = message_body_mime_type
        self.message_headers = message_headers or []
        self.error = error


class PresenterOutputSchema(Schema):
    """Schema for "presenter output".

    The presenters node only dumps with it, and core reads the answer as plain JSON, so a field
    added here reaches a core that does not know it yet without breaking it.

    Args:
        Schema (Any): Base schema class.
    """

    mime_type = fields.Str()
    data = fields.Str()
    message_body = fields.Str()
    message_title = fields.Str()
    att_file_name = fields.Str()
    message_body_mime_type = fields.Str(allow_none=True)
    message_headers = fields.List(fields.Nested(MessageHeaderSchema), allow_none=True)
    # Set when the render failed (absent or null otherwise): the output is then the error's text, not the product.
    error = fields.Str(allow_none=True)

    @post_load
    def make(self, data: dict, **kwargs) -> PresenterOutput:  # noqa: ANN003, ARG002
        """Make a PresenterOutput object from JSON data.

        Args:
            data (dict): JSON data.
            **kwargs: Additional arguments.

        Returns:
            PresenterOutput: Object.
        """
        return PresenterOutput(**data)
