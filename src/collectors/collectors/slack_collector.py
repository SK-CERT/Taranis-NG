"""Module for Slack collector."""

import datetime as dt
import hashlib
import html
import socket
import time
import uuid

from shared.common import TZ, ignore_exceptions, text_to_simple_html
from shared.config_collector import ConfigCollector
from shared.schema.news_item import NewsItemData
from slack import WebClient

from .base_collector import BaseCollector


# the slackclient project is in maintenance mode now, "slack_sdk" is successor: https://pypi.org/project/slack-sdk/
class SlackCollector(BaseCollector):
    """Collector for gathering data from Slack."""

    collector_type = "SLACK_COLLECTOR"
    config = ConfigCollector().get_config_by_type(collector_type)
    name = config.name
    description = config.description
    parameters = config.parameters

    @ignore_exceptions
    def collect(self) -> None:
        """Collect data from Slack source."""
        news_items = []
        proxy_server = self.source.param_key_values["PROXY_SERVER"]

        if proxy_server:
            server = "https://slack.com"
            port = 443

            server_proxy = proxy_server.rsplit(":", 1)[0]
            server_proxy_port = proxy_server.rsplit(":", 1)[-1]

            try:
                proxy = (str(server_proxy), int(server_proxy_port))
                connection = f"CONNECT {server}:{port} HTTP/1.0\r\nConnection: close\r\n\r\n"

                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(30)  # a proxy that does not answer must not hold the collection thread
                s.connect(proxy)
                s.send(str.encode(connection))
                s.recv(4096)
            except Exception:
                self.source.logger.exception("Proxy connection failed")

        ids = self.source.param_key_values["WORKSPACE_CHANNELS_ID"].replace(" ", "")
        channels_list = ids.split(",")

        slack_client = WebClient(self.source.param_key_values["SLACK_API_TOKEN"])

        try:
            for channel_id in channels_list:
                self.source.logger.info(f"Channel: {channel_id}")
                channel_info = slack_client.conversations_info(channel=channel_id)
                channel_name = channel_info["channel"]["name"]  # ty: ignore[not-subscriptable]  # a SlackResponse: only run_async gives a Future

                # in future we can use parameter "oldest" - Only messages after this Unix timestamp will be included in results
                data = slack_client.conversations_history(channel=channel_id, limit=30)
                for count, message in enumerate(data["messages"], 1):  # ty: ignore[not-subscriptable]  # a SlackResponse: only run_async gives a Future
                    self.source.logger.debug(f"Message: {count}")
                    published = time.ctime(float(message["ts"]))
                    content = message["text"]

                    # A message posted by an app or an integration names no user, only the name
                    # it was posted under. Reading message["user"] ended the run for the source.
                    user_id = message.get("user", "")
                    if user_id:
                        user_name = slack_client.users_profile_get(user=user_id)
                        author = user_name["profile"]["real_name"]  # ty: ignore[not-subscriptable]  # a SlackResponse: only run_async gives a Future
                    else:
                        author = message.get("username", "")

                    team_id = message.get("team", "")
                    if team_id:
                        team_info = slack_client.team_info(team=team_id)
                        team_name = team_info["team"]["name"]  # ty: ignore[not-subscriptable]  # a SlackResponse: only run_async gives a Future
                    else:
                        team_name = ""

                    title = f"Slack post from channel {channel_name}"
                    if team_name:
                        title += f" ({team_name})"
                    link = ""
                    url = ""
                    # From the text as Slack sent it, so messages collected before keep their hash.
                    for_hash = (user_id or message.get("bot_id", "")) + channel_id + content

                    self.source.logger.debug(f"... Title    : {title}")
                    self.source.logger.debug(f"... Content  : {content.replace('\r', '').replace('\n', ' ').strip()[:100]}")
                    self.source.logger.debug(f"... Author   : {author}")
                    self.source.logger.debug(f"... Published: {published}")

                    # A message is text, not HTML: Slack escapes "&", "<" and ">", and the angle
                    # brackets it leaves are its own links and mentions (<https://example.org|label>,
                    # <@U123>). Stored as it came it was the only collected content that never went
                    # through sanitize_news_item(); read as HTML there, those links would be taken
                    # for tags and dropped. So it is stored the way the text of an e-mail is.
                    text = html.unescape(content)
                    news_item = NewsItemData(
                        uuid.uuid4(),
                        hashlib.sha256(for_hash.encode()).hexdigest(),
                        title,
                        html.escape(text),  # the review; sanitize_news_item() strips the markup and truncates it
                        url,
                        link,
                        published,
                        author,
                        dt.datetime.now(TZ),
                        text_to_simple_html(text, preformatted_text=True),
                        self.source.id,
                        [],
                    )
                    self.sanitize_news_item(news_item, self.source)
                    news_items.append(news_item)

            self.publish(news_items)

        except Exception as error:
            self.source.logger.exception(f"Collection failed: {error}")
