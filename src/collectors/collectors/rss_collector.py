"""RSS collector module."""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import http.client
import io
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import TYPE_CHECKING, ClassVar

import feedparser
import feedparser.http
from bs4 import BeautifulSoup
from shared.common import TZ, ignore_exceptions, read_bool_parameter, read_int_parameter, text_to_simple_html
from shared.config_collector import ConfigCollector
from shared.schema.news_item import NewsItemData
from shared.url_guard import BlockedUrlError, assert_collector_url, build_guarded_opener

from .base_collector import BaseCollector, allowed_targets, not_modified

if TYPE_CHECKING:
    from collections.abc import Callable
    from http.client import HTTPResponse

    from .base_collector import CollectedSource

# Seconds to wait for a feed; the request used to have no limit at all.
FEED_TIMEOUT = 60
# The same for an article a feed entry links to. Sources are collected one after another on a
# single thread: a server that took the connection and then said nothing stopped collection on
# the whole node.
ARTICLE_TIMEOUT = 60
# Seconds one download may take in all. The timeouts above only limit the wait for the next
# bytes, so a server sending a few at a time could still hold the thread for good.
MAX_DOWNLOAD_SECONDS = 300
# The most that is read of a feed and of an article, as sent and after decompression. A body
# without end, or a few kB that unpack to gigabytes, would use up the node's memory.
MAX_FEED_BYTES = 32 * 1024 * 1024
MAX_ARTICLE_BYTES = 16 * 1024 * 1024


class ResponseTooLargeError(Exception):
    """A response body larger than the collector reads."""


def read_limited(response: HTTPResponse, max_bytes: int) -> bytes:
    """Read a response body, giving up on one that is too large or takes too long.

    Args:
        response (HTTPResponse): The open response.
        max_bytes (int): The largest body that is read.

    Returns:
        (bytes): The body.

    Raises:
        ResponseTooLargeError: When the body is larger than ``max_bytes``.
        TimeoutError: When the body has not arrived within ``MAX_DOWNLOAD_SECONDS``, or the server
            stopped sending for longer than the timeout the response was opened with.
        http.client.IncompleteRead: When the connection closed before the length the server declared.
    """
    deadline = time.monotonic() + MAX_DOWNLOAD_SECONDS
    # read1() returns what one read from the socket gave, so the clock is looked at between them.
    read = getattr(response, "read1", response.read)
    body = bytearray()
    while chunk := read(64 * 1024):
        body += chunk
        if len(body) > max_bytes:
            msg = f"is larger than {max_bytes // (1024 * 1024)} MB"
            raise ResponseTooLargeError(msg)
        if time.monotonic() > deadline:
            msg = f"took longer than {MAX_DOWNLOAD_SECONDS} seconds"
            raise TimeoutError(msg)
    # read() without a size raises this by itself, reading in pieces does not: half an article
    # would be stored as if it were the whole one.
    missing = getattr(response, "length", None)
    if missing:
        raise http.client.IncompleteRead(bytes(body), missing)
    return bytes(body)


def gunzip_limited(body: bytes, max_bytes: int) -> bytes:
    """Decompress a gzip body, giving up on one that unpacks to more than is read.

    Args:
        body (bytes): The compressed body.
        max_bytes (int): The largest decompressed body that is kept.

    Returns:
        (bytes): The decompressed body.

    Raises:
        ResponseTooLargeError: When it unpacks to more than ``max_bytes``.
    """
    with gzip.GzipFile(fileobj=io.BytesIO(body)) as stream:
        unpacked = stream.read(max_bytes + 1)
    if len(unpacked) > max_bytes:
        msg = f"unpacks to more than {max_bytes // (1024 * 1024)} MB"
        raise ResponseTooLargeError(msg)
    return unpacked


class RSSCollector(BaseCollector):
    """RSS collector class.

    Arguments:
        BaseCollector: Base collector class.
    """

    collector_type = "RSS_COLLECTOR"
    config = ConfigCollector().get_config_by_type(collector_type)
    name = config.name
    description = config.description
    parameters = config.parameters

    news_items: ClassVar[list[NewsItemData]] = []

    def _scrape_content(self, url: str, title: str, count: int, feed: dict) -> str:
        """Scrape content from the given URL.

        Arguments:
            url (str): The URL to scrape content from.
            title (str): The title of the feed entry (for logging purposes).
            count (int): The current count of the feed entry (for logging purposes).
            feed (dict): The feed dictionary (for logging purposes).

        Returns:
            str: The scraped content as a string.
        """
        if not url:
            self.source.logger.debug(f"Skipping an empty link in feed entry '{title}'.")
        elif not url.startswith(("http://", "https://")):
            self.source.logger.debug(f"Skipping unsupported URL scheme in link: {url}")
        else:
            message = f"Visiting an article {count}/{len(feed['entries'])}: {url}"
            self.source.logger.info(message)
            try:
                request = urllib.request.Request(url)  # noqa: S310
                request.add_header("User-Agent", self.source.user_agent)

                with self.source.opener(request, timeout=ARTICLE_TIMEOUT) as response:
                    html = read_limited(response, MAX_ARTICLE_BYTES)
                if html:
                    soup = BeautifulSoup(html, features="html.parser")
                    # get all <p> tags text in body
                    content_html = [str(p) for p in soup.find_all("p")]
                    if not content_html:
                        # try to get all <pre> tags text in body
                        content_html = [str(pre) for pre in soup.find_all("pre")]
                    if not content_html:
                        # No tags we can quote, so take the page's text and wrap it in <pre>.
                        # Read it off the soup rather than the raw bytes: a page built from
                        # tags we do not quote is not plaintext, and its markup would now be
                        # escaped into the item instead of being swallowed by the parser.
                        plaintext = soup.get_text(separator="\n", strip=True)
                        return text_to_simple_html(plaintext, preformatted_text=True)
                    return "".join(content_html)

            except urllib.error.HTTPError as http_err:
                if http_err.code in [401, 429, 403]:
                    message = f"HTTP {http_err.code} {http_err.reason} for {url}. Skipping getting article content."
                    self.source.logger.warning(message)
                else:
                    self.source.logger.exception()

            except BlockedUrlError as blocked:
                self.source.logger.warning(f"{blocked}. Skipping getting article content.")

            except ResponseTooLargeError as too_large:
                self.source.logger.warning(f"The article at {url} {too_large}. Skipping getting article content.")

            except TimeoutError as timeout:
                self.source.logger.warning(f"The article at {url} did not arrive in time ({timeout}). Skipping getting article content.")

            except Exception:
                self.source.logger.exception("Fetch web content failed")
        return ""

    def __get_opener(self) -> Callable[..., HTTPResponse]:
        """Get the function this source fetches URLs with.

        Every URL it is given, and every redirect it follows, is checked by ``shared.url_guard``
        first: http(s) only, and no internal address unless the collectors node allows it.

        Returns:
            Callable: Used like ``urllib.request.urlopen``.
        """
        allowed = allowed_targets(self.source)
        if self.source.proxy_handler:
            return build_guarded_opener(self.source.proxy_handler, via_proxy=True, allowed=allowed)
        return build_guarded_opener(allowed=allowed)

    def __fetch_feed(self) -> dict | None:
        """Download the feed through the guarded opener and parse what came back.

        feedparser is handed the body, never the URL: given the URL it follows redirects on its
        own. And the body as a stream: text or bytes it tries as the name of a local file first,
        so a server answering with a path would have it read that file of the collectors node.
        """
        try:
            # Asked here too, so that something that is not a URL at all is refused the same way.
            assert_collector_url(self.source.url, via_proxy=bool(self.source.proxy_handler), allowed=allowed_targets(self.source))
            request = urllib.request.Request(self.source.url)  # noqa: S310 - http(s) only, checked above
            # The header feedparser itself would send, so servers keep answering with a feed.
            request.add_header("Accept", feedparser.http.ACCEPT_HEADER)
            # Without one configured, feedparser's own, as before (some sites refuse urllib's).
            request.add_header("User-Agent", self.source.user_agent or feedparser.USER_AGENT)
            with self.source.opener(request, timeout=FEED_TIMEOUT) as response:
                body = read_limited(response, MAX_FEED_BYTES)
                headers = {name.lower(): value for name, value in response.headers.items()}
            # Not asked for, but some servers compress anyway.
            if headers.pop("content-encoding", "").lower() == "gzip":
                body = gunzip_limited(body, MAX_FEED_BYTES)
            # The URL after redirects is what relative links in the feed are resolved against. A
            # Content-Location of the server's own is read against it: it may be relative, and
            # alone it would be no base at all.
            headers["content-location"] = urllib.parse.urljoin(response.geturl(), headers.get("content-location", ""))
            return feedparser.parse(io.BytesIO(body), response_headers=headers)
        except BlockedUrlError as blocked:
            self.source.logger.error(f"{blocked}. Skipping collection.")  # noqa: TRY400 - the reason is the message
            return None
        except ResponseTooLargeError as too_large:
            self.source.logger.error(f"The feed {too_large}. Skipping collection.")  # noqa: TRY400 - the reason is the message
            return None
        except Exception:
            self.source.logger.exception("Fetch feed failed")
            return None

    def __get_feed(self) -> dict | None:
        """Fetch the feed data, using proxy if provided, and check modification status.

        Returns:
            dict: The parsed feed data or an empty dictionary if not modified.
        """
        # Check if the feed has been modified since the last collection
        check_if_modified = read_bool_parameter("CHECK_IF_MODIFIED", default_value=True, object_dict=self.source)
        if check_if_modified and self.source.last_collected and not_modified(self.source):
            return None

        self.source.logger.debug(f"Fetching feed from URL: {self.source.url}")
        return self.__fetch_feed()

    @ignore_exceptions
    def collect(self) -> None:
        """Collect data from RSS or Atom feed."""
        self._initialize_source(self.source)
        feed = self.__get_feed()
        if not feed:
            return
        try:
            self.source.logger.debug(f"Feed returned {len(feed['entries'])} entries.")
            links_limit = read_int_parameter("LINKS_LIMIT", 0, self.source)
            news_items = self._process_feed_entries(feed, links_limit)
            self.publish(news_items)
        except Exception:
            self.source.logger.exception("Collection failed")

    def _initialize_source(self, source: CollectedSource) -> None:
        self.source = source
        super()._initialize_source(source)
        # Without the blanks a pasted URL may come with: the URL check refuses white space.
        source.url = (source.param_key_values["FEED_URL"] or "").strip()
        if not source.url:
            source.logger.error("Feed URL is not set. Skipping collection.")
            return
        source.user_agent = source.param_key_values["USER_AGENT"]
        source.proxy = source.param_key_values["PROXY_SERVER"]
        source.parsed_proxy = self.get_parsed_proxy()
        source.proxy_handler = self.get_proxy_handler(source.parsed_proxy) if source.parsed_proxy else None
        source.opener = self.__get_opener()
        if source.user_agent:
            source.logger.info(f"Requesting feed URL: {source.url} (User-Agent: {source.user_agent})")
        else:
            source.logger.info(f"Requesting feed URL: {source.url}")

    def _process_feed_entries(self, feed: dict, links_limit: int) -> list[NewsItemData]:
        news_items = []
        for count, feed_entry in enumerate(feed["entries"], 1):
            news_item = self._create_news_item(feed_entry, count, feed)
            news_item = self.sanitize_news_item(news_item, self.source)
            news_item.print_news_item(self.source.logger)
            news_items.append(news_item)
            if links_limit > 0 and count >= links_limit:
                self.source.logger.debug(f"Limit for article links ({links_limit}) has been reached.")
                break
        return news_items

    def _create_news_item(self, feed_entry: dict, count: int, feed: dict) -> NewsItemData:
        author = feed_entry.get("author", "")
        title = feed_entry.get("title", "")
        published = feed_entry.get("published", "")
        published_parsed = feed_entry.get("published_parsed", "")
        # Read without feedparser's deprecated updated->published fallback: an entry without these
        # dates would get its `published` ones, which _resolve_date tries first anyway.
        updated = dict.get(feed_entry, "updated", "")
        updated_parsed = dict.get(feed_entry, "updated_parsed", "")
        summary = feed_entry.get("summary", "")
        content_rss = feed_entry.get("content", "")
        link_for_article = feed_entry.get("link", "")
        review, content = self._get_review_and_content(summary, content_rss)
        if read_bool_parameter("PREFER_SCRAPING", default_value=False, object_dict=self.source) or (
            content in ["", None] and summary in ["", None]
        ):
            html_content = self._scrape_content(link_for_article, title, count, feed)
            if len(html_content) > len(summary):
                self.source.logger.debug("Using web text for content")
                content = html_content
        review, content = self._resolve_review_content(summary, content)
        if not read_bool_parameter("PREFER_SCRAPING", default_value=False, object_dict=self.source) and content:
            content = text_to_simple_html(content, preformatted_text=False)
        date = self._resolve_date(published_parsed, updated_parsed, published, updated)
        for_hash = author + title + link_for_article
        return NewsItemData(
            uuid.uuid4(),
            hashlib.sha256(for_hash.encode()).hexdigest(),
            title,
            review,
            self.source.url,
            link_for_article,
            date,
            author,
            dt.datetime.now(TZ),
            content,
            self.source.id,
            [],
        )

    def _get_review_and_content(self, summary: str, content_rss: list[dict]) -> tuple[str, str]:
        review = summary or ""
        content = ""
        if content_rss:
            content = content_rss[0].get("value", "")
        return review, content

    def _resolve_review_content(self, summary: str, content: str) -> tuple[str, str]:
        if summary and not content:
            self.source.logger.debug("Using review for content")
            return summary, summary
        if not summary and content:
            self.source.logger.debug("Using content for review")
            return content, content
        return summary, content

    def _resolve_date(self, published_parsed: tuple, updated_parsed: tuple, published: str, updated: str) -> str:
        # feedparser hands out the parsed dates in UTC. `published` is shown as it is written, and
        # the other collectors write local time: labelled local without converting, a feed's
        # dates read an hour or two early wherever local time is ahead of UTC.
        if published_parsed:
            self.source.logger.debug("Using parsed 'published' date")
            return dt.datetime(*published_parsed[:6], tzinfo=dt.UTC).astimezone(TZ).strftime("%d.%m.%Y - %H:%M")
        if updated_parsed:
            self.source.logger.debug("Using parsed 'updated' date")
            return dt.datetime(*updated_parsed[:6], tzinfo=dt.UTC).astimezone(TZ).strftime("%d.%m.%Y - %H:%M")
        if published:
            self.source.logger.debug("Using 'published' date")
            return published
        if updated:
            self.source.logger.debug("Using 'updated' date")
            return updated
        return ""
