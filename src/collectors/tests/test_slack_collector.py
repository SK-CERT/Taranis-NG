"""The Slack collector stores a channel's messages as sanitised news items, apps' posts included.

No Slack workspace is asked: the client is replaced by one that answers from a table.
"""

from __future__ import annotations

import collections
import hashlib
import types
from typing import TYPE_CHECKING

from collectors.slack_collector import SlackCollector

from collectors import slack_collector

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest


class RecordingLogger:
    """Stand-in for the source logger: remembers what was logged at each level."""

    def __init__(self) -> None:
        """Start with nothing logged."""
        self.messages: dict[str, list[str]] = collections.defaultdict(list)

    def __getattr__(self, level: str) -> Callable[..., None]:
        """Any level is a method that records its message."""

        def record(message: str = "", *_args: object, **_kwargs: object) -> None:
            self.messages[level].append(str(message))

        return record


def collect(monkeypatch: pytest.MonkeyPatch, messages: list[dict]) -> tuple[list, RecordingLogger]:
    """Collect one channel holding ``messages``; returns what would be sent to core, and the log."""
    profile_requests: list[str] = []

    class FakeWebClient:
        def __init__(self, _token: str) -> None:
            pass

        def conversations_info(self, channel: str) -> dict:
            return {"channel": {"name": f"name-of-{channel}"}}

        def conversations_history(self, **_kwargs: object) -> dict:
            return {"messages": messages}

        def users_profile_get(self, user: str) -> dict:
            profile_requests.append(user)
            return {"profile": {"real_name": f"Person {user}"}}

        def team_info(self, team: str) -> dict:
            return {"team": {"name": f"Team {team}"}}

    monkeypatch.setattr(slack_collector, "WebClient", FakeWebClient)
    collector = SlackCollector()
    collector.source = types.SimpleNamespace(
        id="source-1",
        name="a workspace",
        param_key_values=collections.defaultdict(str, {"WORKSPACE_CHANNELS_ID": "C0001", "SLACK_API_TOKEN": "token-value"}),
        logger=RecordingLogger(),
        word_lists=[],
    )
    published: list = []
    collector.publish = published.extend
    collector.collect()
    return published, collector.source.logger


def test_a_message_posted_by_an_app_does_not_end_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    # An app's post has no "user". Reading it raised KeyError, and nothing of the channel was collected.
    messages = [
        {"ts": "1797242400.000100", "text": "First by a person", "user": "U0001", "team": "T0001"},
        {"ts": "1797242460.000200", "text": "Posted by an integration", "subtype": "bot_message", "bot_id": "B0001", "username": "Alerts"},
        {"ts": "1797242520.000300", "text": "An app without a name", "bot_id": "B0002"},
        {"ts": "1797242580.000400", "text": "Last by a person", "user": "U0002"},
    ]

    news_items, logger = collect(monkeypatch, messages)

    assert logger.messages["exception"] == []
    assert [news_item.review for news_item in news_items] == [message["text"] for message in messages]
    assert [news_item.author for news_item in news_items] == ["Person U0001", "Alerts", "", "Person U0002"]
    assert news_items[0].title == "Slack post from channel name-of-C0001 (Team T0001)"


def test_a_message_collected_before_keeps_its_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    text = "Fix for &lt;product&gt; &amp; friends: <https://example.org/advisory|the advisory>"

    (news_item,), _logger = collect(monkeypatch, [{"ts": "1797242400.000100", "text": text, "user": "U0001"}])

    # The user, the channel and the text as Slack sent it: what the hash was made of before.
    assert news_item.hash == hashlib.sha256(f"U0001C0001{text}".encode()).hexdigest()


def test_messages_are_sanitised_and_keep_their_text(monkeypatch: pytest.MonkeyPatch) -> None:
    text = "Fix for &lt;product&gt; &amp; friends:\nsee <https://example.org/advisory|the advisory> <@U0002>"

    (news_item,), _logger = collect(monkeypatch, [{"ts": "1797242400.000100", "text": text, "user": "U0001"}])

    # Text, so stored escaped and with its line break kept. Read as HTML, Slack's own
    # <https://...|label> would be taken for a tag and dropped with the link in it.
    assert news_item.content == (
        "<pre>Fix for &lt;product&gt; &amp; friends:\nsee &lt;https://example.org/advisory|the advisory&gt; &lt;@U0002&gt;</pre>"
    )
    assert news_item.review == "Fix for <product> & friends: see <https://example.org/advisory|the advisory> <@U0002>"


def test_markup_in_a_message_is_stored_as_text_not_as_markup(monkeypatch: pytest.MonkeyPatch) -> None:
    # Slack escapes what people type; a link is the one place a message brings angle brackets of its own.
    text = '<https://example.org/" onmouseover="alert(1)|click> &lt;img src=x onerror=alert(1)&gt;'

    (news_item,), _logger = collect(monkeypatch, [{"ts": "1797242400.000100", "text": text, "user": "U0001"}])

    assert "<https" not in news_item.content
    assert "<img" not in news_item.content
    assert news_item.content.startswith("<pre>&lt;https://example.org/")
    assert news_item.content.endswith("&lt;img src=x onerror=alert(1)&gt;</pre>")


def test_a_long_message_gets_a_short_review(monkeypatch: pytest.MonkeyPatch) -> None:
    text = "word " * 400

    (news_item,), _logger = collect(monkeypatch, [{"ts": "1797242400.000100", "text": text, "user": "U0001"}])

    assert len(news_item.review) < 520
    assert news_item.review.endswith("[...]")
    assert news_item.content == f"<pre>{text}</pre>"
