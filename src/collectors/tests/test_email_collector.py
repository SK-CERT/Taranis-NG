"""Tests for how the email collector turns a message into a news item.

The point of interest is the body: an email states its own format, and the collector has
to keep it - HTML as HTML, plain text with its line breaks intact - the way the RSS and
web collectors keep the formatting of what they fetch.

Emails are built with ``email.message.EmailMessage`` and re-parsed from bytes, so every
test runs through the same MIME and charset decoding the IMAP and POP3 fetchers do.
"""

from __future__ import annotations

import collections
import email
import hashlib
import types
from email import policy
from email.message import EmailMessage
from typing import TYPE_CHECKING

import pytest
from collectors.email_collector import EmailCollector

from collectors import email_collector

if TYPE_CHECKING:
    import builtins
    from collections.abc import Callable


class RecordingLogger:
    """Stand-in for the per-source logger, keeping what was logged for assertions."""

    def __init__(self) -> None:
        """Start with an empty record for every level a collector logs at."""
        self.messages: dict[str, list[str]] = {level: [] for level in ("debug", "info", "warning", "error", "exception")}

    def __getattr__(self, level: str) -> Callable[[str], None]:
        """Return a logging call for any level, recording what it is given."""

        def record(message: str) -> None:
            self.messages[level].append(str(message))

        return record


@pytest.fixture
def collector() -> EmailCollector:
    """An email collector wired to a fake source, ready to process messages."""
    instance = EmailCollector()
    instance.source = types.SimpleNamespace(id="source-1", name="test mailbox", logger=RecordingLogger(), word_lists=[])
    instance.news_items = []
    return instance


def build_email(*, plain: str | None = None, html: str | None = None, charset: str = "utf-8", **headers: str) -> EmailMessage:
    """Build a message and hand back what a fetcher would parse off the wire."""
    message = EmailMessage()
    message["Subject"] = headers.pop("subject", "Test subject")
    message["From"] = headers.pop("sender", "Sender Name <sender@example.com>")
    message["Message-ID"] = headers.pop("message_id", "<msg-1@example.com>")
    message["Date"] = headers.pop("date", "Tue, 01 Apr 2025 10:30:00 +0000")
    for name, value in headers.items():
        message[name] = value

    if plain is not None:
        message.set_content(plain, charset=charset)
    if html is not None:
        if plain is None:
            message.set_content(html, subtype="html", charset=charset)
        else:
            message.add_alternative(html, subtype="html", charset=charset)

    return email.message_from_bytes(message.as_bytes(), policy=policy.default)


def process(collector: EmailCollector, message: EmailMessage) -> list:
    """Run one message through the collector and return the news items it produced."""
    collector._EmailCollector__process_email(message)
    return collector.news_items


def test_html_body_keeps_its_markup(collector: EmailCollector) -> None:
    message = build_email(html="<html><body><p>An <strong>important</strong> advisory.</p></body></html>")

    (news_item,) = process(collector, message)

    assert news_item.content == "<p>An <strong>important</strong> advisory.</p>"
    # The review is the same text with the markup taken off.
    assert news_item.review == "An important advisory."


def test_html_only_email_is_collected(collector: EmailCollector) -> None:
    # Before, only text/plain was looked at, so an HTML-only email produced nothing at all.
    message = build_email(html="<p>HTML only</p>")

    assert len(process(collector, message)) == 1


def test_html_alternative_wins_over_plain_text(collector: EmailCollector) -> None:
    message = build_email(plain="Plain fallback", html="<p>The <em>rich</em> version</p>")

    (news_item,) = process(collector, message)

    assert news_item.content == "<p>The <em>rich</em> version</p>"
    assert "Plain fallback" not in news_item.content


def test_plain_text_body_keeps_its_line_breaks_and_indentation(collector: EmailCollector) -> None:
    message = build_email(plain="Affected products:\n  - Product A\n  - Product B\n")

    (news_item,) = process(collector, message)

    assert news_item.content.startswith("<pre>")
    assert "Affected products:\n  - Product A\n  - Product B" in news_item.content


def test_plain_text_body_keeps_a_bracketed_url(collector: EmailCollector) -> None:
    # Parsed rather than escaped, <https://...> reads as a tag and the URL vanishes.
    message = build_email(plain="Details at <https://example.com/advisory>")

    (news_item,) = process(collector, message)

    assert "&lt;https://example.com/advisory&gt;" in news_item.content


def test_table_layout_of_an_html_email_survives(collector: EmailCollector) -> None:
    message = build_email(html="<table><tr><td>CVE-2025-0001</td><td>Critical</td></tr></table>")

    (news_item,) = process(collector, message)

    assert "CVE-2025-0001" in news_item.content
    assert "Critical" in news_item.content


def test_tracking_markup_is_dropped_from_an_html_email(collector: EmailCollector) -> None:
    message = build_email(html='<div><style>p{color:red}</style><p>Body</p><img src="https://tracker.test/p.gif"></div>')

    (news_item,) = process(collector, message)

    assert "tracker.test" not in news_item.content
    assert "color:red" not in news_item.content
    assert "Body" in news_item.content


def test_non_utf8_body_is_decoded_with_its_declared_charset(collector: EmailCollector) -> None:
    message = build_email(plain="Přehled zranitelností", charset="iso-8859-2")

    (news_item,) = process(collector, message)

    assert "Přehled zranitelností" in news_item.content


def test_headers_become_the_news_item_metadata(collector: EmailCollector) -> None:
    message = build_email(plain="Body", subject="=?utf-8?q?Encoded_subject?=")

    (news_item,) = process(collector, message)

    assert news_item.title == "Encoded subject"
    # Parenthesised rather than "Name <address>", which sanitization would read as a tag.
    assert news_item.author == "Sender Name (sender@example.com)"
    assert news_item.source == "sender@example.com"
    assert news_item.published == "01.04.2025 - 10:30"


def test_sender_without_a_display_name_is_the_bare_address(collector: EmailCollector) -> None:
    message = build_email(plain="Body", sender="alerts@example.com")

    (news_item,) = process(collector, message)

    assert news_item.author == "alerts@example.com"
    assert news_item.source == "alerts@example.com"


def test_hash_is_unchanged_by_the_author_reformatting(collector: EmailCollector) -> None:
    # The hash is what stops an email being collected twice. It stays keyed on the raw
    # sender, subject and Message-ID, so upgrading does not re-import whole mailboxes.
    message = build_email(plain="Body")

    (news_item,) = process(collector, message)

    for_hash = "Sender Name <sender@example.com>" + "Test subject" + "<msg-1@example.com>"
    assert news_item.hash == hashlib.sha256(for_hash.encode()).hexdigest()


def test_email_without_a_date_is_still_collected(collector: EmailCollector) -> None:
    message = build_email(plain="Body")
    del message["Date"]

    (news_item,) = process(collector, message)

    assert news_item.published  # falls back to the time of collection


def test_email_without_a_body_is_still_collected(collector: EmailCollector) -> None:
    message = build_email(subject="No body at all")

    (news_item,) = process(collector, message)

    assert news_item.content == ""
    assert news_item.title == "No body at all"
    assert any("No text or HTML body" in warning for warning in collector.source.logger.messages["warning"])


def test_one_unprocessable_email_does_not_end_the_run(collector: EmailCollector, monkeypatch: pytest.MonkeyPatch) -> None:
    # Both fetchers hold the whole mailbox in one try block, so an email that raises used
    # to cost every email after it too.
    def explode(*_args: object, **_kwargs: object) -> None:
        message = "malformed"
        raise ValueError(message)

    monkeypatch.setattr(EmailCollector, "_EmailCollector__get_content", explode)
    collector._EmailCollector__process_email_safely(build_email(plain="Body"))

    assert collector.news_items == []
    assert any("Processing an email failed" in logged for logged in collector.source.logger.messages["exception"])


def test_a_broken_attached_email_does_not_lose_the_email_carrying_it(
    collector: EmailCollector,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original = EmailCollector._EmailCollector__get_content

    def fail_for_the_attached_one(self: EmailCollector, email_message: EmailMessage, title: str) -> str:
        if title == "Attached advisory":
            message = "malformed attachment"
            raise ValueError(message)
        return original(self, email_message, title)

    monkeypatch.setattr(EmailCollector, "_EmailCollector__get_content", fail_for_the_attached_one)

    attached = EmailMessage()
    attached["Subject"] = "Attached advisory"
    attached["From"] = "cert@example.org"
    attached["Date"] = "Tue, 01 Apr 2025 09:00:00 +0000"
    attached.set_content("Forwarded body")

    carrier = EmailMessage()
    carrier["Subject"] = "FW: advisory"
    carrier["From"] = "analyst@example.com"
    carrier["Message-ID"] = "<msg-3@example.com>"
    carrier["Date"] = "Tue, 01 Apr 2025 10:30:00 +0000"
    carrier.set_content("See the forwarded email.")
    carrier.add_attachment(attached, filename="advisory.eml")

    (news_item,) = process(collector, email.message_from_bytes(carrier.as_bytes(), policy=policy.default))

    assert news_item.title == "FW: advisory"
    assert "See the forwarded email." in news_item.content


def test_attachment_is_collected_alongside_an_html_body(collector: EmailCollector) -> None:
    message = EmailMessage()
    message["Subject"] = "With attachment"
    message["From"] = "sender@example.com"
    message["Message-ID"] = "<msg-2@example.com>"
    message["Date"] = "Tue, 01 Apr 2025 10:30:00 +0000"
    message.set_content("<p>See the attached report.</p>", subtype="html")
    message.add_attachment(b"%PDF-1.4 fake", maintype="application", subtype="pdf", filename="report.pdf")
    parsed = email.message_from_bytes(message.as_bytes(), policy=policy.default)

    (news_item,) = process(collector, parsed)

    assert "See the attached report." in news_item.content
    assert [attribute.key for attribute in news_item.attributes] == ["application/pdf"]
    assert news_item.attributes[0].value == "report.pdf"


def nested_email(depth: int, *, deepest_file: bool = False) -> EmailMessage:
    """An email carrying an email carrying an email ... ``depth`` times; "Level 0" is the innermost.

    Written out by hand: ``EmailMessage.as_bytes()`` itself gives up on deep nesting.
    """
    raw = "From: cert@example.org\r\nSubject: Level 0\r\nMessage-ID: <level-0@example.org>\r\n"
    if deepest_file:
        raw += (
            "MIME-Version: 1.0\r\nContent-Type: multipart/mixed; boundary=files\r\n\r\n"
            "--files\r\nContent-Type: text/plain\r\n\r\nThe innermost email.\r\n"
            '--files\r\nContent-Type: application/pdf\r\nContent-Disposition: attachment; filename="deep.pdf"\r\n\r\n%PDF-1.4 fake\r\n'
            "--files--\r\n"
        )
    else:
        raw += "Content-Type: text/plain\r\n\r\nThe innermost email.\r\n"
    for level in range(1, depth + 1):
        boundary = f"level{level}"
        raw = (
            f"From: analyst@example.com\r\nSubject: Level {level}\r\nMessage-ID: <level-{level}@example.com>\r\nMIME-Version: 1.0\r\n"
            f"Content-Type: multipart/mixed; boundary={boundary}\r\n\r\n"
            f"--{boundary}\r\nContent-Type: text/plain\r\n\r\nForwarding level {level - 1}.\r\n"
            f"--{boundary}\r\nContent-Type: message/rfc822\r\n\r\n{raw}\r\n--{boundary}--\r\n"
        )
    return email.message_from_bytes(raw.encode(), policy=policy.default)


def email_with_attached_emails(count: int) -> EmailMessage:
    """One email with ``count`` emails attached side by side, the way a list digest carries its posts."""
    raw = (
        "From: list@example.org\r\nSubject: Digest\r\nMessage-ID: <digest@example.org>\r\nMIME-Version: 1.0\r\n"
        "Content-Type: multipart/mixed; boundary=digest\r\n\r\n--digest\r\nContent-Type: text/plain\r\n\r\nToday's posts.\r\n"
    )
    for number in range(count):
        raw += (
            "--digest\r\nContent-Type: message/rfc822\r\n\r\n"
            f"From: member@example.org\r\nSubject: Post {number}\r\nMessage-ID: <post-{number}@example.org>\r\n\r\nPost {number}.\r\n"
        )
    return email.message_from_bytes((raw + "--digest--\r\n").encode(), policy=policy.default)


class TooMuchWorkError(BaseException):
    """Raised by ``bounded_work``. Not an Exception, so nothing in the collector swallows it."""


@pytest.fixture
def bounded_work(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stop a test in which emails are processed far more often than the limits allow.

    Emails nested n deep used to be processed 2^n times. Should that ever come back, the
    tests below would not fail without this: they would not end, and take the memory with them.
    """
    process_email = EmailCollector._EmailCollector__process_email
    calls = 0

    def counted(self: EmailCollector, *args: object, **kwargs: object) -> None:
        nonlocal calls
        calls += 1
        if calls > 500:
            raise TooMuchWorkError
        process_email(self, *args, **kwargs)

    monkeypatch.setattr(EmailCollector, "_EmailCollector__process_email", counted)


@pytest.mark.usefixtures("bounded_work")
def test_an_email_attached_to_an_attached_email_is_collected_once(collector: EmailCollector) -> None:
    # Every level used to collect all the levels below it again: 2^depth news items, 256 from
    # these 2 kB. The node has one scheduler thread, so 25 levels stopped all collection on it.
    news_items = process(collector, nested_email(8))

    # Innermost first, the email from the mailbox last, as before.
    assert [news_item.title for news_item in news_items] == [f"Level {level}" for level in range(9)]
    assert collector.source.logger.messages["warning"] == []


def test_the_file_in_a_forwarded_email_stays_on_both_news_items(collector: EmailCollector) -> None:
    # What an email with one forwarded email attached gave before, and still gives.
    forwarded, carrier = process(collector, nested_email(1, deepest_file=True))

    assert (forwarded.title, carrier.title) == ("Level 0", "Level 1")
    assert [(attribute.key, attribute.value) for attribute in forwarded.attributes] == [("application/pdf", "deep.pdf")]
    assert [(attribute.key, attribute.value) for attribute in carrier.attributes] == [("application/pdf", "deep.pdf")]
    assert "Forwarding level 0." in carrier.content


@pytest.mark.usefixtures("bounded_work")
def test_emails_nested_deeper_than_the_limit_are_collected_down_to_it(collector: EmailCollector) -> None:
    limit = email_collector.MAX_ATTACHED_EMAIL_DEPTH
    top = limit + 20

    news_items = process(collector, nested_email(top))

    assert [news_item.title for news_item in news_items] == [f"Level {level}" for level in range(top - limit, top + 1)]
    assert collector.source.logger.messages["warning"] == [
        f"Email 'Level {top}' has emails attached more than {limit} levels deep, the deeper ones are not collected",
    ]
    assert collector.source.logger.messages["exception"] == []


@pytest.mark.usefixtures("bounded_work")
def test_emails_nested_exactly_to_the_limit_are_all_collected(collector: EmailCollector) -> None:
    news_items = process(collector, nested_email(email_collector.MAX_ATTACHED_EMAIL_DEPTH))

    assert len(news_items) == email_collector.MAX_ATTACHED_EMAIL_DEPTH + 1
    assert collector.source.logger.messages["warning"] == []


@pytest.mark.usefixtures("bounded_work")
def test_an_email_nested_past_what_python_can_write_out_is_still_collected(collector: EmailCollector) -> None:
    # as_string(), used for the debug preview, ends in a RecursionError from about 130 levels.
    news_items = process(collector, nested_email(300))

    assert len(news_items) == email_collector.MAX_ATTACHED_EMAIL_DEPTH + 1
    assert news_items[-1].title == "Level 300"


@pytest.mark.usefixtures("bounded_work")
def test_one_email_gives_no_more_news_items_than_the_limit(collector: EmailCollector) -> None:
    limit = email_collector.MAX_ITEMS_PER_EMAIL

    news_items = process(collector, email_with_attached_emails(limit + 50))

    assert len(news_items) == limit
    # The first attached emails, then the email that carries them.
    assert [news_item.title for news_item in news_items[:2]] == ["Post 0", "Post 1"]
    assert news_items[-1].title == "Digest"
    assert collector.source.logger.messages["warning"] == [
        f"Email 'Digest' carries more than {limit - 1} attached emails, the rest are not collected",
    ]


def test_an_email_just_under_the_item_limit_is_collected_whole(collector: EmailCollector) -> None:
    news_items = process(collector, email_with_attached_emails(email_collector.MAX_ITEMS_PER_EMAIL - 1))

    assert len(news_items) == email_collector.MAX_ITEMS_PER_EMAIL
    assert collector.source.logger.messages["warning"] == []


def test_the_limits_start_again_with_the_next_email(collector: EmailCollector) -> None:
    process(collector, email_with_attached_emails(email_collector.MAX_ITEMS_PER_EMAIL + 5))
    collector.news_items = []

    news_items = process(collector, email_with_attached_emails(3))

    assert [news_item.title for news_item in news_items] == ["Post 0", "Post 1", "Post 2", "Digest"]


class FakeMailbox:
    """A mail server holding raw emails, speaking as much IMAP and POP3 as the collector uses.

    Its annotations say ``builtins.list``: in the class body ``list`` is its POP3 method.
    """

    def __init__(self, raw_emails: builtins.list[bytes]) -> None:
        """Keep the mailbox content and count what is fetched from it."""
        self.raw_emails = raw_emails
        self.fetched: builtins.list[int] = []

    def login(self, _username: str, _password: str) -> None:
        """Accept any account (IMAP)."""

    def select(self, _mailbox: str) -> None:
        """Open the inbox (IMAP)."""

    def search(self, _charset: object, *_criteria: str) -> tuple[str, builtins.list[bytes]]:
        """Find every email (IMAP)."""
        return "OK", [b" ".join(str(number).encode() for number in range(1, len(self.raw_emails) + 1))]

    def fetch(self, uid: bytes, _parts: str) -> tuple[str, builtins.list[tuple[bytes, bytes]]]:
        """Hand out one email (IMAP)."""
        self.fetched.append(int(uid))
        return "OK", [(b"header", self.raw_emails[int(uid) - 1])]

    def close(self) -> None:
        """Close the inbox (IMAP)."""

    def logout(self) -> None:
        """End the session (IMAP)."""

    def user(self, _username: str) -> None:
        """Accept any account (POP3)."""

    def pass_(self, _password: str) -> None:
        """Accept any password (POP3)."""

    def list(self) -> tuple[bytes, builtins.list[bytes], int]:
        """List every email (POP3)."""
        return b"+OK", [f"{number} 100".encode() for number in range(1, len(self.raw_emails) + 1)], 0

    def retr(self, number: int) -> tuple[bytes, builtins.list[bytes], int]:
        """Hand out one email (POP3)."""
        self.fetched.append(number)
        return b"+OK", self.raw_emails[number - 1].split(b"\r\n"), 0

    def quit(self) -> None:
        """End the session (POP3)."""


def collect_mailbox(monkeypatch: pytest.MonkeyPatch, protocol: str, mailbox: FakeMailbox, **parameters: str) -> EmailCollector:
    """Run a whole collection against the fake server and keep what would have been sent to core."""
    monkeypatch.setattr(email_collector.imaplib, "IMAP4_SSL", lambda *_args, **_kwargs: mailbox)
    monkeypatch.setattr(email_collector.poplib, "POP3_SSL", lambda *_args, **_kwargs: mailbox)
    instance = EmailCollector()
    instance.source = types.SimpleNamespace(
        id="source-1",
        name="test mailbox",
        param_key_values=collections.defaultdict(
            str,
            {"EMAIL_SERVER_TYPE": protocol, "EMAIL_SERVER_HOSTNAME": "mail.example.org", "EMAIL_SERVER_PORT": "993", **parameters},
        ),
        logger=RecordingLogger(),
        word_lists=[],
    )
    instance.publish = lambda _news_items: None
    instance.collect()
    return instance


def raw_email(number: int, sender: str = "sender@example.com") -> bytes:
    return (f"From: {sender}\r\nSubject: Mail {number}\r\nMessage-ID: <mail-{number}@example.com>\r\n\r\nBody {number}\r\n").encode()


def test_pop3_limit_holds_without_a_sender_filter(monkeypatch: pytest.MonkeyPatch) -> None:
    # Only emails that matched the sender filter were counted, so without a filter the limit
    # was never reached and the whole mailbox was collected on every run.
    mailbox = FakeMailbox([raw_email(number) for number in range(1, 8)])

    instance = collect_mailbox(monkeypatch, "pop3", mailbox, EMAILS_LIMIT="3")

    # The newest three, and the older ones are not even downloaded.
    assert [news_item.title for news_item in instance.news_items] == ["Mail 7", "Mail 6", "Mail 5"]
    assert mailbox.fetched == [7, 6, 5]


def test_pop3_limit_still_counts_matching_emails_with_a_sender_filter(monkeypatch: pytest.MonkeyPatch) -> None:
    senders = ["cert@example.org", "other@example.com", "cert@example.org", "other@example.com", "cert@example.org"]
    mailbox = FakeMailbox([raw_email(number, sender) for number, sender in enumerate(senders, start=1)])

    instance = collect_mailbox(monkeypatch, "pop3", mailbox, EMAILS_LIMIT="2", EMAIL_SENDER="cert@example.org")

    assert [news_item.title for news_item in instance.news_items] == ["Mail 5", "Mail 3"]


def test_pop3_without_a_limit_collects_the_whole_mailbox(monkeypatch: pytest.MonkeyPatch) -> None:
    mailbox = FakeMailbox([raw_email(number) for number in range(1, 5)])

    instance = collect_mailbox(monkeypatch, "pop3", mailbox)

    assert [news_item.title for news_item in instance.news_items] == ["Mail 4", "Mail 3", "Mail 2", "Mail 1"]


@pytest.mark.parametrize("protocol", ["imap", "pop3"])
def test_an_email_the_parser_gives_up_on_does_not_cost_the_emails_after_it(monkeypatch: pytest.MonkeyPatch, protocol: str) -> None:
    # The parser calls itself for every level of nesting; about a thousand levels end in a
    # RecursionError, which used to end the run for the whole mailbox, every time.
    real_parser = email.message_from_bytes

    def parser(raw: bytes, **options: object) -> EmailMessage:
        if b"Subject: Mail 2\r\n" in raw:
            message = "maximum recursion depth exceeded"
            raise RecursionError(message)
        return real_parser(raw, **options)

    monkeypatch.setattr(email_collector.email, "message_from_bytes", parser)
    mailbox = FakeMailbox([raw_email(number) for number in range(1, 4)])

    instance = collect_mailbox(monkeypatch, protocol, mailbox)

    assert sorted(news_item.title for news_item in instance.news_items) == ["Mail 1", "Mail 3"]
    assert instance.source.logger.messages["error"] == [
        "Parsing an email failed, skipping it: RecursionError: maximum recursion depth exceeded",
    ]
    assert instance.source.logger.messages["exception"] == []


@pytest.mark.parametrize(
    ("answer", "titles", "errors"),
    [
        # Another client read the mail meanwhile: the change of its flags comes before the message.
        ([b"2 (FLAGS (\\Seen))", (b"header", raw_email(2)), b")"], ["Mail 1", "Mail 2", "Mail 3"], []),
        ([b'2 (RFC822 "")'], ["Mail 1", "Mail 3"], ["Fetching email 2 returned no message (OK), skipping it"]),
        # Deleted since the search.
        ([None], ["Mail 1", "Mail 3"], ["Fetching email 2 returned no message (OK), skipping it"]),
    ],
    ids=["other data first", "no message", "gone"],
)
def test_an_unusual_imap_answer_does_not_cost_the_emails_after_it(
    monkeypatch: pytest.MonkeyPatch,
    answer: list[bytes | tuple[bytes, bytes] | None],
    titles: list[str],
    errors: list[str],
) -> None:
    mailbox = FakeMailbox([raw_email(number) for number in range(1, 4)])
    fetch = mailbox.fetch
    monkeypatch.setattr(mailbox, "fetch", lambda uid, parts: ("OK", answer) if uid == b"2" else fetch(uid, parts))

    instance = collect_mailbox(monkeypatch, "imap", mailbox)

    assert sorted(news_item.title for news_item in instance.news_items) == titles
    assert instance.source.logger.messages["error"] == errors
    assert instance.source.logger.messages["exception"] == []
