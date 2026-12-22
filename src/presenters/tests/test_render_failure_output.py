"""A render that failed says so in its output: the ``error`` field.

A presenter answers a failed render with the error as plain text ("TEMPLATING ERROR ..."), so
that a preview shows the template's author what went wrong. Nothing told that text from a
product, and core published it: mailed it, uploaded it, posted it. Every presenter now also
names the error in ``error``, which core takes as "do not publish"; a render that worked has no
such field.
"""

from __future__ import annotations

import types
from base64 import b64decode
from http import HTTPStatus
from typing import TYPE_CHECKING

import pytest
from managers import presenters_manager
from presenters.base_presenter import BasePresenter
from presenters.html_presenter import HTMLPresenter
from presenters.json_presenter import JSONPresenter
from presenters.message_presenter import MESSAGEPresenter
from presenters.misp_presenter import MISPPresenter
from presenters.pdf_presenter import PDFPresenter
from presenters.text_presenter import TEXTPresenter

if TYPE_CHECKING:
    from pathlib import Path

BROKEN = "{% import 'no_such_file' as missing %}"
DATA = {"product": {"title": "Weekly"}, "report_items": []}


@pytest.fixture
def templates(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A templates folder with one template that cannot render and two that can; the input data is fixed."""
    root = tmp_path / "templates"
    root.mkdir()
    (root / "broken.txt").write_text(BROKEN)
    (root / "title.txt").write_text("{{ data.product.title }}")
    (root / "body.txt").write_text("About {{ data.product.title }}.")
    monkeypatch.setattr(BasePresenter, "JINJA_TEMPLATES_ROOT", str(root))
    monkeypatch.setattr(BasePresenter, "generate_input_data", staticmethod(lambda _input: {"data": DATA} | DATA))
    return root


def _input(**parameters: str) -> types.SimpleNamespace:
    return types.SimpleNamespace(param_key_values=dict(parameters))


def _text(output: dict) -> str:
    return b64decode(output["data"]).decode("UTF-8")


@pytest.mark.parametrize(
    ("presenter", "parameter"),
    [
        (HTMLPresenter, "HTML_TEMPLATE_PATH"),
        (PDFPresenter, "PDF_TEMPLATE_PATH"),
        (TEXTPresenter, "TEXT_TEMPLATE_PATH"),
        (MISPPresenter, "MISP_TEMPLATE_PATH"),
    ],
)
def test_a_failed_render_names_its_error_and_keeps_the_readable_text(templates: Path, presenter: type, parameter: str) -> None:
    output = presenter().generate(_input(**{parameter: str(templates / "broken.txt"), "PDF_FILE_NAME": ""}))

    # What tells core that it is no product: the error.
    assert output["error"].startswith("'no_such_file' not found")
    # And the text a preview shows, as before.
    assert output["mime_type"] == "text/plain"
    assert _text(output) == f"TEMPLATING ERROR\n{output['error']}"
    assert set(output) == {"mime_type", "data", "error"}


@pytest.mark.parametrize(
    ("presenter", "parameter", "mime_type"),
    [
        (HTMLPresenter, "HTML_TEMPLATE_PATH", "text/html"),
        (TEXTPresenter, "TEXT_TEMPLATE_PATH", "text/plain"),
        (MISPPresenter, "MISP_TEMPLATE_PATH", "application/json"),
    ],
)
def test_a_render_that_worked_has_no_error(templates: Path, presenter: type, parameter: str, mime_type: str) -> None:
    output = presenter().generate(_input(**{parameter: str(templates / "body.txt")}))

    assert output == {"mime_type": mime_type, "data": output["data"]}
    assert _text(output) == "About Weekly."


def test_a_template_outside_the_templates_folder_is_a_failed_render(templates: Path) -> None:
    output = HTMLPresenter().generate(_input(HTML_TEMPLATE_PATH=str(templates.parent / "elsewhere.html")))

    assert "outside the allowed templates directory" in output["error"]
    assert _text(output).startswith("TEMPLATING ERROR\n")


def test_an_error_without_a_message_is_named_by_its_class() -> None:
    assert BasePresenter.error_message(RuntimeError()) == "RuntimeError"
    assert BasePresenter.error_message(KeyError("HTML_TEMPLATE_PATH")) == "'HTML_TEMPLATE_PATH'"


@pytest.mark.usefixtures("templates")
def test_a_parameter_the_presenter_lacks_is_a_failed_render() -> None:
    output = TEXTPresenter().generate(_input())

    assert output["error"] == "'TEXT_TEMPLATE_PATH'"


def test_the_json_presenter_names_its_error_too(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(_input: object) -> dict:
        message = "no reports"
        raise ValueError(message)

    monkeypatch.setattr(BasePresenter, "generate_input_data", staticmethod(fail))

    output = JSONPresenter().generate(_input(JSON_INDENT="2"))

    assert (output["mime_type"], _text(output), output["error"]) == ("text/plain", "ERROR\nno reports", "no reports")


def test_a_failed_message_names_the_template_in_its_error(templates: Path) -> None:
    output = MESSAGEPresenter().generate(
        _input(TITLE_TEMPLATE_PATH=str(templates / "title.txt"), BODY_TEMPLATE_PATH=str(templates / "broken.txt")),
    )

    body = f"body template '{templates / 'broken.txt'}'"
    assert output["error"].startswith(f"{body}: 'no_such_file' not found")
    assert _text(output) == f"TEMPLATING ERROR in {body}\n{output['error'].removeprefix(body + ': ')}"
    # Nothing of a message: there is none to send.
    assert "message_body" not in output


def test_a_message_whose_attachment_failed_is_a_failed_render(templates: Path) -> None:
    output = MESSAGEPresenter().generate(
        _input(
            TITLE_TEMPLATE_PATH=str(templates / "title.txt"),
            BODY_TEMPLATE_PATH=str(templates / "body.txt"),
            ATTACHMENT_TEMPLATE_PATH=str(templates / "broken.txt"),
        ),
    )

    # The title and the body rendered, and the attachment is the error's text, as before: a
    # mail was sent with that text attached.
    assert b64decode(output["message_body"]).decode("UTF-8") == "About Weekly."
    assert output["mime_type"] == "text/plain"
    assert _text(output).startswith("TEMPLATING ERROR\n'no_such_file' not found")
    assert output["error"].startswith(f"attachment template '{templates / 'broken.txt'}': 'no_such_file' not found")


def test_a_message_that_rendered_has_no_error(templates: Path) -> None:
    output = MESSAGEPresenter().generate(
        _input(TITLE_TEMPLATE_PATH=str(templates / "title.txt"), BODY_TEMPLATE_PATH=str(templates / "body.txt")),
    )

    assert "error" not in output
    assert b64decode(output["message_title"]).decode("UTF-8") == "Weekly"


# -- what the node answers core with -------------------------------------------------------------


@pytest.fixture
def node(monkeypatch: pytest.MonkeyPatch) -> None:
    """The node with its presenters registered; the input is taken as it comes, not parsed."""
    monkeypatch.setattr(presenters_manager, "presenters", {})
    presenters_manager.initialize()
    schema = types.SimpleNamespace(load=lambda presenter_input: presenter_input)
    monkeypatch.setattr(presenters_manager, "PresenterInputSchema", lambda: schema)


@pytest.mark.usefixtures("node")
def test_the_node_answers_a_failed_render_with_200_and_the_error(templates: Path) -> None:
    presenter_input = _input(HTML_TEMPLATE_PATH=str(templates / "broken.txt"))
    presenter_input.type = "HTML_PRESENTER"

    answer, status = presenters_manager.generate(presenter_input)

    # Still 200 with the text: core's preview shows it. `error` is what a publication goes by.
    assert status == HTTPStatus.OK
    assert answer == {"mime_type": "text/plain", "data": answer["data"], "error": answer["error"]}
    assert answer["error"].startswith("'no_such_file' not found")
    assert _text(answer) == f"TEMPLATING ERROR\n{answer['error']}"


@pytest.mark.usefixtures("node")
def test_the_node_answers_a_render_that_worked_without_the_field(templates: Path) -> None:
    presenter_input = _input(HTML_TEMPLATE_PATH=str(templates / "body.txt"))
    presenter_input.type = "HTML_PRESENTER"

    answer, status = presenters_manager.generate(presenter_input)

    assert status == HTTPStatus.OK
    assert answer == {"mime_type": "text/html", "data": answer["data"]}
