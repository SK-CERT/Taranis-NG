"""Base presenter.

Returns:
    _description_

"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import types
from base64 import b64encode
from pathlib import Path
from pprint import pformat
from typing import TYPE_CHECKING, Any, ClassVar

import jinja2
from cvss import CVSS2, CVSS3, CVSS4
from jinja2.sandbox import SandboxedEnvironment
from shared.common import TZ
from shared.log_manager import logger
from shared.schema.attribute import AttributeType
from shared.schema.presenter import PresenterSchema
from weasyprint import HTML

from . import jinja_filters
from .rich_text import rich_text

if TYPE_CHECKING:
    from collections.abc import Callable

    from shared.schema.attribute import Attribute
    from shared.schema.report_item import ReportItemAttribute
    from shared.schema.report_item_type import AttributeGroupItem


class BasePresenter:
    """Base presenter class."""

    presenter_type = "BASE_PRESENTER"
    name = "Base Presenter"
    description = "Base abstract type for all presenters"

    parameters: ClassVar[list] = []
    JINJA_TEMPLATES_ROOT = os.getenv("JINJA_TEMPLATES_ROOT", "/app/templates")

    @property
    def type(self) -> str:
        """Alias for ``presenter_type``.

        ``PresenterSchema`` serializes a field named ``type``, but each concrete
        presenter declares its kind as the class attribute ``presenter_type``.
        Without this alias Marshmallow's ``dump`` omits ``type`` from the output,
        which in turn makes core's ``Presenter(**data)`` fail with
        ``__init__() missing 1 required positional argument: 'type'`` when a
        presenters node is created.
        """
        return self.presenter_type

    @staticmethod
    def json_default(value: object) -> dict:
        """Serialize a value to JSON.

        Args:
            value: value to serialize

        Returns:
            dict: serialized value

        """
        if isinstance(value, dt.date):
            return {"year": value.year, "month": value.month, "day": value.day}
        if isinstance(value, types.MappingProxyType):
            return dict(value)
        return value.__dict__

    @staticmethod
    def to_template_data(value: object) -> Any:  # noqa: ANN401 - template data: whatever shape the input has
        """Convert presenter objects to plain template data without a JSON round trip."""
        if isinstance(value, str):
            return value  # a RichText keeps both of its forms
        if isinstance(value, dt.date):
            return {"year": value.year, "month": value.month, "day": value.day}
        if isinstance(value, types.MappingProxyType):
            value = dict(value)
        if isinstance(value, dict):
            return {key: BasePresenter.to_template_data(item) for key, item in value.items()}
        if isinstance(value, (list, tuple, set)):
            return [BasePresenter.to_template_data(item) for item in value]
        if hasattr(value, "__dict__"):
            return BasePresenter.to_template_data(vars(value))
        return value

    class AttributesObject:
        """Helper class: object holding all attributes of a report item."""

        def to_json(self) -> str:
            """Serialize the object to JSON.

            Returns:
                json.dumps(self): serialized object

            """
            return json.dumps(self, default=BasePresenter.json_default, sort_keys=True, indent=4)

    class ReportItemObject:
        """Helper class: object holding all data about a report item."""

        def to_json(self) -> str:
            """Serialize the object to JSON.

            Returns:
                json.dumps(self): serialized object

            """
            return json.dumps(self, default=BasePresenter.json_default, sort_keys=True, indent=4)

        def __init__(self, report_item: Any, report_types: dict[int, Any], attribute_map: dict[int, Any]) -> None:  # noqa: ANN401 - duck-typed
            """Initialize the object.

            Parameters
            Args:
                report_item: report item to initialize the object with
                report_types: report types
                attribute_map: attribute map

            """
            # report item itself
            self.name = report_item.title
            self.name_prefix = report_item.title_prefix
            self.uuid = report_item.uuid
            self.created = report_item.created
            self.last_updated = report_item.last_updated

            # info about the report type
            type_id = report_item.report_item_type_id
            report_type = report_types[type_id]

            self.type = report_type.title
            self.type_description = report_type.description
            # In the language rendered. `type` and the `attrs` keys stay as written: templates
            # compare and look them up.
            self.type_label = getattr(report_type, "label", None) or report_type.title
            self.type_description_label = getattr(report_type, "description_label", None) or report_type.description

            # embedded news items
            self.news_items = []
            for news_item_aggregate in report_item.news_item_aggregates:
                for news_item in news_item_aggregate["news_items"]:
                    self.news_items.append(news_item["news_item_data"])

            self.attrs = BasePresenter.AttributesObject()
            # The same keys with choice constants in the language rendered (`attrs` keeps the raw
            # constants templates compare), and each key's label in that language.
            self.attrs_display = BasePresenter.AttributesObject()
            self.labels = {}

            attribute_group_items = {}
            attribute_groups = {}

            for attribute in report_item.attributes:
                attribute_group_item_id = attribute.attribute_group_item_id
                attribute_group_items.setdefault(attribute_group_item_id, []).append(attribute)

                attr_type = attribute_map[attribute_group_item_id]
                attr_key = attr_type.title.lower().replace(" ", "_")

                attribute_groups.setdefault(attr_key, set()).add(attribute_group_item_id)

            for (
                attribute_group_item_id,
                attribute_group_item,
            ) in attribute_group_items.items():
                attr_type = attribute_map[attribute_group_item_id]
                attr_key = attr_type.title.lower().replace(" ", "_")
                # Not every caller supplies the attribute definition, so reach for it defensively:
                # without the definition the group item still describes its values through
                # max_occurrence below.
                attr_definition = getattr(attr_type, "attribute", None)

                self.labels[attr_key] = getattr(attr_type, "label", None) or attr_type.title
                value_to_add = self._attribute_value(attr_key, attr_type, attr_definition, attribute_group_item, "value")
                display_to_add = self._attribute_value(attr_key, attr_type, attr_definition, attribute_group_item, "display")

                how_many_with_the_same_name = len(attribute_groups[attr_key])
                for target, value in ((self.attrs, value_to_add), (self.attrs_display, display_to_add)):
                    if how_many_with_the_same_name == 1:
                        setattr(target, attr_key, value)
                    else:
                        if not hasattr(target, attr_key):
                            setattr(target, attr_key, [])
                        getattr(target, attr_key).append(value)

        @staticmethod
        def _attribute_value(
            attr_key: str,
            attr_type: AttributeGroupItem,
            attr_definition: Attribute | None,
            attribute_group_item: list[ReportItemAttribute],
            kind: str,
        ) -> object:
            """The template value of one attribute's values: raw (`value`) or as displayed (`display`).

            A choice constant's display text is its `value_label` (core sets it in the language
            rendered); every other value is the same either way.
            """

            def text(attribute: ReportItemAttribute) -> str | None:
                if kind == "display" and getattr(attribute, "value_label", None) is not None:
                    return attribute.value_label
                return attribute.value

            if attr_key.startswith("cwe"):
                return {attribute.value: attribute.value_description for attribute in attribute_group_item}
            if getattr(attr_definition, "type", None) == AttributeType.RICH_TEXT:
                # Stored as the editor's HTML: sanitized, then the formatting in HTML output and
                # plain text in any other (see presenters.rich_text).
                values = [rich_text(text(attribute)) for attribute in attribute_group_item]
                return values[0] if attr_type.max_occurrence == 1 and values else values
            if getattr(attr_definition, "type", None) == AttributeType.MULTI_CHOICE:
                # A multiple choice field keeps its ticked values newline-joined in one value,
                # so templates get the list regardless of how max_occurrence is configured.
                return [selected for attribute in attribute_group_item for selected in (text(attribute) or "").split("\n") if selected]
            if attr_type.max_occurrence == 1 and attribute_group_item:
                return text(attribute_group_item[0])
            return [text(attribute) for attribute in attribute_group_item]

    class InputDataObject:
        """Object holding all that we received from the CORE."""

        def to_json(self) -> str:
            """Serialize the object to JSON.

            Returns:
                json.dumps(self): serialized object

            """
            return json.dumps(self, default=BasePresenter.json_default, sort_keys=True, indent=4)

        def get_max_tlp(self, reports: list) -> str:
            """Get the highest TLP value from a list of reports.

            Parameters
            Args:
                reports (list): list of reports

            Returns:
                max_tlp: Highest TLP value from the list of reports

            """
            color_values = {
                "WHITE": 0,
                "CLEAR": 1,
                "GREEN": 2,
                "AMBER": 3,
                "AMBER+STRICT": 4,
                "RED": 5,
            }
            colors = [report.attrs.tlp for report in reports if hasattr(report.attrs, "tlp")]
            return max(colors, key=lambda color: color_values.get(color, 1)) if colors else "CLEAR"

        def get_max_cvss(self, reports: list) -> float | None:
            """Get the highest CVSS value from a list of reports.

            Parameters
            Args:
                reports (list): list of reports

            Returns:
                max_cvss: Highest CVSS value from the list of reports

            """
            max_cvss = None
            for report in reports:
                if hasattr(report.attrs, "cvss"):
                    report_cvss = report.attrs.cvss.get("baseScore")
                    if report_cvss is not None and (max_cvss is None or report_cvss > max_cvss):
                        max_cvss = report_cvss
            return max_cvss

        def calculate_cvss(self, cvss_vector: str) -> dict:
            """Calculate the CVSS score from the CVSS vector.

            Parameters
            Args:
                cvss_vector (str): The CVSS vector to calculate the score from or base score value.

            Returns:
                dict: The standardized CVSS JSON.

            """
            cvss_critical_threshold = 9
            cvss_high_threshold = 7
            cvss_medium_threshold = 4
            cvss_low_threshold = 0.1
            cvss_dict = {"baseScore": 0, "baseSeverity": "NONE"}
            try:
                if cvss_vector.startswith("CVSS:3."):
                    c = CVSS3(cvss_vector)
                    cvss_dict = c.as_json()
                elif cvss_vector.startswith("CVSS:4.0/"):
                    c = CVSS4(cvss_vector)
                    cvss_dict = c.as_json()
                else:
                    c = CVSS2(cvss_vector)
                    cvss_dict = c.as_json()
            except Exception:
                try:
                    if cvss_vector:
                        num = float(cvss_vector)
                        # based on CVSS 3.1
                        if num >= cvss_critical_threshold:
                            desc = "CRITICAL"
                        elif num >= cvss_high_threshold:
                            desc = "HIGH"
                        elif num >= cvss_medium_threshold:
                            desc = "MEDIUM"
                        elif num >= cvss_low_threshold:
                            desc = "LOW"
                        else:
                            desc = "NONE"
                        cvss_dict = {"baseScore": num, "baseSeverity": desc}
                except ValueError:
                    logger.error(f"CVSS parsing failed: '{cvss_vector}' is not a valid vector or number.")

            return cvss_dict

        def __init__(self, presenter_input: Any) -> None:  # noqa: ANN401 - a PresenterInput, or core's product objects
            """Initialize the object.

            Parameters
            Args:
                presenter_input: input data

            """
            self.product = presenter_input.product
            self.product.date = dt.datetime.now(TZ)

            report_types = self._build_report_types(presenter_input.report_types)
            attribute_map = self._build_attribute_map(presenter_input.report_types)

            self.report_items = [BasePresenter.ReportItemObject(report, report_types, attribute_map) for report in presenter_input.reports]
            # Core renders the link citations before it sends the input: the texts already cite
            # "[n]", where n is the position in this merged list of the product's sources.
            if getattr(self.product, "links", None) is None:
                self.product.links = []

            vul_report_count = self._process_vul_reports(self.report_items)

            if vul_report_count > 0:
                self.product.max_tlp = self.get_max_tlp(self.report_items)
                self.product.max_cvss = self.get_max_cvss(self.report_items)

        def _build_report_types(self, report_types_input: list) -> dict:
            """Build report types dictionary."""
            return {rt.id: rt for rt in report_types_input}

        def _build_attribute_map(self, report_types_input: list) -> dict:
            """Build attribute map dictionary."""
            attribute_map = {}
            for report_type in report_types_input:
                for attribute_group in report_type.attribute_groups:
                    for attribute_group_item in attribute_group.attribute_group_items:
                        attribute_map[attribute_group_item.id] = attribute_group_item
            return attribute_map

        def _process_vul_reports(self, report_items: list) -> int:
            """Calculate the CVSS of vulnerability reports and return how many there are."""
            vul_report_count = 0
            for report in report_items:
                if not report.type.startswith("Vulnerability Report"):
                    continue
                vul_report_count += 1
                self._update_cvss(report)
            return vul_report_count

        def _update_cvss(self, report: Any) -> None:  # noqa: ANN401 - a ReportItemObject; its attributes are set dynamically
            """Update CVSS value."""
            if hasattr(report.attrs, "cvss"):
                report.attrs.cvss = self.calculate_cvss(report.attrs.cvss)
                report.attrs_display.cvss = report.attrs.cvss

    def get_info(self) -> dict:
        """Get info about the presenter.

        Returns:
            info_schema.dump(self): info about the presenter

        """
        info_schema = PresenterSchema()
        return info_schema.dump(self)

    def print_exception(self, error: Exception) -> None:
        """Print exception.

        Args:
            error: exception to print

        """
        # FIX: this should probably use regular logger
        logger.exception(f"[{self.name}] {error}")

    @staticmethod
    def error_message(error: Exception) -> str:
        """What a failed render puts into the ``error`` field of its output.

        The output of a failed render still carries the error as readable text, so that a preview
        shows the template's author what went wrong. ``error`` tells core that this text is not the
        product: it is previewed, but never handed to a publisher.

        Args:
            error: The exception that ended the render.

        Returns:
            Its message; the name of its class when it has none, so that the field is never empty.
        """
        return str(error) or type(error).__name__

    @staticmethod
    def generate_input_data(presenter_input: dict) -> dict:
        """Generate input data for the presenter.

        Args:
            presenter_input: input data

        Returns:
            data_obj: input data object

        """
        data = BasePresenter.InputDataObject(presenter_input)
        template_data = BasePresenter.to_template_data(data)
        logger.debug(f"=== TEMPLATING FROM THE FOLLOWING INPUT ===\n{pformat(template_data, width=150, sort_dicts=False)}")
        return template_data

    @staticmethod
    def load_filters(env: jinja2.Environment) -> None:
        """Load custom filters into the Jinja2 environment.

        Args:
            env (jinja2.Environment): The Jinja2 environment to load filters into.

        """
        env.filters["strfdate"] = jinja_filters.filter_strfdate
        env.filters["regex_replace"] = jinja_filters.filter_regex_replace
        env.filters["truncate_on_symbol"] = jinja_filters.filter_truncate_on_symbol
        env.filters["tlp_color"] = jinja_filters.filter_tlp_color
        env.filters["collect_attrs"] = jinja_filters.filter_collect_attrs
        env.filters["header_value"] = jinja_filters.filter_header_value
        env.filters["safe_url"] = jinja_filters.filter_safe_url
        env.filters["doughnut_svg"] = jinja_filters.doughnut_svg

    @classmethod
    def resolve_template_path(cls, template_path: str) -> tuple[str, str]:
        """Safely resolve the template path, ensuring it's within the allowed templates directory.

        Args:
            template_path (str): The user-supplied template path.
            templates_root (str): The root directory for templates (relative or absolute).

        Returns:
            (head, tail): Tuple of directory and filename for Jinja2 loading.

        Raises:
            ValueError: If the template path is outside the allowed directory.
        """
        templates_root_abs = Path(cls.JINJA_TEMPLATES_ROOT).resolve()
        template_abs = Path(template_path).resolve()
        if templates_root_abs not in template_abs.parents:
            msg = f"Template path '{template_path}' is outside the allowed templates directory '{cls.JINJA_TEMPLATES_ROOT}'"
            raise ValueError(msg)
        return str(template_abs.parent), template_abs.name

    @classmethod
    def render_jinja(
        cls,
        input_data: dict,
        template_path: str | None,
        template_string: str | None = None,
        escape_html: bool = False,
        is_pdf: bool = False,
        finalize: Callable[[object], object] | None = None,
    ) -> str:
        """Render a Jinja2 template and return base64-encoded bytes.

        Args:
            input_data: data object for templating.
            template_path: Path to a template file or None.
            template_string: Template source string to use instead of a file.
            escape_html: Enable Jinja2 autoescaping for HTML output.
            is_pdf: If True, render output to PDF and return PDF bytes.
            finalize: Jinja's ``finalize``: applied to every value a template prints.

        Returns:
            Base64-encoded UTF-8 string of rendered bytes.

        Raises:
            ValueError: If a template path is outside allowed templates root.
        """
        if template_string:
            env = SandboxedEnvironment(autoescape=False, finalize=finalize)  # safe for plaintext
            cls.load_filters(env)
            template = env.from_string(template_string)
        else:
            head, tail = cls.resolve_template_path(template_path)
            env = SandboxedEnvironment(loader=jinja2.FileSystemLoader(head), autoescape=escape_html, finalize=finalize)
            cls.load_filters(env)
            template = env.get_template(tail)

        if is_pdf:
            output_text = template.render(data=input_data)
            pdf_buffer = io.BytesIO()
            # Restrict resource loading to the template directory
            HTML(string=output_text, base_url=head).write_pdf(target=pdf_buffer)
            pdf_buffer.seek(0)
            byte_content = pdf_buffer.read()
        else:
            byte_content = template.render(data=input_data).encode()

        base64_bytes = b64encode(byte_content)
        return base64_bytes.decode("UTF-8")
