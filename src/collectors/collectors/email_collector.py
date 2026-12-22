"""Module for email collector."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Iterator
    from email.message import EmailMessage
    from urllib.parse import ParseResult

import datetime as dt
import email.header
import email.utils
import hashlib
import imaplib
import poplib
import socket
import ssl
import uuid
from email import policy

from shared.common import TZ, ignore_exceptions, read_bool_parameter, read_int_parameter, text_to_simple_html
from shared.config_collector import ConfigCollector
from shared.schema.news_item import NewsItemAttribute, NewsItemData

from .base_collector import BaseCollector

# Seconds to wait for the mail server to connect and to answer each command. Without it, a
# server that stops answering held the source's run forever.
MAIL_SERVER_TIMEOUT = 60

# An attached email becomes a news item of its own, and so does an email attached to that one.
# Both limits count per email from the mailbox, so that a few kB of emails nested in each other
# cannot keep the node busy and one email cannot flood Assess. Past a limit the rest of the
# email is still collected.
MAX_ATTACHED_EMAIL_DEPTH = 10
MAX_ITEMS_PER_EMAIL = 100


class EmailCollector(BaseCollector):
    """Collector for gathering data from emails.

    Attributes:
        collector_type (str): Type of the collector.
        name (str): Name of the collector.
        description (str): Description of the collector.
        parameters (list): List of parameters required for the collector.

    Methods:
        collect(): Collect data from email source.
    """

    collector_type = "EMAIL_COLLECTOR"
    config = ConfigCollector().get_config_by_type(collector_type)
    name = config.name
    description = config.description
    parameters = config.parameters

    def __proxy_tunnel(self, parsed_proxy: ParseResult, email_server_hostname: str, email_server_port: str) -> None:
        self.source.logger.debug("Establishing proxy tunnel")
        server = f"{email_server_hostname.lower()}"
        port = email_server_port

        proxy = (f"{parsed_proxy.scheme}://{parsed_proxy.hostname}", parsed_proxy.port)
        con = f"CONNECT {server}:{port} HTTP/1.0\r\nConnection: close\r\n\r\n"

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(MAIL_SERVER_TIMEOUT)
            s.connect(proxy)
            s.send(str.encode(con))
            s.recv(4096)

    def __tls_context(self) -> ssl.SSLContext:
        """The TLS context for the connection to the mail server.

        Left to themselves, imaplib and poplib use an unverified context: no certificate check,
        no host name check. Anyone on the network path could then read the mailbox password and
        the mail, and slip in mail of their own, which becomes news items.

        Returns:
            (ssl.SSLContext): The system's trusted CAs and a host name check, unless the source
                ignores TLS errors.
        """
        context = ssl.create_default_context()
        if self.ignore_tls_errors:
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        return context

    def __report_untrusted_certificate(self, error: ssl.SSLCertVerificationError) -> None:
        """Tell why the mail server was refused, in the source's error message.

        Args:
            error (ssl.SSLCertVerificationError): The failed certificate check.
        """
        reason = getattr(error, "verify_message", None) or str(error)
        self.source.logger.error(
            f"The mail server's TLS certificate is not trusted ({reason}). "
            "Turn on 'Ignore TLS certificate errors' for this source only if that is expected",
        )

    @staticmethod
    def __fetched_email(answer: list[bytes | tuple[bytes, bytes] | None]) -> bytes | None:
        """Take the email out of the answer to an IMAP ``FETCH (RFC822)``.

        Args:
            answer: The items of the answer. The message is a (header, email) pair; plain bytes are
                other lines the server sent, such as a change of flags, and may come before it.

        Returns:
            (bytes | None): The email, None when the server sent none ([None] for one that is gone).
        """
        return next((item[1] for item in answer if isinstance(item, tuple)), None)

    def __fetch_emails_imap(self) -> None:
        self.source.logger.debug("Fetching emails using IMAP")
        try:
            if self.source.parsed_proxy:
                self.__proxy_tunnel(self.source.parsed_proxy, self.email_server_hostname, self.email_server_port)

            connection = imaplib.IMAP4_SSL(
                self.email_server_hostname.lower(),
                self.email_server_port,
                ssl_context=self.__tls_context(),
                timeout=MAIL_SERVER_TIMEOUT,
            )
            connection.login(self.email_username, self.email_password)
            connection.select("inbox")

            if self.email_sender_address not in ["", None]:
                typ, data = connection.search(None, "FROM", f'"{self.email_sender_address}"')
            else:
                typ, data = connection.search(None, "ALL")

            if typ != "OK":
                self.source.logger.error(f"Failed to search emails {typ}")

            email_uids = data[0].split()
            total_emails = len(email_uids)

            if self.emails_limit in ["", None] or self.emails_limit > total_emails:
                self.emails_limit = total_emails
            start_index = max(0, total_emails - self.emails_limit)
            email_uids_to_process = email_uids[start_index:total_emails]
            for uid in email_uids_to_process:
                typ, email_data = connection.fetch(uid, "(RFC822)")
                raw_email = self.__fetched_email(email_data)
                if raw_email is None:
                    self.source.logger.error(f"Fetching email {uid.decode()} returned no message ({typ}), skipping it")
                    continue
                self.__process_raw_email_safely(raw_email)

            connection.close()
            connection.logout()
        except ssl.SSLCertVerificationError as error:
            self.__report_untrusted_certificate(error)
        except Exception as error:
            self.source.logger.exception(f"Failed to fetch emails using IMAP: {error}")

    def __fetch_emails_pop3(self) -> None:
        self.source.logger.debug("Fetching emails using POP3")
        try:
            if self.source.parsed_proxy:
                self.__proxy_tunnel(self.source.parsed_proxy, self.email_server_hostname, self.email_server_port)

            connection = poplib.POP3_SSL(
                self.email_server_hostname.lower(),
                self.email_server_port,
                timeout=MAIL_SERVER_TIMEOUT,
                context=self.__tls_context(),
            )
            connection.user(self.email_username)
            connection.pass_(self.email_password)

            num_messages = len(connection.list()[1])

            if self.emails_limit in ["", None] or self.emails_limit > num_messages:
                self.emails_limit = num_messages  # Process all emails if emails_limit is not provided

            processed_emails = 0
            for i in range(num_messages, 0, -1):  # emails are listed in reverse order
                if processed_emails < self.emails_limit:
                    # retr() numbers messages from 1, so retr(i + 1) asked for one past the
                    # end on the first pass and every POP3 collection died there.
                    raw_email = b"\r\n".join(connection.retr(i)[1])
                    email_message = self.__parse_email(raw_email)
                    if email_message is None:
                        continue
                    if self.email_sender_address not in ["", None]:
                        sender_from_email = email.utils.parseaddr(email_message.get("From", ""))
                        if self.email_sender_address in sender_from_email:
                            processed_emails += 1
                            self.source.logger.debug(f"Sender email address matches: {self.email_sender_address} = {sender_from_email}")
                            self.__process_email_safely(email_message)
                    else:
                        # Counted here too: without a sender filter the limit was never
                        # reached and the whole mailbox was collected on every run.
                        processed_emails += 1
                        self.__process_email_safely(email_message)

            connection.quit()
        except ssl.SSLCertVerificationError as error:
            self.__report_untrusted_certificate(error)
        except Exception as error:
            self.source.logger.exception(f"Failed to fetch emails using POP3: {error}")

    def __parse_email(self, raw_email: bytes) -> EmailMessage | None:
        """Parse one email as the server sent it, keeping a failure from ending the run.

        The parser calls itself for every part inside a part, so an email nested about a
        thousand deep ends in a RecursionError. Raised in the fetcher's single ``try``, that
        cost every email after it, on every run for as long as the email stayed in the mailbox.

        Args:
            raw_email (bytes): The email as fetched.

        Returns:
            (EmailMessage | None): The parsed email, None when it cannot be parsed.
        """
        try:
            # Parsed from bytes, so each part is decoded with the charset it declares.
            # Decoding the whole message as UTF-8 first threw away everything else.
            return email.message_from_bytes(raw_email, policy=policy.default)
        except Exception as error:
            problem = f"{type(error).__name__}: {error}"
        # Logged without the traceback: for an email nested too deep it is thousands of lines.
        self.source.logger.error(f"Parsing an email failed, skipping it: {problem}")
        return None

    def __process_raw_email_safely(self, raw_email: bytes) -> None:
        """Parse and process one email, keeping a failure from ending the run.

        Args:
            raw_email (bytes): The email as fetched.
        """
        email_message = self.__parse_email(raw_email)
        if email_message is not None:
            self.__process_email_safely(email_message)

    def __process_email_safely(self, email_message: EmailMessage, depth: int = 0) -> None:
        """Process one email, keeping a failure from ending the run.

        Both fetchers hold the whole mailbox in a single ``try``, so anything raised over
        one malformed message used to cost every message after it as well.

        Args:
            email_message (EmailMessage): The email to process.
            depth (int): How many emails this one is attached inside; 0 for an email from the mailbox.
        """
        try:
            self.__process_email(email_message, depth)
        except Exception as error:
            self.source.logger.exception(f"Processing an email failed, skipping it: {error}")

    def __decode_text(self, raw_value: str, name: str) -> str:
        """Return header text with any RFC 2047 encoded words resolved.

        Args:
            raw_value (str): The raw header text.
            name (str): Name of the header (for logging purposes).

        Returns:
            str: The decoded text.
        """
        if not raw_value:
            return ""
        try:
            return str(email.header.make_header(email.header.decode_header(raw_value)))
        except Exception:
            self.source.logger.debug(f"Could not decode the '{name}' header, using it as it is")
            return str(raw_value)

    def __decode_header(self, email_message: EmailMessage, name: str) -> str:
        """Return a header as plain text, or an empty string when the email has none.

        Args:
            email_message (EmailMessage): The email to read the header from.
            name (str): Name of the header.

        Returns:
            str: The decoded header value.
        """
        raw_value = email_message.get(name)
        if raw_value is None:
            self.source.logger.debug(f"Email has no '{name}' header")
            return ""
        return self.__decode_text(raw_value, name)

    def __get_author(self, email_message: EmailMessage) -> tuple[str, str]:
        """Return the sender as a readable name and as a bare address.

        Args:
            email_message (EmailMessage): The email to read the sender from.

        Returns:
            tuple[str, str]: The author to display and the sender's address.
        """
        realname, address = email.utils.parseaddr(email_message.get("From", ""))
        realname = self.__decode_text(realname, "From")
        # Parenthesised, not the "Name <address>" the header uses: sanitize_news_item()
        # strips markup from the author, and angle brackets read as a tag - which took the
        # whole address with them.
        author = f"{realname} ({address})" if realname and address else realname or address
        return author, address

    def __get_published(self, email_message: EmailMessage, title: str) -> str:
        """Return the send date of the email, falling back to the current time.

        Args:
            email_message (EmailMessage): The email to read the date from.
            title (str): Subject of the email (for logging purposes).

        Returns:
            str: The formatted date.
        """
        try:
            date = email.utils.parsedate_to_datetime(email_message.get("Date"))
        except (TypeError, ValueError):
            self.source.logger.debug(f"Email '{title}' has no usable 'Date' header, using the time of collection")
            date = dt.datetime.now(TZ)
        if date.tzinfo is None:
            date = date.replace(tzinfo=TZ)
        return date.astimezone(TZ).strftime("%d.%m.%Y - %H:%M")

    def __decode_body(self, part: EmailMessage, title: str) -> str:
        """Decode one body part using the charset it declares.

        Args:
            part (EmailMessage): The body part of the email.
            title (str): Subject of the email (for logging purposes).

        Returns:
            str: The decoded body.
        """
        payload = part.get_payload(decode=True)
        if payload is None:
            return ""
        charset = part.get_content_charset() or "utf-8"
        self.source.logger.debug(f"Detected encoding of email '{title}': {charset}")
        try:
            return payload.decode(charset, errors="replace")
        except LookupError:
            self.source.logger.warning(f"Unknown encoding '{charset}' of email '{title}', reading it as UTF-8")
            return payload.decode("utf-8", errors="replace")

    def __get_content(self, email_message: EmailMessage, title: str) -> str:
        """Return the email body as HTML, keeping the formatting the sender used.

        An email carrying both an HTML and a plain text alternative is stored as HTML - the
        richer of the two, the same preference the RSS and web collectors apply to a feed
        entry. Plain text goes in preformatted, so its line breaks, indentation and ASCII
        tables survive instead of collapsing into one paragraph.

        Args:
            email_message (EmailMessage): The email to read the body from.
            title (str): Subject of the email (for logging purposes).

        Returns:
            str: The body as an HTML fragment, empty when the email has no body.
        """
        part = email_message.get_body(preferencelist=("html", "plain"))
        body = self.__decode_body(part, title) if part is not None else ""
        if not body.strip():
            self.source.logger.warning(f"No text or HTML body found in email '{title}'")
            return ""
        if part.get_content_subtype() == "html":
            self.source.logger.debug(f"Using the HTML body of email '{title}'")
            # Left as it is: sanitize_news_item() reduces it to the supported tags.
            return body
        self.source.logger.debug(f"Using the plain text body of email '{title}'")
        return text_to_simple_html(body, preformatted_text=True)

    @staticmethod
    def __walk_parts(email_message: EmailMessage) -> Iterator[tuple[EmailMessage, bool]]:
        """Go through every part of an email, in the order ``walk()`` gives them.

        Like ``walk()`` it goes down into attached emails, so the files they carry are found.
        Unlike it, it tells which parts sit inside an attached email, and it keeps its own
        stack, so the depth of the nesting is not limited by Python's recursion limit.

        Args:
            email_message (EmailMessage): The email to go through.

        Yields:
            (tuple[EmailMessage, bool]): A part, and whether it sits inside an attached email.
        """
        stack = [(email_message, False)]
        while stack:
            part, inside_attached_email = stack.pop()
            yield part, inside_attached_email
            if part.is_multipart():
                inside = inside_attached_email or part.get_content_type() == "message/rfc822"
                stack.extend((subpart, inside) for subpart in reversed(cast("list[EmailMessage]", part.get_payload())))

    def __report_limit_once(self, limit: str, message: str) -> None:
        """Log that the email from the mailbox ran into a limit, once for each limit.

        Args:
            limit (str): Name of the limit.
            message (str): What to log.
        """
        if limit not in self.__limits_reported:
            self.__limits_reported.add(limit)
            self.source.logger.warning(message)

    def __may_collect_attached_email(self, depth: int) -> bool:
        """Tell whether one more attached email may become a news item.

        Args:
            depth (int): How many emails the email carrying it is attached inside.

        Returns:
            (bool): False when the email from the mailbox has used up one of its limits.
        """
        if depth >= MAX_ATTACHED_EMAIL_DEPTH:
            self.__report_limit_once(
                "depth",
                f"Email '{self.__mailbox_email_title}' has emails attached more than {MAX_ATTACHED_EMAIL_DEPTH} levels deep, "
                "the deeper ones are not collected",
            )
            return False
        if self.__attached_emails_left <= 0:
            self.__report_limit_once(
                "items",
                f"Email '{self.__mailbox_email_title}' carries more than {MAX_ITEMS_PER_EMAIL - 1} attached emails, "
                "the rest are not collected",
            )
            return False
        self.__attached_emails_left -= 1
        return True

    def __collect_attachments(self, email_message: EmailMessage, news_item: NewsItemData, depth: int) -> None:
        """Attach the email's files to the news item and collect any attached email.

        Args:
            email_message (EmailMessage): The email to read the attachments from.
            news_item (NewsItemData): The news item to attach them to.
            depth (int): How many emails this one is attached inside; 0 for an email from the mailbox.
        """
        for part, inside_attached_email in self.__walk_parts(email_message):
            file_name = part.get_filename()
            binary_mime_type = part.get_content_type()
            match binary_mime_type:
                case "message/rfc822":
                    # An email attached to an attached email is collected by the one carrying
                    # it. Collected from here as well, every level of nesting doubled the work:
                    # 2^depth news items from an email of a few kB.
                    if inside_attached_email or not self.__may_collect_attached_email(depth):
                        continue
                    self.source.logger.debug("Found an attached email")
                    attached = part.get_payload()
                    attached_email = attached[0] if isinstance(attached, list) else attached
                    # Process .eml file as an email. Guarded, so a broken attachment does
                    # not cost the email carrying it.
                    self.__process_email_safely(attached_email, depth + 1)

                case "application/pkcs7-signature" | "application/x-pkcs7-signature":
                    self.source.logger.debug("Found a X.509 signature attachment")
                    # Skip signature attachments for now
                    continue

                case "application/pgp-signature":
                    self.source.logger.debug("Found a PGP signature attachment")
                    # Skip signature attachments for now
                    continue

                case _:
                    # Handle other binary attachments
                    if file_name:
                        self.source.logger.debug(f"Found an attachment '{file_name}' with MIME type '{binary_mime_type}'")
                        binary_value = part.get_payload()
                        if binary_value:
                            news_attribute = NewsItemAttribute(binary_mime_type, file_name, binary_mime_type, binary_value)
                            news_item.attributes.append(news_attribute)
                        else:
                            self.source.logger.error(f"Attachment is empty or could not be decoded: {file_name}")

    def __process_email(self, email_message: EmailMessage, depth: int = 0) -> None:
        preview_size = 3000

        try:
            email_string = email_message.as_string()
        except RecursionError:
            # Writing out an email nested more than a hundred deep runs into the recursion
            # limit. The preview is only for the debug log, the email is collected without it.
            email_string = "(too deeply nested to show)"
        if len(email_string) > preview_size:
            email_string = f"{email_string[:preview_size]}\n..."
        self.source.logger.debug(f"Processing email: {email_string}")

        title = self.__decode_header(email_message, "Subject")
        self.source.logger.debug(f"Processing email: {title}")
        if depth == 0:
            # One allowance for the email from the mailbox and everything attached inside it.
            self.__mailbox_email_title = title
            self.__attached_emails_left = MAX_ITEMS_PER_EMAIL - 1
            self.__limits_reported = set()
        author, address = self.__get_author(email_message)
        message_id = self.__decode_header(email_message, "Message-ID")
        published = self.__get_published(email_message, title)
        content = self.__get_content(email_message, title)

        # Hashed on the raw sender rather than the reformatted author, so emails collected
        # by earlier versions keep the hash they have and are not collected a second time.
        for_hash = self.__decode_header(email_message, "From") + title + message_id

        news_item = NewsItemData(
            uuid.uuid4(),
            hashlib.sha256(for_hash.encode()).hexdigest(),
            title,
            content,  # the review; sanitize_news_item() strips the markup and truncates it
            address,
            "",  # the link, an email has none
            published,
            author,
            dt.datetime.now(TZ),
            content,
            self.source.id,
            [],
        )

        self.__collect_attachments(email_message, news_item, depth)
        self.sanitize_news_item(news_item, self.source)
        news_item.print_news_item(self.source.logger)
        self.news_items.append(news_item)

    @ignore_exceptions
    def collect(self) -> None:
        """Collect data from email source."""
        self.news_items = []
        self.email_server_type = self.source.param_key_values["EMAIL_SERVER_TYPE"]
        if not self.email_server_type:
            self.source.logger.error("Email server type is not set. Skipping collection.")
            return
        self.email_server_hostname = self.source.param_key_values["EMAIL_SERVER_HOSTNAME"]
        if not self.email_server_hostname:
            self.source.logger.error("Email server hostname is not set. Skipping collection.")
            return
        self.email_server_port = self.source.param_key_values["EMAIL_SERVER_PORT"]
        self.email_username = self.source.param_key_values["EMAIL_USERNAME"]
        self.email_password = self.source.param_key_values["EMAIL_PASSWORD"]
        self.source.proxy = self.source.param_key_values["PROXY_SERVER"]
        self.source.parsed_proxy = self.get_parsed_proxy()
        self.email_sender_address = self.source.param_key_values["EMAIL_SENDER"]
        self.emails_limit = read_int_parameter("EMAILS_LIMIT", "", self.source)
        # Certificates are checked unless the source opts out. A parameter the node has not
        # been told about yet (no migration since it was added) reads as false.
        self.ignore_tls_errors = read_bool_parameter("IGNORE_TLS_ERRORS", default_value=False, object_dict=self.source)

        if self.email_server_type.casefold() == "imap":
            self.__fetch_emails_imap()
        elif self.email_server_type.casefold() == "pop3":
            self.__fetch_emails_pop3()
        else:
            self.source.logger.error(f"Email server connection type is not supported: '{self.email_server_type}'")

        self.publish(self.news_items)
