"""The presenter output carries an optional ``error``: set when the render failed.

The presenters node dumps its output with this schema, and a field the schema does not have is
dropped by the dump: without the field, the error a presenter names would never reach core.
"""

from shared.schema.presenter import PresenterOutput, PresenterOutputSchema

RENDERED = {"mime_type": "text/html", "data": "PHA+SGk8L3A+"}
FAILED = {"mime_type": "text/plain", "data": "VEVNUExBVElORyBFUlJPUgpib29t", "error": "boom"}


def test_a_failed_render_is_dumped_with_its_error() -> None:
    assert PresenterOutputSchema().dump(FAILED) == FAILED


def test_a_render_that_worked_is_dumped_without_the_field() -> None:
    # As before the field existed: a core that does not know it sees no difference.
    assert PresenterOutputSchema().dump(RENDERED) == RENDERED


def test_a_message_is_dumped_with_the_error_of_its_attachment() -> None:
    message = {
        "mime_type": "text/plain",
        "message_body_mime_type": "text/plain",
        "message_title": "V2Vla2x5",
        "message_body": "Qm9keQ==",
        "data": "VEVNUExBVElORyBFUlJPUgpib29t",
        "att_file_name": None,
        "message_headers": [],
        "error": "attachment template 'report.html': boom",
    }

    assert PresenterOutputSchema().dump(message) == message


def test_the_field_is_optional_when_an_output_is_loaded() -> None:
    whole = {"message_body": "", "message_title": "", "att_file_name": ""}

    rendered = PresenterOutputSchema().load({**RENDERED, **whole})
    failed = PresenterOutputSchema().load({**FAILED, **whole})
    nothing = PresenterOutputSchema().load({**RENDERED, **whole, "error": None})

    assert isinstance(rendered, PresenterOutput)
    assert (rendered.error, failed.error, nothing.error) == (None, "boom", None)
