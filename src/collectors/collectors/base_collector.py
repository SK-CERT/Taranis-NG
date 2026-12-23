"""Module for Base collector."""

import datetime as dt
import hashlib
import http.client
import json
import ssl
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from http import HTTPStatus
from typing import Any, ClassVar, Protocol
from urllib.parse import ParseResult, urlparse

import socks
from dateutil.parser import parse as date_parse
from remote.core_api import CoreApi
from shared.attribute_extraction import ExtractionRule, extract_attributes
from shared.common import TZ, sanitize_content_html, smart_truncate, strip_html
from shared.log import TaranisLogger
from shared.log_manager import create_logger, logger
from shared.schema import collector, news_item, osint_source
from shared.schema.news_item import NewsItemData
from shared.time_manager import SchedulerManager
from shared.url_guard import BlockedUrlError
from sockshandler import SocksiPyHandler


class CollectedSource(Protocol):
    """An OSINT source as the collectors use it, with what its collector attaches to it for the run.

    The object is a ``shared.schema.osint_source.OSINTSource`` (see ``load_sources``).
    """

    id: str
    name: str
    enabled: bool
    param_key_values: dict[str, str]
    word_lists: list
    last_collected: dt.datetime | None
    last_error_message: str | None
    # Set by load_sources.
    allowed_private_targets: str
    # Set by _initialize_source.
    log_prefix: str
    logger: TaranisLogger
    # Set by each collector from the source's parameters.
    url: str
    user_agent: str
    proxy: str
    parsed_proxy: ParseResult | None
    proxy_handler: urllib.request.BaseHandler | None
    opener: Callable[..., Any]
    resurface_new_versions: bool


class BaseCollector:
    """Base abstract type for all collectors.

    Attributes:
        collector_type (str): The type of the collector.
        name (str): The name of the collector.
        description (str): The description of the collector.
        parameters (list): A list of parameters for the collector.
    """

    collector_type = "BASE_COLLECTOR"
    name = "Base Collector"
    description = "Base abstract type for all collectors"
    parameters: ClassVar[list] = []

    # Attribute extraction rules are cached on the class, not the instance, and
    # deliberately so: `run_collector` builds a throwaway `self.__class__()` for every
    # collection, so anything cached per instance by `refresh()` is invisible to the
    # object that actually publishes. They are global configuration shared by every
    # collector, so one cache for all of them is also the honest model.
    #
    # Each entry pairs a rule with the ids of the sources it is limited to, or None when it
    # applies everywhere. One list, swapped in a single assignment, so a reader never pairs a
    # rule with a scope from another fetch. A failed fetch keeps the previous set rather than
    # silently dropping extraction until the next one succeeds.
    #
    # Core does not push rule edits, so the set is re-read once it is older than
    # ATTRIBUTE_EXTRACTION_RULES_MAX_AGE seconds, as well as on every refresh.
    ATTRIBUTE_EXTRACTION_RULES_MAX_AGE = 60
    attribute_extraction_rules: ClassVar[list[tuple[ExtractionRule, frozenset[str] | None]]] = []
    _attribute_extraction_rules_fetched_at: ClassVar[float | None] = None
    _attribute_extraction_rules_guard: ClassVar[threading.Lock] = threading.Lock()
    # Ids of the sources being collected right now, shared by every collector type: source ids are
    # unique, and one registry means a scheduled run and an on-demand run cannot both start the
    # same source. This is the guarantee that a source is never collected twice at once - two
    # concurrent runs mean two browsers, two tor processes and duplicated news items.
    _running_sources: ClassVar[set[str]] = set()
    _running_guard: ClassVar[threading.Lock] = threading.Lock()

    # The most bytes of news items sent to core in one request. Core refuses a body over its limit
    # (TARANIS_NG_MAX_CONTENT_LENGTH, 100 MB by default) and stores nothing of it. A run has no limit of
    # its own: an e-mail source can send a whole mailbox, attachments included.
    MAX_REQUEST_BYTES = 20 * 1024 * 1024

    def __init__(self) -> None:
        """Initialize the BaseCollector object."""
        self.osint_sources = []
        # The source a run collects: set on the per-run instance (see _do_run), never on this one.
        self.source: CollectedSource
        # Held for the whole of refresh(), so two refreshes cannot interleave cancelling and
        # rescheduling each other's jobs. A bulk save sends several refresh requests in a row.
        self._refresh_guard = threading.Lock()

    @classmethod
    def _try_begin_run(cls, source_id: str) -> bool:
        """Claim a source for collection, if nothing else is collecting it.

        Args:
            source_id (str): The id of the source about to be collected.

        Returns:
            (bool): True when the caller took the claim and must call _end_run afterwards.
        """
        with cls._running_guard:
            if source_id in cls._running_sources:
                return False
            cls._running_sources.add(source_id)
            return True

    @classmethod
    def _end_run(cls, source_id: str) -> None:
        """Release a source claimed by _try_begin_run.

        Args:
            source_id (str): The id of the source that finished collecting.
        """
        with cls._running_guard:
            cls._running_sources.discard(source_id)

    @classmethod
    def is_running(cls, source_id: str) -> bool:
        """Report whether a source is being collected right now.

        Args:
            source_id (str): The id of the source.

        Returns:
            (bool): True while a run holds the claim.
        """
        with cls._running_guard:
            return source_id in cls._running_sources

    @property
    def type(self) -> str:
        """Alias for ``collector_type``."""
        return self.collector_type

    def get_info(self) -> dict:
        """Get information about the collector.

        Returns:
            (dict): A dictionary containing information about the collector.
        """
        info_schema = collector.CollectorSchema()
        return info_schema.dump(self)

    @staticmethod
    def update_last_attempt(source: CollectedSource) -> None:
        """Update the last attempt for a source.

        Args:
            source: The source object.
        """
        response, status_code = CoreApi.update_source_last_attempt(source.id)
        if status_code != HTTPStatus.OK:
            source.logger.error(
                f"Update last attempt failed, Code: {status_code}{', response: ' + str(response) if response is not None else ''}",
            )

    @staticmethod
    def update_last_error_message(source: CollectedSource) -> None:
        """Update the last error message for a source.

        Args:
            source: The source object.
        """
        response, status_code = CoreApi.update_source_last_error_message(source.id, source.logger.stored_message)
        if status_code != HTTPStatus.OK:
            source.logger.error(
                f"Update last error message failed, Code: {status_code}{', response: ' + str(response) if response is not None else ''}",
            )

    @staticmethod
    def history(interval: str) -> dt.datetime:
        """Calculate the limit for retrieving historical data based on the given interval.

        Args:
            interval (str): The interval for retrieving historical data. It can be a time unit
              (e.g., '1d' for 1 day, '1w' for 1 week) or a number of minutes.

        Returns:
            limit (datetime.datetime): The limit for retrieving historical data.
        """
        minute = 60
        if interval[0].isdigit() and ":" in interval:
            limit = dt.datetime.now(TZ) - dt.timedelta(days=1)
        elif interval[0].isalpha():
            limit = dt.datetime.now(TZ) - dt.timedelta(weeks=1)
        elif int(interval) > minute:
            hours = int(interval) // minute
            minutes = int(interval) - hours * minute
            limit = dt.datetime.now(TZ) - dt.timedelta(days=0, hours=hours, minutes=minutes)
        else:
            limit = dt.datetime.now(TZ) - dt.timedelta(days=0, hours=0, minutes=int(interval))

        return limit

    @staticmethod
    def filter_by_word_list(news_items: list, source: CollectedSource) -> list:
        """Filter the given news_items based on the word lists defined in the source.

        Parameters:
            news_items (list): A list of news items to be filtered.
            source (object): The source object containing word lists.

        Returns:
            news_items (list): A filtered list of news items based on the word lists. If no word lists are defined,
              the original list is returned.
        """
        if source.word_lists:
            one_word_list = set()

            for word_list in source.word_lists:
                if word_list.use_for_stop_words is False:
                    for category in word_list.categories:
                        for entry in category.entries:
                            one_word_list.add(entry.value.lower())

            filtered_news_items = []
            if one_word_list:
                for item in news_items:
                    for word in one_word_list:
                        if word in item.title.lower() or word in item.review.lower() or word in item.content.lower():
                            filtered_news_items.append(item)
                            break

                return filtered_news_items
            return news_items
        return news_items

    @classmethod
    def sanitize_news_item(cls, news_item: NewsItemData, source: CollectedSource) -> NewsItemData:
        """Sanitize the given news_item by setting default values for any missing attributes.

        Args:
            news_item (NewsItemData): The news item to be sanitized.
            source: The source of the news item.

        Returns:
            news_item (NewsItemData): A sanitized news item with default values for missing attributes.
        """
        # Set default values for missing attributes
        defaults = {
            "id": uuid.uuid4(),
            "title": "",
            "review": "",
            "source": "",
            "link": "",
            "author": "",
            "content": "",
            "published": dt.datetime.now(TZ),
            "collected": dt.datetime.now(TZ),
            "osint_source_id": source.id,
            "attributes": [],
        }
        for attr, default in defaults.items():
            if getattr(news_item, attr, None) is None:
                setattr(news_item, attr, default)

        if getattr(news_item, "hash", None) is None:
            for_hash = news_item.author + news_item.title + news_item.link
            news_item.hash = hashlib.sha256(for_hash.encode()).hexdigest()

        news_item.title = smart_truncate(strip_html(news_item.title), 200)
        news_item.review = smart_truncate(strip_html(news_item.review))
        # The article's own URL is the base for its links; sources collected as a single page
        # carry the index URL as their link, which is the right base for that markup too.
        base_url = news_item.link or getattr(source, "url", "")
        news_item.content = sanitize_content_html(news_item.content, base_url)
        news_item.author = strip_html(news_item.author)
        return news_item

    @classmethod
    def _split_by_size(cls, items: list[dict]) -> list[list[dict]]:
        """Split news items into the requests they are sent to core in, in their order.

        Args:
            items (list[dict]): The news items, ready to be sent.

        Returns:
            (list[list[dict]]): The items of each request, at most MAX_REQUEST_BYTES in one. An item
                larger than that has a request of its own, so that only it is lost if core refuses it.
        """
        requests: list[list[dict]] = [[]]
        size = 0
        for item in items:
            # As requests writes it: ASCII only, so one character is one byte. Two for the separator.
            item_size = len(json.dumps(item)) + 2
            if requests[-1] and size + item_size > cls.MAX_REQUEST_BYTES:
                requests.append([])
                size = 0
            requests[-1].append(item)
            size += item_size
        return requests

    def publish(self, news_items: list) -> object:
        """Publish the collected news items to the CoreApi, in as many requests as their size takes.

        A request that fails does not keep the others from being sent.

        Args:
            news_items (list): A list of news items to be published.

        Returns:
            (object): What CoreApi.add_news_items answered - the HTTP status on a response, an
                error tuple when the request failed (HTTPStatus.GATEWAY_TIMEOUT when core did
                not answer in time, and may still store the items). With several requests, the
                first answer that is not HTTPStatus.OK. Collectors that track what they have
                published compare it with HTTPStatus.OK; the others ignore it.
        """
        self.source.logger.debug(f"Collected {len(news_items)} news items")
        filtered_news_items = self.filter_by_word_list(news_items, self.source)
        filtered_news_items = self.extract_attributes(filtered_news_items, self.source)
        news_items_schema = news_item.NewsItemDataSchema(many=True)
        answers = [CoreApi.add_news_items(items) for items in self._split_by_size(news_items_schema.dump(filtered_news_items))]
        return next((answer for answer in answers if answer != HTTPStatus.OK), answers[0])

    def refresh_attribute_extraction_rules(self) -> None:
        """Re-read the attribute extraction rules from core.

        Core leaves disabled rules out, so an empty list means nothing is extracted. A failed
        fetch leaves the previous rules in place: losing extraction is better than stopping
        collection, and a transient error should not silently change behaviour.
        """
        # Stamped before the fetch, success or not, so a core outage costs one attempt per
        # max age rather than one per published batch.
        BaseCollector._attribute_extraction_rules_fetched_at = time.monotonic()
        response, code = CoreApi.get_attribute_extraction_rules()
        if code != HTTPStatus.OK or not isinstance(response, dict):
            logger.warning(f"{self.name}: attribute extraction rules not received (code {code}); keeping the previous set")
            return

        items = response.get("items") or []
        # A scoped rule arrives with the ids of the sources it covers, resolved by core from
        # group membership: the sources a collector receives do not say which groups they are in.
        # Assigned on BaseCollector rather than on self: `self.x = ...` would create an
        # instance attribute shadowing the class one, and the throwaway runner in
        # `run_collector` would never see it.
        BaseCollector.attribute_extraction_rules = [
            (ExtractionRule.from_dict(item), frozenset(item.get("osint_source_ids") or []) if item.get("osint_source_groups") else None)
            for item in items
        ]
        logger.debug(f"{self.name}: {len(items)} attribute extraction rules loaded")

    def _refresh_stale_attribute_extraction_rules(self) -> None:
        """Re-read the rules when the cached set is older than the max age.

        The guard makes concurrent publishers share one fetch: the first one re-reads, the
        others find a fresh stamp once they get the lock.
        """
        with BaseCollector._attribute_extraction_rules_guard:
            fetched_at = BaseCollector._attribute_extraction_rules_fetched_at
            if fetched_at is None or time.monotonic() - fetched_at >= self.ATTRIBUTE_EXTRACTION_RULES_MAX_AGE:
                self.refresh_attribute_extraction_rules()

    def extract_attributes(self, news_items: list, source: CollectedSource) -> list:
        """Attach attributes found in each item's text.

        Runs here, in the collector, because this is where the text arrives - rather than
        later from a bot polling core for items it has already stored.

        Args:
            news_items (list): The items about to be published.
            source (object): The OSINT source they came from.

        Returns:
            list: The same items, with any found attributes appended.
        """
        self._refresh_stale_attribute_extraction_rules()
        source_id = getattr(source, "id", None)
        rules = [rule for rule, source_ids in self.attribute_extraction_rules if source_ids is None or source_id in source_ids]
        if not rules:
            return news_items

        source_logger = getattr(source, "logger", logger)
        total = 0
        for item in news_items:
            try:
                existing = {(attribute.key, attribute.value) for attribute in (item.attributes or [])}
                for key, value in extract_attributes(
                    getattr(item, "title", ""),
                    getattr(item, "review", ""),
                    getattr(item, "content", ""),
                    rules,
                    logger=source_logger,
                ):
                    if (key, value) not in existing:
                        existing.add((key, value))
                        item.attributes.append(news_item.NewsItemAttribute(key, value, "", ""))
                        total += 1
            except Exception as error:
                # One item must not cost the whole batch.
                source_logger.exception(f"Attribute extraction failed for a news item: {error}")

        if total:
            source_logger.debug(f"Attribute extraction added {total} attribute(s) across {len(news_items)} item(s)")
        return news_items

    @property
    def _collector_tag(self) -> str:
        """Scheduler tag owning every job this collector registers."""
        return f"collector:{self.collector_type}"

    def refresh(self, *, collect_now: bool = True) -> None:
        """Reload the OSINT sources for the collector and rebuild their schedule.

        Args:
            collect_now (bool): Whether to collect every source straight away, as well as
                scheduling it. True on startup, so a fresh collector fills up. False when the
                refresh only exists to apply a configuration change: core asks for one on every
                source edit, and collecting every source of the type each time is a lot of work
                for a change that may affect one of them.
        """
        with self._refresh_guard:
            self._refresh(collect_now=collect_now)

    def _refresh(self, *, collect_now: bool) -> None:
        logger.info(f"Core API requested a refresh of OSINT sources for {self.name}...")

        self.refresh_attribute_extraction_rules()
        response, code = CoreApi.get_osint_sources(self.collector_type)
        try:
            if code != HTTPStatus.OK or response is None:
                logger.error(f"OSINT sources not received, Code: {code}{', response: ' + str(response) if response is not None else ''}")
                # Leave the existing sources and their schedule alone: a temporary core outage
                # must not tear down a working collector.
                return

            self.osint_sources = load_sources(response)
            logger.debug(f"{self.name}: {len(self.osint_sources)} sources loaded")

            # Drop the jobs registered by the previous refresh before registering new ones.
            # Without this every refresh left its jobs behind, so a source ended up scheduled -
            # and collected - once per refresh that had ever run.
            SchedulerManager.cancel_jobs_by_tag(self._collector_tag)

            for source in self.osint_sources:
                # Two separate reasons a source is not collected, reported separately so the log
                # says which one applies. Switched off is a deliberate choice by an operator; no
                # interval is a configuration gap.
                if not getattr(source, "enabled", True):
                    logger.info(f"{self.name} '{getattr(source, 'name', '')}': Switched off")
                    continue
                interval = source.param_key_values["REFRESH_INTERVAL"]
                if interval in ["", "0"]:
                    logger.info(f"{self.name} '{getattr(source, 'name', '')}': Disabled")
                    continue
                if collect_now:
                    self.run_collector(source)
                self._schedule_source(source, interval)
        except Exception as error:
            logger.exception(f"Refreshing of sources failed: {error}")

    def _initialize_source(self, source: CollectedSource) -> None:
        source.last_error_message = None
        source.log_prefix = f"{self.name} '{source.name}'"
        source.logger = create_logger(log_prefix=source.log_prefix)
        source.logger.stored_message_levels = ["error", "exception", "warning", "critical"]

    def _source_logger(self, source: CollectedSource) -> TaranisLogger:
        """Return the source's logger, or the module logger when it has not been initialized yet.

        A source only gets its own logger once a run starts, but scheduling happens before that.

        Args:
            source: The source object.

        Returns:
            (TaranisLogger): A logger safe to write to.
        """
        return getattr(source, "logger", None) or logger

    def _schedule_source(self, source: CollectedSource, interval: str) -> None:
        # Tagged by collector and by source, so refresh() can drop this collector's jobs and a
        # single source's job can be found again without keeping a registry in sync.
        tags = (self._collector_tag, f"source:{source.id}")

        # run task every day at XY
        if interval[0].isdigit() and ":" in interval:
            SchedulerManager.schedule_job_every_day(interval, self.run_collector, source.name, source, tags=tags)
            return

        # run task at a specific day (XY, ZZ:ZZ:ZZ)
        if interval[0].isalpha():
            try:
                day, at = [x.strip() for x in interval.split(",", 1)]
            except ValueError:
                self._source_logger(source).warning(f"Invalid interval format: {interval}")
                return
            day_map = {
                "Monday": SchedulerManager.schedule_job_on_monday,
                "Tuesday": SchedulerManager.schedule_job_on_tuesday,
                "Wednesday": SchedulerManager.schedule_job_on_wednesday,
                "Thursday": SchedulerManager.schedule_job_on_thursday,
                "Friday": SchedulerManager.schedule_job_on_friday,
                "Saturday": SchedulerManager.schedule_job_on_saturday,
                "Sunday": SchedulerManager.schedule_job_on_sunday,
            }
            schedule_func = day_map.get(day)
            if schedule_func:
                schedule_func(at, self.run_collector, source.name, source, tags=tags)
            else:
                self._source_logger(source).warning(f"Unknown day for scheduling: {day}")
            return

        # run task every XY minutes
        try:
            minutes = int(interval)
            SchedulerManager.schedule_job_minutes(minutes, self.run_collector, source.name, source, tags=tags)
        except Exception:
            self._source_logger(source).warning(f"Invalid interval value: {interval}")

    def get_proxy_handler(self, proxy: ParseResult) -> urllib.request.BaseHandler | None:
        """Get the proxy handler for the collector.

        Args:
            proxy: The source's proxy, as get_parsed_proxy() read it.

        Returns:
            (urllib.request.BaseHandler | None): The proxy handler for the collector.
        """
        if proxy.scheme in ["http", "https"]:
            return urllib.request.ProxyHandler(
                {
                    "http": f"{proxy.scheme}://{proxy.hostname}:{proxy.port}",
                    "https": f"{proxy.scheme}://{proxy.hostname}:{proxy.port}",
                },
            )
        if proxy.scheme in ["socks4", "socks5"]:
            socks_type = socks.SOCKS5 if proxy.scheme == "socks5" else socks.SOCKS4
            return SocksiPyHandler(socks_type, proxy.hostname, int(proxy.port))
        self.source.logger.warning(f"Invalid proxy server: {self.source.proxy}. Not using proxy.")
        return None

    def get_parsed_proxy(self) -> ParseResult | None:
        """Get the parsed proxy URL for the collector.

        Returns:
            (urlparse object): The parsed proxy URL for the collector.
        """
        if self.source.proxy in [None, ""] or self.source.proxy.lower() == "none":
            return None
        parsed_proxy = urlparse(self.source.proxy)
        if parsed_proxy.scheme in ["http", "https", "socks4", "socks5"]:
            self.source.logger.debug(f"Using {parsed_proxy.scheme} proxy: {parsed_proxy.hostname}:{parsed_proxy.port}")
            return parsed_proxy
        self.source.logger.warning(f"Invalid proxy server: {self.source.proxy}. Not using proxy.")
        return None

    def _do_run(self, source: CollectedSource) -> None:
        """Collect one source. The caller must already hold the run claim for it.

        The source is initialized on the per-run collector instance, never on the shared one: some
        collectors keep the source on self, so initializing on the singleton would let two runs
        overwrite each other's source.

        Args:
            source: The source to collect data from.
        """
        runner = self.__class__()  # get right type of collector
        runner._initialize_source(source)  # noqa: SLF001
        source.logger.info("Start")
        self.update_last_attempt(source)
        runner.source = source
        runner.collect()
        source.logger.info("End")
        self.update_last_error_message(source)

    def run_collector(self, source: CollectedSource) -> None:
        """Run the collector on the given source, unless it is already being collected.

        This is what the scheduler calls, so the claim covers scheduled runs as well as on-demand
        ones and the two can never overlap on the same source.

        Args:
            source: The source to collect data from.
        """
        if not self._try_begin_run(source.id):
            logger.warning(f"{self.name} '{getattr(source, 'name', '')}': still collecting, skipping this run")
            return
        try:
            self._do_run(source)
        finally:
            self._end_run(source.id)

    def collect_source_now(self, source_id: str) -> tuple[dict, HTTPStatus]:
        """Collect a single source on demand, without waiting for its schedule.

        Returns as soon as the run has been handed to a thread, because a run can take minutes.
        The claim is taken here rather than in the thread, so the answer says truthfully whether
        this call started a run.

        Args:
            source_id (str): The id of the source to collect.

        Returns:
            (dict, HTTPStatus): 202 when a run was started, 404 when the source is unknown to
                this collector, 409 when it is already being collected.
        """
        source = next((s for s in self.osint_sources if s.id == source_id), None)
        if source is None:
            # The source may have been created since the last refresh.
            self._reload_sources()
            source = next((s for s in self.osint_sources if s.id == source_id), None)
        if source is None:
            return {"error": "OSINT source not found"}, HTTPStatus.NOT_FOUND

        if not getattr(source, "enabled", True):
            return {"error": "OSINT source is switched off"}, HTTPStatus.CONFLICT

        if not self._try_begin_run(source_id):
            return {"error": "already collecting"}, HTTPStatus.CONFLICT

        def run() -> None:
            try:
                self._do_run(source)
            finally:
                self._end_run(source_id)

        threading.Thread(target=run, daemon=True).start()
        return {"started": True}, HTTPStatus.ACCEPTED

    def next_run_by_source(self) -> dict[str, str]:
        """When each of this collector's sources is next due, as ISO timestamps.

        Read from the scheduler rather than recomputed: an interval can be a number of minutes, a
        daily time or a weekday and time, and the scheduler is also the only thing that knows how
        far behind it is running.

        Returns:
            (dict): Source id to ISO 8601 timestamp, for sources that are actually scheduled.
        """
        due = {}
        for source in self.osint_sources:
            jobs = SchedulerManager.get_jobs_by_tag(f"source:{source.id}")
            next_run = min((job.next_run for job in jobs if job.next_run), default=None)
            if next_run is not None:
                due[source.id] = next_run.isoformat()
        return due

    def _reload_sources(self) -> None:
        """Re-read the sources from core without collecting or rescheduling anything."""
        response, code = CoreApi.get_osint_sources(self.collector_type)
        if code != HTTPStatus.OK or response is None:
            logger.error(f"{self.name}: OSINT sources not received, Code: {code}")
            return
        self.osint_sources = load_sources(response)

    def initialize(self) -> None:
        """Initialize the collector."""
        self.refresh()


def load_sources(response: list[dict]) -> list:
    """Build the source objects from what core sent, each with what its node may fetch internally.

    Core sends ``allowed_private_targets`` (the collectors node's setting, see
    ``shared.url_guard``) with every source. It is taken from the answer as it came, not through
    the source schema, which the source form shares. An older core does not send it: nothing
    internal is fetched then.

    Args:
        response (list[dict]): The sources as core answered.

    Returns:
        (list): The source objects, in the same order.
    """
    sources = osint_source.OSINTSourceSchema(many=True).load(response)
    for source, raw in zip(sources, response, strict=True):
        allowed = raw.get("allowed_private_targets") if isinstance(raw, dict) else None
        source.allowed_private_targets = allowed if isinstance(allowed, str) else ""
    return sources


def allowed_targets(source: CollectedSource) -> str:
    """Return the internal targets the source's node may fetch ("" when core named none)."""
    return getattr(source, "allowed_private_targets", "") or ""


def not_modified(source: CollectedSource) -> bool:
    """Check if the content has been modified since the given date using the If-Modified-Since and Last-Modified headers."""
    if source.last_collected.tzinfo is None:
        source.last_collected = source.last_collected.replace(tzinfo=TZ)
    # The header is in GMT. Local time written out and labelled GMT is an hour or two ahead where
    # local time is ahead of UTC, and what a server changed in that time was never collected.
    last_collected_str = source.last_collected.astimezone(dt.UTC).strftime("%a, %d %b %Y %H:%M:%S GMT")
    headers = {"If-Modified-Since": last_collected_str}
    if source.user_agent:
        headers["User-Agent"] = source.user_agent
    request = urllib.request.Request(source.url, method="HEAD", headers=headers)  # noqa: S310
    log_prefix = "Check-if-modified:"
    last_collected_str_fmt = source.last_collected.strftime("%Y-%m-%d %H:%M")
    try:
        with source.opener(request, timeout=5) as response:
            return _not_modified_response(source, response, log_prefix, last_collected_str_fmt)
    except urllib.error.HTTPError as http_error:
        return _not_modified_http_error(source, http_error, log_prefix, last_collected_str_fmt)
    except BlockedUrlError:
        # Not asked; the collection that follows refuses the URL and says why.
        return False
    except TimeoutError:
        source.logger.debug(f"{log_prefix} Request timed out for {request.full_url}")
        return False
    except urllib.error.URLError as url_error:
        if isinstance(url_error.reason, ssl.SSLError):
            # Only a shortcut: the collection that follows checks the certificate as the source
            # says (a web source may ignore TLS errors) and reports it there if it must.
            source.logger.debug(f"{log_prefix} Not checked, TLS error: {url_error.reason}")
            return False
        source.logger.exception(f"{log_prefix} An error occurred")
        return False
    except Exception:
        source.logger.exception(f"{log_prefix} An error occurred")
        return False


def _not_modified_response(source: CollectedSource, response: http.client.HTTPResponse, log_prefix: str, last_collected_str_fmt: str) -> bool:
    last_modified = response.headers.get("Last-Modified")
    if response.status == HTTPStatus.NOT_MODIFIED:
        source.logger.debug(f"{log_prefix} NOT modified since {last_collected_str_fmt}")
        return True
    if last_modified:
        last_modified_dt = date_parse(last_modified)
        last_modified_str = last_modified_dt.strftime("%Y-%m-%d %H:%M")
        if source.last_collected >= last_modified_dt:
            source.logger.debug(f"{log_prefix} NOT modified since {last_collected_str_fmt} (Last-Modified: {last_modified_str})")
            return True
        source.logger.debug(f"{log_prefix} YES, modified since {last_collected_str_fmt} (Last-Modified: {last_modified_str})")
        return False
    source.logger.debug(f"{log_prefix} Unable to determine modification since {last_collected_str_fmt} (Last-Modified: not received)")
    return False


def _not_modified_http_error(
    source: CollectedSource,
    http_error: urllib.error.HTTPError,
    log_prefix: str,
    last_collected_str_fmt: str,
) -> bool:
    if http_error.code == HTTPStatus.NOT_MODIFIED:
        source.logger.debug(f"{log_prefix} NOT modified since {last_collected_str_fmt}")
        return True
    if http_error.code in [HTTPStatus.UNAUTHORIZED, HTTPStatus.TOO_MANY_REQUESTS, HTTPStatus.FORBIDDEN]:
        source.logger.info(f"{log_prefix} HTTP {http_error.code} {http_error.reason} for {source.url}. Continuing...")
        return False
    # The only caller is inside `except urllib.error.HTTPError`, so there is a live
    # exception here and .exception() logs its traceback. Ruff cannot see across the
    # call boundary, hence the suppression.
    source.logger.exception(f"{log_prefix} HTTP error occurred")  # noqa: LOG004
    return False
