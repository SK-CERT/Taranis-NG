"""The GCVE vulnerability feed: when it is pulled, and the parts the API needs.

The scheduler process checks every minute whether the GCVE data provider is enabled and due
(its ``sync_interval_minutes`` passed, or an administrator pressed "Sync now"). The pull then
runs in a thread of its own, so a long first backfill does not hold up the other one-minute
jobs, under a Redis lock, so two core containers never pull at once. Changing the interval
needs no restart: it is read on every check. Retention runs daily under the same lock (a pull
that is in its way applies it when it is done), and the on-demand cache is emptied when the
scheduler starts.

Everything here runs outside a request, so it logs through ``logger``; the request-bound
activity log cannot be used.
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from typing import TYPE_CHECKING

from managers.cache_manager import redis_client
from managers.db_manager import db
from managers.gcve import gna
from managers.gcve import settings as gcve_settings
from managers.gcve.client import GcveError, client_for
from managers.gcve.detail import flush_cache
from managers.gcve.sync import (
    Ingestor,
    IngestStats,
    describe,
    expand_sources,
    now_utc,
    pull_kev,
    pull_source,
    record_failure,
    retention,
)
from managers.log_manager import logger
from managers.sse_manager import sse_manager
from model.data_provider import DataProvider

if TYPE_CHECKING:
    from collections.abc import Callable

    from flask import Flask
    from managers.gcve.settings import GcveSettings
    from shared.time_manager import SchedulerManager

LOCK_KEY = "gcve:sync:lock"
LOCK_TTL_SECONDS = 15 * 60
REQUEST_KEY = "gcve:sync:requested"
REQUEST_TTL_SECONDS = 3600
LAST_START_KEY = "gcve:sync:last_start"
SOURCES_KEY = "gcve:sources"
SOURCES_TTL_SECONDS = 3600
# Set when the daily retention found a pull running: that pull then applies it.
RETENTION_KEY = "gcve:retention:pending"
RETENTION_TTL_SECONDS = 24 * 3600

_thread: threading.Thread | None = None
_thread_lock = threading.Lock()


def current_settings() -> GcveSettings | None:
    """The settings of the GCVE data provider, ``None`` when there is none."""
    return gcve_settings.from_provider(DataProvider.find_by_type(gcve_settings.API_TYPE))


def available_sources(settings: GcveSettings, *, refresh: bool = False) -> list[dict]:
    """The sources the instance holds, with record counts (cached for an hour)."""
    if not refresh:
        try:
            raw = redis_client.get(SOURCES_KEY)
            if raw:
                return json.loads(raw)
        except Exception:
            logger.exception("GCVE: could not read the cached source list")
    # Without ``refresh`` somebody is waiting for the source picker.
    sources = client_for(settings, interactive=not refresh).sources()
    try:
        redis_client.set(SOURCES_KEY, json.dumps(sources), ex=SOURCES_TTL_SECONDS)
    except Exception:
        logger.exception("GCVE: could not cache the source list")
    return sources


def request_sync() -> None:
    """Ask the scheduler to pull now (it checks every minute)."""
    redis_client.set(REQUEST_KEY, "1", ex=REQUEST_TTL_SECONDS)


def is_running() -> bool:
    """Whether a pull is under way (in any core container)."""
    try:
        return bool(redis_client.exists(LOCK_KEY))
    except Exception:
        return False


def _is_due(settings: GcveSettings) -> bool:
    requested = redis_client.getdel(REQUEST_KEY)
    if requested:
        return True
    last = redis_client.get(LAST_START_KEY)
    if not last:
        return True
    try:
        return time.time() - float(last) >= settings.sync_interval_minutes * 60
    except ValueError:
        return True


def sync(app: Flask) -> dict[str, IngestStats]:
    """Pull every configured source and the KEV catalogs (the scheduler's thread)."""
    token = uuid.uuid4().hex
    if not redis_client.set(LOCK_KEY, token, nx=True, ex=LOCK_TTL_SECONDS):
        logger.info("GCVE: a pull is already running")
        return {}
    stats: dict[str, IngestStats] = {}
    try:
        with app.app_context():
            settings = current_settings()
            if settings is None or not settings.enabled:
                return {}
            redis_client.set(LAST_START_KEY, str(time.time()))
            client = client_for(settings)
            try:
                gna.refresh_if_due()
            except Exception:
                logger.exception("GCVE: could not refresh the GNA directory")
            try:
                names = [entry["source"] for entry in available_sources(settings, refresh=True)]
            except GcveError as error:
                logger.warning(f"GCVE: could not list the sources, pulling the configured names only: {error}")
                names = []
            sources = expand_sources(settings.sources, names)
            ingestor = Ingestor(client, now_utc())

            def keep_alive() -> None:
                redis_client.expire(LOCK_KEY, LOCK_TTL_SECONDS)

            for source in sources:
                try:
                    stats[source] = pull_source(source, settings, ingestor, keep_alive)
                except Exception as error:
                    logger.warning(f"GCVE: pulling {source} failed: {error}")
                    record_failure(source, error, ingestor.now)
            try:
                stats["kev"] = pull_kev(settings, ingestor)
            except Exception as error:
                logger.warning(f"GCVE: pulling the KEV catalogs failed: {error}")
                record_failure("kev", error, ingestor.now)
            logger.info(f"GCVE: pull finished {describe(stats)}")
            ingestor.forget_stale()
            if ingestor.changed or any(stat.stored for stat in stats.values()):
                sse_manager.gcve_items_updated()
            if redis_client.getdel(RETENTION_KEY):
                _apply_retention(settings, keep_alive)
            db.session.remove()
    finally:
        if redis_client.get(LOCK_KEY) == token.encode():
            redis_client.delete(LOCK_KEY)
    return stats


def tick(app: Flask) -> None:
    """Start a pull when the provider is enabled and one is due (every minute)."""
    global _thread  # noqa: PLW0603 - the one pull thread of the scheduler process
    if _thread is not None and _thread.is_alive():
        # A request made meanwhile stays pending for the next check.
        return
    try:
        with app.app_context():
            settings = current_settings()
            if settings is None or not settings.enabled or not _is_due(settings):
                return
            db.session.remove()
    except Exception:
        logger.exception("GCVE: could not check whether a pull is due")
        return
    with _thread_lock:
        if _thread is not None and _thread.is_alive():
            return
        _thread = threading.Thread(target=_run_sync, args=(app,), name="gcve-sync", daemon=True)
        _thread.start()


def _run_sync(app: Flask) -> None:
    try:
        sync(app)
    except Exception:
        logger.exception("GCVE: pull failed")


def _apply_retention(settings: GcveSettings, keep_alive: Callable[[], None]) -> None:
    """Slim or forget vulnerabilities past the retention period; the caller holds the pull's lock."""
    try:
        slimmed, deleted = retention(settings, keep_alive=keep_alive)
        logger.info(f"GCVE: retention slimmed {slimmed} and deleted {deleted} vulnerabilities")
        if slimmed or deleted:
            sse_manager.gcve_items_updated()
    except Exception:
        db.session.rollback()
        logger.exception("GCVE: retention failed")


def retention_job(app: Flask) -> None:
    """Slim or forget vulnerabilities past the retention period (daily), never while a pull stores them.

    The retention deletes what it read a moment ago; a pull updating the same vulnerabilities
    meanwhile would lose them. So it takes the pull's lock, and when a pull holds it, leaves
    word for that pull to apply the retention once it is done.
    """
    token = uuid.uuid4().hex
    try:
        if not redis_client.set(LOCK_KEY, token, nx=True, ex=LOCK_TTL_SECONDS):
            redis_client.set(RETENTION_KEY, "1", ex=RETENTION_TTL_SECONDS)
            logger.info("GCVE: a pull is running, it applies the retention when it is done")
            return
    except Exception:
        logger.exception("GCVE: retention could not take the pull's lock")
        return
    try:
        with app.app_context():
            settings = current_settings()
            if settings is not None:
                _apply_retention(settings, lambda: redis_client.expire(LOCK_KEY, LOCK_TTL_SECONDS))
    except Exception:
        logger.exception("GCVE: retention failed")
    finally:
        if redis_client.get(LOCK_KEY) == token.encode():
            redis_client.delete(LOCK_KEY)


def schedule(manager: SchedulerManager, app: Flask) -> None:
    """Check for due pulls every minute and apply the retention daily; empty the cache now."""
    try:
        removed = flush_cache()
        if removed:
            logger.info(f"GCVE: emptied the on-demand cache ({removed} keys)")
    except Exception:
        logger.exception("GCVE: could not empty the on-demand cache")
    manager.schedule_job_minutes(1, tick, "GCVE pull check", app, tags=("gcve",))
    manager.schedule_job_every_day("03:45", retention_job, "GCVE retention", app, tags=("gcve",))
