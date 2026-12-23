"""Presenter outputing JSON file.

Returns:
    _type_: _description_
"""

import json
from base64 import b64encode

from shared.config_presenter import ConfigPresenter

from .base_presenter import BasePresenter
from .rich_text import as_html


class JSONPresenter(BasePresenter):
    """Class for JSON presenter.

    Arguments:
        BasePresenter -- Superclass

    Returns:
        _description_
    """

    presenter_type = "JSON_PRESENTER"
    config = ConfigPresenter().get_config_by_type(presenter_type)
    name = config.name
    description = config.description
    parameters = config.parameters

    def generate(self, presenter_input: dict) -> dict[str, str]:
        """Generate method.

        Args:
            presenter_input (_type_): _description_

        Returns:
            _type_: _description_
        """
        try:
            indent = int(presenter_input.param_key_values["JSON_INDENT"])
        except ValueError:
            indent = 4

        try:
            # A Rich Text value goes out as its sanitized HTML, as the stored value did.
            input_data = as_html(BasePresenter.generate_input_data(presenter_input))
            json_object = json.dumps(input_data, sort_keys=True, indent=indent)
            base64_bytes = b64encode(json_object.encode())
            data = base64_bytes.decode("UTF-8")
            return {"mime_type": "application/json", "data": data}

        except Exception as error:
            BasePresenter.print_exception(self, error)
            return {
                "mime_type": "text/plain",
                "data": b64encode(("ERROR\n" + str(error)).encode()).decode("UTF-8"),
                "error": BasePresenter.error_message(error),
            }
