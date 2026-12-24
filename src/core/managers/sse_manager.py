"""Implement SSE functionality."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from flask import Flask
    from shared.time_manager import SchedulerManager

import re
from datetime import datetime

from managers.cache_manager import redis_client
from managers.content_language import is_language
from model.remote import RemoteAccess
from shared.common import TZ
from shared.log_manager import logger
from sse.sse import SSE

# Field locks live in Redis rather than in this process. They used to be a plain dict on the
# manager, which meant every gunicorn worker kept its own copy: a client asking for the
# current locks was served by an arbitrary worker and got an arbitrary subset of them, and
# the sweeper only ever expired the locks its own worker happened to hold.
#
# A lock is one field of the hash `report_item_locks:<report_item_id>` holding
# "<user_id>:<epoch_seconds>". Freshness comes from that timestamp instead of a per-field TTL
# (Redis only offers those from 7.4), while the hash itself expires so abandoned report items
# do not pile up.
LOCK_KEY_PREFIX = "report_item_locks:"
LOCK_TTL_SECONDS = 60
LOCK_KEY_TTL_SECONDS = 300

# Take the lock unless somebody else holds a fresh one. Returns 1 when it was newly acquired,
# 2 when the caller already held it (only refreshed, nothing to announce), 0 when refused.
LOCK_ACQUIRE_SCRIPT = """
local entry = redis.call('HGET', KEYS[1], ARGV[1])
local acquired = 1
if entry then
    local owner, ts = string.match(entry, '^(-?%d+):(%d+)$')
    if owner and (tonumber(ARGV[3]) - tonumber(ts)) < tonumber(ARGV[4]) then
        if owner ~= ARGV[2] then
            return 0
        end
        acquired = 2
    end
end
redis.call('HSET', KEYS[1], ARGV[1], ARGV[2] .. ':' .. ARGV[3])
redis.call('EXPIRE', KEYS[1], ARGV[5])
return acquired
"""

# Release the lock only if the caller still owns it, so a late unlock cannot drop somebody
# else's lock that was granted after this one expired.
LOCK_RELEASE_SCRIPT = """
local entry = redis.call('HGET', KEYS[1], ARGV[1])
if entry then
    local owner = string.match(entry, '^(-?%d+):')
    if owner == ARGV[2] then
        redis.call('HDEL', KEYS[1], ARGV[1])
        return 1
    end
end
return 0
"""

# Push the expiry of a lock the caller owns further out while they keep typing.
LOCK_HOLD_SCRIPT = """
local entry = redis.call('HGET', KEYS[1], ARGV[1])
if entry then
    local owner = string.match(entry, '^(-?%d+):')
    if owner == ARGV[2] then
        redis.call('HSET', KEYS[1], ARGV[1], ARGV[2] .. ':' .. ARGV[3])
        redis.call('EXPIRE', KEYS[1], ARGV[4])
        return 1
    end
end
return 0
"""


# What a live-update event may carry.
#
# Every client of the stream gets every event - users of any permission, bots nodes, remote nodes -
# and an event over sse.MAX_EVENT_BYTES is not sent at all. So an event is built here from typed,
# bounded values only: ids and counters as ints, flags as booleans, language codes, field keys and
# capped lists of those. They tell a client what to read again through the API, where the ACLs
# apply. What a request held under a known key (a new value, a title, any text) never rides along.

# The largest id or counter an event carries: what an integer column holds.
EVENT_INT_MAX = 2**31 - 1
# The most ids one event lists. News items or reports added to a report beyond that are announced
# in further events (a client fetches what each event names), up to EVENT_CHUNKS_MAX events; what
# is left then is not announced, the clients see it when they load the report again.
EVENT_IDS_MAX = 100
EVENT_CHUNKS_MAX = 10
# The most tags of a report one event lists.
EVENT_TAGS_MAX = 100
# The most languages, and translation results, one event lists.
EVENT_LANGUAGES_MAX = 20
# The most field keys the translation results of one event name, all languages together.
EVENT_FIELD_KEYS_MAX = 120
# With these, an event holding every key at its longest still fits sse.MAX_EVENT_BYTES.

_INT_TEXT = re.compile(r"-?\d{1,10}")
# The fields of a report that are not attribute values. Kept in step with model.translation.TITLE_FIELDS.
_REPORT_TITLE_FIELDS = ("title", "title_prefix")
# What a field is locked under, before the language: an attribute value's id, or a field of the report.
_LOCK_FIELD = re.compile(r"\d{1,10}|[a-z][a-z_]{0,31}")
# The event id of a remote access (a UUID, in a 64-character column).
_REMOTE_EVENT_ID = re.compile(r"[0-9A-Za-z_-]{1,64}")


def _event_int(value: object) -> int | None:
    """An id or counter as an int; None for anything that is not one (text, a boolean, a float, a number no column holds)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str) and _INT_TEXT.fullmatch(value):
        value = int(value)
    if not isinstance(value, int) or abs(value) > EVENT_INT_MAX:
        return None
    return value


def _event_flag(value: object) -> bool | None:
    """A boolean as it is; None for anything else."""
    return value if isinstance(value, bool) else None


def _event_language(value: object) -> str | None:
    """A content language code as it is; None for anything else."""
    return value if is_language(value) else None


def _event_languages(value: object) -> list[str] | None:
    """The content language codes of a list, each once, at most EVENT_LANGUAGES_MAX."""
    if not isinstance(value, list):
        return None
    languages: list[str] = []
    for item in value:
        if len(languages) == EVENT_LANGUAGES_MAX:
            break
        if is_language(item) and item not in languages:
            languages.append(item)
    return languages


def _event_ids(value: object) -> list[int] | None:
    """The ids of a list, each once, at most what EVENT_CHUNKS_MAX events list (see report_item_events)."""
    if not isinstance(value, list):
        return None
    ids = dict.fromkeys(number for number in map(_event_int, value) if number is not None and number > 0)
    return list(ids)[: EVENT_IDS_MAX * EVENT_CHUNKS_MAX]


def _event_tags(value: object) -> list[int] | None:
    """The tag ids of a report; None when there are more than EVENT_TAGS_MAX.

    Not cut: a client replaces the tags it shows with the event's, and would take a cut list for all of them.
    """
    if not isinstance(value, list):
        return None
    tags = [number for number in map(_event_int, value) if number is not None and number > 0]
    return tags if len(tags) <= EVENT_TAGS_MAX else None


def _field_keys(value: object, limit: int) -> list[str]:
    """The fields a translation result names: "title", "title_prefix", attribute ids, "*" for all; at most ``limit``."""
    keys: list[str] = []
    for item in value if isinstance(value, (list, dict)) else ():
        if len(keys) >= limit:
            break
        if item == "*" or item in _REPORT_TITLE_FIELDS:
            keys.append(item)
        elif (_event_int(item) or 0) > 0:
            keys.append(str(item))
    return keys


def _event_translation_results(value: object) -> list[dict] | None:
    """What an AI translation did per language, as the clients count it: fields that failed, fields skipped for a lock.

    Why a field failed is text of the AI provider, repeated for every field of a request that
    failed: it stays out (the one who asked reads it in the answer to their request), and so do
    the lists no client reads. Every failed field is still a key, as the clients count the keys.
    """
    if not isinstance(value, list):
        return None
    keys_left = EVENT_FIELD_KEYS_MAX
    results: list[dict] = []
    for result in value[:EVENT_LANGUAGES_MAX]:
        if not isinstance(result, dict):
            continue
        failed = _field_keys(result.get("failed"), keys_left)
        skipped_locked = _field_keys(result.get("skipped_locked"), keys_left - len(failed))
        keys_left -= len(failed) + len(skipped_locked)
        language = _event_language(result.get("language"))
        results.append({"language": language, "failed": dict.fromkeys(failed, ""), "skipped_locked": skipped_locked})
    return results


def _event_translation_result(value: object) -> dict | None:
    """One language's result (see _event_translation_results); None for anything that is not one."""
    results = _event_translation_results([value])
    return results[0] if results else None


def _lock_field_id(field_id: object) -> str | None:
    """The id a field of a report is locked under, as text; None for anything that is not one.

    ``<field>`` or, for a translation, ``<field>:<language>``: ``123``, ``title``, ``123:cs``.
    The id comes from the request's URL and goes to every client with the lock.
    """
    if isinstance(field_id, int) and not isinstance(field_id, bool):
        field_id = str(field_id)
    if not isinstance(field_id, str):
        return None
    field, separator, language = field_id.partition(":")
    if not _LOCK_FIELD.fullmatch(field) or (separator and not is_language(language)):
        return None
    return field_id


def _remote_event_ids(value: object) -> list[list[str]]:
    """The event ids of remote accesses, as the lists the events carry: at most EVENT_IDS_MAX each, one list at least."""
    ids = [item for item in value if isinstance(item, str) and _REMOTE_EVENT_ID.fullmatch(item)] if isinstance(value, list) else []
    return [ids[start : start + EVENT_IDS_MAX] for start in range(0, len(ids), EVENT_IDS_MAX)] or [[]]


# What a report-item-updated event may carry, and as what. A key the update does not hold, or
# holds as something else, is left out.
REPORT_ITEM_EVENT_VALUES = {
    "report_item_id": _event_int,
    "user_id": _event_int,
    # What happened: the key says it, whatever the request held under it.
    "update": lambda _value: True,
    "add": lambda _value: True,
    "delete": lambda _value: True,
    "attribute_id": _event_int,
    "attribute_group_item_id": _event_int,
    "attribute_version": _event_int,
    "aggregate_id": _event_int,
    "aggregate_ids": _event_ids,
    "remote_report_item_id": _event_int,
    "remote_report_item_ids": _event_ids,
    "completed": _event_flag,
    "language": _event_language,
    "languages": _event_languages,
    "source_language": _event_language,
    "translated": _event_flag,
    "results": _event_translation_results,
    "tags": _event_tags,
    # Fields a client is told changed and must read again: sent empty, whatever the request held.
    "title": lambda _value: "",
    "title_prefix": lambda _value: "",
    "state_id": lambda _value: "",
}
# The lists of ids an event may have to share with further events (see EVENT_IDS_MAX).
REPORT_ITEM_EVENT_ID_LISTS = ("aggregate_ids", "remote_report_item_ids")


def report_item_events(data: dict) -> list[dict]:
    """The events that announce a report item update (see REPORT_ITEM_EVENT_VALUES).

    One, as a rule. An update that added more news items or reports than one event lists is
    announced in several, each with the same keys and some of the ids.

    Args:
        data (dict): The update as the request and the model left it.

    Returns:
        list[dict]: The events, one at least; each holds typed values only.
    """
    event: dict[str, Any] = {}
    for key, typed in REPORT_ITEM_EVENT_VALUES.items():
        value = typed(data[key]) if key in data else None
        if value is not None:
            event[key] = value
    id_lists = {key: event.pop(key) for key in REPORT_ITEM_EVENT_ID_LISTS if key in event}
    events = []
    for start in range(0, max([1, *map(len, id_lists.values())]), EVENT_IDS_MAX):
        chunk = {key: ids[start : start + EVENT_IDS_MAX] for key, ids in id_lists.items()}
        # An empty list is announced as it came, once; a list that ran out is not repeated.
        events.append({**event, **{key: ids for key, ids in chunk.items() if ids or start == 0}})
    return events


class SSEManager:
    """Manages Server-Sent Events (SSE) for various application events.

    Attributes:
        sse (SSE): An instance of the SSE class for publishing events.
    """

    def __init__(self) -> None:
        """Initialize the SSEManager with default values."""
        self.sse = SSE()
        self._lock_acquire = redis_client.register_script(LOCK_ACQUIRE_SCRIPT)
        self._lock_release = redis_client.register_script(LOCK_RELEASE_SCRIPT)
        self._lock_hold = redis_client.register_script(LOCK_HOLD_SCRIPT)

    def news_items_updated(self) -> None:
        """Publish an event indicating that news items have been updated."""
        self.sse.publish({}, event="news-items-updated")

    def gcve_items_updated(self) -> None:
        """Publish an event indicating that GCVE vulnerabilities have been updated."""
        self.sse.publish({}, event="gcve-items-updated")

    def report_items_updated(self) -> None:
        """Publish an event indicating that report items have been updated."""
        self.sse.publish({}, event="report-items-updated")

    def report_item_updated(self, data: dict) -> None:
        """Publish an event for a specific report item update.

        Only ids and change flags are published (see :func:`report_item_events`): the new
        attribute value, its description and anything else the request carried stay out.

        Args:
            data (dict): Data related to the updated report item.
        """
        for event in report_item_events(data):
            self.sse.publish(event, event="report-item-updated")

    def report_item_translation_progress(self, data: dict) -> None:
        """Publish how far an AI translation of a report item has got.

        Args:
            data (dict): report_item_id, user_id, done, total and the last language's result.
        """
        event = {key: _event_int(data.get(key)) for key in ("report_item_id", "user_id", "done", "total")}
        event["result"] = _event_translation_result(data.get("result"))
        self.sse.publish({key: value for key, value in event.items() if value is not None}, event="report-item-translation-progress")

    def _publish_remote(self, remote_access_event_ids: list, event: str) -> None:
        """Publish an event for the remote accesses named, in as many events as their ids take.

        Args:
            remote_access_event_ids (list): The event ids of the remote accesses concerned.
            event (str): The event name.
        """
        for event_ids in _remote_event_ids(remote_access_event_ids):
            self.sse.publish(event_ids, event=event, channel="remote")

    def remote_access_disconnect(self, data: dict) -> None:
        """Publish an event for remote access disconnection.

        Args:
            data (dict): Data related to the remote access disconnection.
        """
        self._publish_remote(data, "remote_access_disconnect")

    def remote_access_news_items_updated(self, osint_source_ids: list) -> None:
        """Publish an event for updated news items in remote access.

        Args:
            osint_source_ids (list): List of OSINT source IDs.
        """
        remote_access_event_ids = RemoteAccess.get_relevant_for_news_items(osint_source_ids)
        self._publish_remote(remote_access_event_ids, "remote_access_news_items_updated")

    def remote_access_report_items_updated(self, report_item_type_id: int) -> None:
        """Publish an event for updated report items in remote access.

        Args:
            report_item_type_id (int): ID of the report item type.
        """
        remote_access_event_ids = RemoteAccess.get_relevant_for_report_item(report_item_type_id)
        self._publish_remote(remote_access_event_ids, "remote_access_report_items_updated")

    @staticmethod
    def _lock_key(report_item_id: int | str) -> str:
        """Build the Redis key holding the locks of one report item.

        Args:
            report_item_id (int | str): ID of the report item.

        Returns:
            str: The Redis key.
        """
        return f"{LOCK_KEY_PREFIX}{report_item_id}"

    @staticmethod
    def _parse_lock(entry: bytes | str) -> tuple[int, int] | None:
        """Parse a stored lock into its owner and timestamp.

        Args:
            entry (bytes | str): The stored "<user_id>:<epoch_seconds>" value.

        Returns:
            tuple[int, int] | None: The user ID and lock time, or None if unparsable.
        """
        text = entry.decode("utf-8") if isinstance(entry, bytes) else entry
        user_id, separator, lock_time = text.partition(":")
        if not separator:
            return None

        try:
            return int(user_id), int(lock_time)
        except ValueError:
            return None

    def get_report_item_locks(self, report_item_id: int) -> dict:
        """Get the currently held locks of a report item.

        Args:
            report_item_id (int): ID of the report item.

        Returns:
            dict: Field ID to lock owner and time, containing only locks that are still valid.
        """
        try:
            entries = redis_client.hgetall(self._lock_key(report_item_id))
        except Exception as error:
            logger.exception(f"SSE: Error reading report item locks: {error}")
            return {}

        now = int(datetime.now(TZ).timestamp())
        locks = {}
        for field, entry in entries.items():
            parsed = self._parse_lock(entry)
            if parsed is None:
                continue

            user_id, lock_time = parsed
            if now - lock_time >= LOCK_TTL_SECONDS:
                continue

            field_id = field.decode("utf-8") if isinstance(field, bytes) else field
            locks[field_id] = {"user_id": user_id, "lock_time": lock_time}

        return locks

    def report_item_lock(self, report_item_id: int, field_id: int, user_id: int) -> None:
        """Lock a specific field of a report item for a user.

        Args:
            report_item_id (int): ID of the report item.
            field_id (int): ID of the field to lock.
            user_id (int): ID of the user requesting the lock.
        """
        field_id = _lock_field_id(field_id)
        if field_id is None:
            # Not a field of a report: nothing to lock, and nothing to tell every client about.
            logger.warning(f"SSE: Ignoring a lock of report item {report_item_id} on a field id that is not one")
            return

        now = int(datetime.now(TZ).timestamp())
        try:
            acquired = self._lock_acquire(
                keys=[self._lock_key(report_item_id)],
                args=[str(field_id), str(user_id), now, LOCK_TTL_SECONDS, LOCK_KEY_TTL_SECONDS],
            )
        except Exception as error:
            logger.exception(f"SSE: Error locking report item field: {error}")
            return

        # 2 means the caller already held it and only refreshed it, so there is nothing new
        # to tell the other clients about.
        if int(acquired) == 1:
            self.sse.publish({"report_item_id": int(report_item_id), "field_id": field_id, "user_id": user_id}, event="report-item-locked")

    def report_item_unlock(self, report_item_id: int, field_id: int, user_id: int) -> None:
        """Unlock a specific field of a report item.

        Args:
            report_item_id (int): ID of the report item.
            field_id (int): ID of the field to unlock.
            user_id (int): ID of the user requesting the unlock.
        """
        field_id = _lock_field_id(field_id)
        if field_id is None:
            return

        try:
            released = self._lock_release(keys=[self._lock_key(report_item_id)], args=[str(field_id), str(user_id)])
        except Exception as error:
            logger.exception(f"SSE: Error unlocking report item field: {error}")
            return

        # Only a lock the caller held was released. Announcing the others - one that expired and
        # was taken by somebody else, or one never held - showed the field as free to every
        # client while its holder was still typing in it.
        if int(released) == 1:
            self.sse.publish({"report_item_id": int(report_item_id), "field_id": field_id, "user_id": user_id}, event="report-item-unlocked")

    def report_item_hold_lock(self, report_item_id: int, field_id: int, user_id: int) -> None:
        """Extend the lock time for a specific field of a report item.

        Args:
            report_item_id (int): ID of the report item.
            field_id (int): ID of the field to hold the lock.
            user_id (int): ID of the user holding the lock.
        """
        now = int(datetime.now(TZ).timestamp())
        try:
            self._lock_hold(
                keys=[self._lock_key(report_item_id)],
                args=[str(field_id), str(user_id), now, LOCK_KEY_TTL_SECONDS],
            )
        except Exception as error:
            logger.exception(f"SSE: Error holding report item lock: {error}")

    def check_report_item_locks(self, app: Flask) -> None:
        """Check and release expired locks on report items.

        Args:
            app: The application context for publishing events.
        """
        now = int(datetime.now(TZ).timestamp())
        try:
            keys = list(redis_client.scan_iter(match=f"{LOCK_KEY_PREFIX}*"))
        except Exception as error:
            logger.exception(f"SSE: Error scanning report item locks: {error}")
            return

        for key in keys:
            try:
                entries = redis_client.hgetall(key)
            except Exception as error:
                logger.exception(f"SSE: Error reading report item locks: {error}")
                continue

            key_text = key.decode("utf-8") if isinstance(key, bytes) else key
            try:
                report_item_id = int(key_text[len(LOCK_KEY_PREFIX) :])
            except ValueError:
                # One unexpected key must not abort the sweep for every other report item.
                logger.warning(f"SSE: Skipping report item lock key with unexpected name: {key_text}")
                continue

            for field, entry in entries.items():
                parsed = self._parse_lock(entry)
                if parsed is not None and now - parsed[1] < LOCK_TTL_SECONDS:
                    continue

                field_id = field.decode("utf-8") if isinstance(field, bytes) else field
                try:
                    removed = redis_client.hdel(key, field)
                except Exception as error:
                    logger.exception(f"SSE: Error releasing expired report item lock: {error}")
                    continue

                # Every worker runs this sweep, so only the one that actually removed the
                # entry announces it - otherwise clients get the same release several times.
                # And only a field id: one stored before locks took nothing else is just removed.
                if not removed or _lock_field_id(field_id) is None:
                    continue

                with app.app_context():
                    self.sse.publish(
                        {"report_item_id": report_item_id, "field_id": field_id, "user_id": -1},
                        event="report-item-unlocked",
                    )


sse_manager = SSEManager()


def initialize(app: Flask) -> None:
    """Initialize the SSEManager and schedules periodic lock checks.

    Args:
        app: The application instance.
    """


def schedule(manager: SchedulerManager, app: Flask) -> None:
    """Schedule check report item locks.

    Params:
        manager: time manager class.
        app: The Flask application instance.
    """
    manager.schedule_job_minutes(1, sse_manager.check_report_item_locks, "Check report item locks", app)
