"""Publisher for publishing by email."""

import binascii
import mimetypes
import re
from base64 import b64decode
from datetime import datetime
from http import HTTPStatus
from pathlib import Path

from envelope import Envelope
from managers.key_files import unreadable_key_error
from shared.common import TZ
from shared.config_publisher import ConfigPublisher
from shared.log_manager import logger

from shared import mail_headers

from .base_publisher import BasePublisher

# One address as a notification names it: no blanks, no control characters, nothing that would
# make it two addresses or a header of its own.
_RECIPIENT = re.compile(r"[^\s\x00-\x1f\x7f@<>,;:\"\\]+@[^\s\x00-\x1f\x7f@<>,;:\"\\]+")


def notification_recipients(recipients: object) -> list[str] | None:
    """The addresses a message is sent to instead of the channel's own recipient.

    A product goes to the recipient its channel is configured with, and core names none. A
    notification is for the recipients of a notification template (the people of an asset
    group), which core sends along: they were never read, so every notification went to the
    channel's recipient.

    Args:
        recipients (object): ``PublisherInput.recipients``.

    Returns:
        list[str] | None: The usable addresses, each once; None when none were named.
    """
    if not isinstance(recipients, list) or not recipients:
        return None
    named = [recipient.strip() for recipient in recipients if isinstance(recipient, str)]
    return list(dict.fromkeys(recipient for recipient in named if _RECIPIENT.fullmatch(recipient)))


def decode_message_text(value: str) -> str:
    r"""Return a presenter's base64 title or body, or a notification template's text unchanged.

    The two callers encode differently. A product publish goes through a presenter, and
    ``BasePresenter.render_jinja`` base64-encodes every render. An asset notification has no
    presenter: core hands over the ``notification_template`` columns verbatim, and decoding
    those raised ``binascii.Error`` out of ``publish()`` as an unexplained 500.

    ``validate=True`` rejects the spaces and punctuation of ordinary prose, and the UTF-8 check
    rejects a short word that happens to be valid base64 ("Test" decodes to b'M\xeb-'). A plain
    title that survives both - a lone base64-looking word such as "dGVzdA==" - is genuinely
    ambiguous and is read as base64.

    Args:
        value (str): The title or body as it arrived from core.

    Returns:
        str: The decoded text, or the original when it was never base64.
    """
    try:
        return b64decode(value, validate=True).decode("UTF-8")
    except (binascii.Error, UnicodeDecodeError):
        return value


SMTP_SECURITY_MODES = ("auto", "starttls", "tls", "none")
SMTPS_PORT = 465
SUBMISSION_PORT = 587


def smtp_security(mode: str | None, port: object, *, authenticates: bool) -> str | bool:
    """Decide how the SMTP session is protected, as envelope's ``security`` setting.

    envelope's own default is STARTTLS on 587, TLS on 465 and *nothing* on any other port -
    with the login still sent - so a channel on port 25 or 2525 that has a username handed its
    password over the network in the clear. ``auto`` keeps envelope's choices but never sends
    credentials unencrypted: with a username, any other port gets STARTTLS too, and a server
    that does not offer it fails the publish. Only an unauthenticated relay stays plain.

    Args:
        mode (str | None): The channel's SMTP_SECURITY; empty or missing is ``auto``.
        port (object): The channel's SMTP_SERVER_PORT.
        authenticates (bool): Whether the channel logs in (has a username).

    Returns:
        str | bool: ``"tls"``, ``"starttls"``, or False for a plain session.

    Raises:
        ValueError: For a mode that is not one of SMTP_SECURITY_MODES.
    """
    mode = (mode or "auto").strip().lower()
    if mode not in SMTP_SECURITY_MODES:
        msg = f"SMTP_SECURITY must be one of {', '.join(SMTP_SECURITY_MODES)}, not '{mode}'"
        raise ValueError(msg)
    if mode == "none":
        return False
    if mode != "auto":
        return mode
    try:
        port_number = int(port)
    except (TypeError, ValueError):
        port_number = 0
    if port_number == SMTPS_PORT:
        return "tls"
    if port_number == SUBMISSION_PORT or authenticates:
        return "starttls"
    return False


class EMAILPublisher(BasePublisher):
    """This class represents a publisher that sends emails using SMTP server.

    Attributes:
        publisher_type (str): The type of the publisher.
        name (str): The name of the publisher.
        description (str): The description of the publisher.
        parameters (list): The list of parameters required for email publishing.

    Methods:
        publish(publisher_input): Publishes an email using the provided publisher input.
    """

    publisher_type = "EMAIL_PUBLISHER"
    config = ConfigPublisher().get_config_by_type(publisher_type)
    name = config.name
    description = config.description
    parameters = config.parameters

    def _refused(self, reason: str) -> tuple[dict, HTTPStatus]:
        """Log why a message is not sent and answer with it.

        Args:
            reason (str): What is wrong with the request.

        Returns:
            tuple[dict, HTTPStatus]: The error and 400.
        """
        self.logger.error(reason)
        return {"error": reason}, HTTPStatus.BAD_REQUEST

    def publish(self, publisher_input: dict) -> tuple[dict, HTTPStatus]:
        """Publish an email using the provided publisher input.

        Parameters:
            publisher_input (PublisherInput): The input containing the parameters for the email publisher.

        Raises:
            Exception: If an error occurs while sending the email.
        """
        self.logger = logger
        self.logger.log_prefix = f"{self.name} '{publisher_input.name}'"
        smtp_server = publisher_input.param_key_values["SMTP_SERVER"]
        smtp_server_port = publisher_input.param_key_values["SMTP_SERVER_PORT"]
        user = publisher_input.param_key_values["EMAIL_USERNAME"]
        password = publisher_input.param_key_values["EMAIL_PASSWORD"]
        sender = publisher_input.param_key_values["EMAIL_SENDER"]
        named_recipients = notification_recipients(publisher_input.recipients)
        if named_recipients is not None and not named_recipients:
            # Never the channel's recipient instead: the message is not meant for them.
            return self._refused("None of the recipients named for this message is a usable e-mail address")
        recipients = named_recipients or publisher_input.param_key_values["EMAIL_RECIPIENT"]
        subject = publisher_input.param_key_values["EMAIL_SUBJECT"]
        message = publisher_input.param_key_values["EMAIL_MESSAGE"]
        sign = publisher_input.param_key_values["EMAIL_SIGN"]
        sign_password = publisher_input.param_key_values["EMAIL_SIGN_PASSWORD"]
        encrypt = publisher_input.param_key_values["EMAIL_ENCRYPT"]

        try:
            security = smtp_security(publisher_input.param_key_values.get("SMTP_SECURITY"), smtp_server_port, authenticates=bool(user))
        except ValueError as error:
            self.logger.exception(f"Error: {error}")
            return {"error": str(error)}, HTTPStatus.BAD_REQUEST
        if security is False and user:
            self.logger.warning("SMTP_SECURITY is 'none': the SMTP credentials and the message go over the network unencrypted")
        smtp = {"host": smtp_server, "port": smtp_server_port, "user": user, "password": password, "security": security}

        def _read_key(key_path: str, description: str) -> str:
            """Read the signing or encryption key the channel points at.

            Args:
                key_path (str): The configured path to the key file.
                description (str): What the file is, for the error message.

            Returns:
                str: The key material.

            Raises:
                OSError: The key file cannot be read.
            """
            try:
                return Path(key_path).read_text()
            except OSError as error:
                raise unreadable_key_error(key_path, description, error) from error

        envelope = Envelope()

        # if attachment data available from presenter
        if publisher_input.mime_type and publisher_input.data:
            attachment_mimetype = publisher_input.mime_type
            attachment_extension = mimetypes.guess_extension(attachment_mimetype)
            attachment_data = publisher_input.data[:]
            file_name = ""
            if publisher_input.att_file_name:
                # It goes into the Content-Disposition header: one line, like the subject below.
                file_name = mail_headers.scrub_header_text(b64decode(publisher_input.att_file_name).decode("UTF-8"))
            if file_name == "":
                now = datetime.now(TZ).strftime("%Y%m%d%H%M%S")
                file_name = f"file_{now}"
            file_name = f"{file_name}{attachment_extension}"
            attachment_list = [
                (
                    b64decode(attachment_data),
                    attachment_mimetype,
                    file_name,
                    False,
                ),
            ]
            # it is possible to attach multiple files
            envelope.attach(attachment_list)

        # when title available from presenter (or from a notification template, unencoded)
        if publisher_input.message_title:
            subject = decode_message_text(publisher_input.message_title)
        # when body available from presenter (or from a notification template, unencoded)
        if publisher_input.message_body:
            message = decode_message_text(publisher_input.message_body)

        if not message:
            envelope.message(" ")
        else:
            envelope.message(message)

        body_mime = publisher_input.message_body_mime_type or "text/plain"
        envelope.mime("html" if body_mime == "text/html" else "plain")
        # The subject is one header line. A title can hold line breaks - a template printing a
        # Rich Text value of several paragraphs, a pasted U+2028 - and the standard library
        # refuses the whole message over one, so they and other control characters become spaces.
        envelope.subject(mail_headers.scrub_header_text(subject) or " ")
        envelope.from_(sender)
        envelope.to(recipients)

        # The presenter already sanitized these, but it is a separate node reached over the
        # network, so re-check rather than trust the wire: envelope.header() reroutes `bcc`
        # (and `to`/`cc`) into the real SMTP recipient list, so an unchecked header could add
        # a recipient. Note these headers sit outside any S/MIME or PGP signature.
        # envelope.header() only catches TypeError, and the try below starts after this point,
        # so guard here too - a decorative header must never cost the send.
        try:
            for custom_header in mail_headers.sanitize_headers(publisher_input.message_headers or []):
                envelope.header(custom_header["name"], custom_header["value"])
        except Exception as error:
            self.logger.warning(f"Custom headers skipped: {error}")

        try:
            if sign == "auto":
                envelope.signature(key=sign)
            elif sign:
                self.logger.info(f"Signing email with file {sign}")
                envelope.signature(key=_read_key(sign, "email signing key"), passphrase=sign_password)
            if encrypt == "auto":
                envelope.encryption(key=encrypt)
            elif encrypt:
                self.logger.info(f"Encrypting email with file {encrypt}")
                envelope.encryption(key=_read_key(encrypt, "email encryption key"))
        except OSError as error:
            self.logger.exception(f"Error: {error}")
            return {"error": str(error)}, HTTPStatus.INTERNAL_SERVER_ERROR

        try:
            # Composing the message raises for what the standard library refuses in it: here
            # that is reported like any other failed publish instead of escaping publish().
            email_string = str(envelope)
            max_length = 3000
            if len(email_string) > max_length:
                email_string = f"{email_string[:max_length]}\n..."
            self.logger.debug(f"=== COMPOSED FOLLOWING EMAIL ===\n{email_string}")

            envelope.smtp(smtp)
            sent = envelope.send()
            success = bool(sent)
            if success:
                msg = "Email sent successfully"
                status = HTTPStatus.OK
                self.logger.info(msg)
            else:
                msg = "Email sending failed, see publisher logs"
                status = HTTPStatus.INTERNAL_SERVER_ERROR
                self.logger.critical(msg)

            type_msg = "message" if status == HTTPStatus.OK else "error"

        except Exception as error:
            self.logger.exception(f"Error: {error}")
            return {"error": str(error)}, HTTPStatus.INTERNAL_SERVER_ERROR

        else:
            return {type_msg: msg}, status

        finally:
            try:
                # Instance form, not Envelope.smtp_quit(): the class form calls
                # SMTPHandler.quit_all() and closes every cached connection, not just
                # this one. Since envelope 2.4.2 this also drops the connection from the
                # class-level cache, so the next publish opens a fresh one.
                envelope.smtp_quit()
            except Exception:
                self.logger.exception("Failed to close SMTP connection")
