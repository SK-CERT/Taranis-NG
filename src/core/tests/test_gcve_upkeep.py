"""Keeping the stored GCVE data in order: the retention, the cache of downloaded parts, the list's queries.

- The retention deletes what it read a moment before, so it runs under the pull's lock: never
  while a pull stores the same vulnerabilities. A pull that is in its way applies it afterwards.
- What is cached of a vulnerability (its downloaded detail, timeline, VEX...) is dropped when a
  pull changes it, not kept until it expires.
- The list reads the identifiers of the records it shows, not the records.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from flask import Flask
from managers import gcve_manager
from managers.gcve import detail
from managers.gcve.sync import IngestStats
from model.gcve import GcveVulnerability
from sqlalchemy.dialects import postgresql

if TYPE_CHECKING:
    from collections.abc import Callable

APP = Flask(__name__)
SETTINGS = SimpleNamespace(enabled=True, sources=[], full_retention_days=14)


class FakeRedis:
    """The few Redis commands the lock and the cache use."""

    def __init__(self) -> None:
        """Start empty."""
        self.store: dict[str, bytes] = {}
        self.deleted: list[str] = []
        self.renewed = 0

    def set(self, key: str, value: str, nx: bool = False, ex: int | None = None) -> bool:  # noqa: ARG002 - the redis-py signature
        """Store a value; with ``nx`` only when the key is free."""
        if nx and key in self.store:
            return False
        self.store[key] = str(value).encode()
        return True

    def get(self, key: str) -> bytes | None:
        """Read a value."""
        return self.store.get(key)

    def getdel(self, key: str) -> bytes | None:
        """Read a value and remove it."""
        return self.store.pop(key, None)

    def delete(self, *keys: str) -> int:
        """Remove keys."""
        self.deleted += list(keys)
        return sum(1 for key in keys if self.store.pop(key, None) is not None)

    def expire(self, key: str, seconds: int) -> bool:  # noqa: ARG002
        """Renew a key."""
        self.renewed += 1
        return key in self.store


@pytest.fixture
def scheduler(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """The scheduler's jobs with a stand-in Redis and a retention that only notes when it ran."""
    redis = FakeRedis()
    state = SimpleNamespace(redis=redis, ran=[], notified=0, settings=SETTINGS)

    def retention(_settings: object, keep_alive: Callable[[], None] = lambda: None) -> tuple[int, int]:
        state.ran.append({"lock held": redis.get(gcve_manager.LOCK_KEY) is not None})
        keep_alive()
        return 1, 2

    def notify() -> None:
        state.notified += 1

    monkeypatch.setattr(gcve_manager, "redis_client", redis)
    monkeypatch.setattr(gcve_manager, "current_settings", lambda: state.settings)
    monkeypatch.setattr(gcve_manager, "retention", retention)
    monkeypatch.setattr(gcve_manager, "sse_manager", SimpleNamespace(gcve_items_updated=notify))
    monkeypatch.setattr(gcve_manager, "db", SimpleNamespace(session=SimpleNamespace(rollback=lambda: None, remove=lambda: None)))
    return state


def test_the_retention_runs_under_the_pulls_lock(scheduler: SimpleNamespace) -> None:
    gcve_manager.retention_job(APP)
    assert scheduler.ran == [{"lock held": True}]
    assert scheduler.redis.renewed == 1  # between its batches
    assert scheduler.notified == 1
    assert gcve_manager.LOCK_KEY not in scheduler.redis.store  # given back
    assert gcve_manager.RETENTION_KEY not in scheduler.redis.store


def test_the_retention_stays_out_of_a_running_pull_and_leaves_word(scheduler: SimpleNamespace) -> None:
    scheduler.redis.set(gcve_manager.LOCK_KEY, "the-pull")
    gcve_manager.retention_job(APP)
    assert scheduler.ran == []
    assert scheduler.redis.get(gcve_manager.RETENTION_KEY) is not None
    assert scheduler.redis.get(gcve_manager.LOCK_KEY) == b"the-pull"  # not taken, not released


def test_a_failing_retention_gives_the_lock_back(scheduler: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    def failing(_settings: object, keep_alive: object = None) -> tuple[int, int]:  # noqa: ARG001
        msg = "the database is away"
        raise RuntimeError(msg)

    monkeypatch.setattr(gcve_manager, "retention", failing)
    gcve_manager.retention_job(APP)  # logged, not raised: the scheduler's other jobs go on
    assert gcve_manager.LOCK_KEY not in scheduler.redis.store


def test_a_pull_applies_the_retention_it_was_in_the_way_of(scheduler: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    swept: list[str] = []
    ingestor = SimpleNamespace(now=None, changed=0, forget_stale=lambda: swept.append("cache"))
    monkeypatch.setattr(gcve_manager, "client_for", lambda _settings, **_kwargs: SimpleNamespace(sources=list))
    monkeypatch.setattr(gcve_manager, "gna", SimpleNamespace(refresh_if_due=lambda: None))
    monkeypatch.setattr(gcve_manager, "Ingestor", lambda _client, _now: ingestor)
    monkeypatch.setattr(gcve_manager, "pull_kev", lambda _settings, _ingestor: IngestStats(fetched=4, stored=3, failed=1))

    stats = gcve_manager.sync(APP)
    assert scheduler.ran == []  # nobody asked for it
    assert stats["kev"] == IngestStats(fetched=4, stored=3, failed=1)  # what could not be stored is in the pull's result
    assert swept == ["cache"]

    scheduler.redis.set(gcve_manager.RETENTION_KEY, "1")
    gcve_manager.sync(APP)
    assert scheduler.ran == [{"lock held": True}]  # still the pull's lock
    assert gcve_manager.RETENTION_KEY not in scheduler.redis.store
    assert gcve_manager.LOCK_KEY not in scheduler.redis.store


def test_the_source_picker_does_not_retry_while_somebody_waits(scheduler: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[dict] = []

    def client_for(_settings: object, **kwargs: object) -> SimpleNamespace:
        asked.append(kwargs)
        return SimpleNamespace(sources=lambda: [{"source": "cvelistv5", "records": 1}])

    monkeypatch.setattr(gcve_manager, "client_for", client_for)
    gcve_manager.available_sources(scheduler.settings)
    gcve_manager.available_sources(scheduler.settings, refresh=True)  # the pull's own call
    assert asked == [{"interactive": True}, {"interactive": False}]


# --- the cache ----------------------------------------------------------------------------


def test_everything_cached_of_a_changed_vulnerability_is_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    redis = FakeRedis()
    monkeypatch.setattr(detail, "redis_client", redis)
    detail.forget("CVE-2026-0001", "GHSA-AAAA-BBBB-CCCC", "")
    assert sorted(redis.deleted) == sorted(
        f"gcve:cache:{part}:{key}"
        for key in ("cve-2026-0001", "ghsa-aaaa-bbbb-cccc")
        for part in ("detail", "timeline", "euvd", "vex", "vlai")
    )
    # A resolved search is cached under its own identifier and stays.
    assert not any(":resolve:" in key for key in redis.deleted)
    detail.forget()  # nothing changed, nothing asked of Redis
    assert len(redis.deleted) == 10


def test_the_parts_dropped_are_the_parts_cached_per_vulnerability() -> None:
    source = Path(detail.__file__).read_text(encoding="utf-8")
    for part in detail.VULNERABILITY_PARTS:
        assert f'cached("{part}", item.canonical_id' in source, part
    assert source.count("item.canonical_id, settings,") == len(detail.VULNERABILITY_PARTS)  # and no other one


# --- the list -----------------------------------------------------------------------------


def test_the_list_reads_the_records_identifiers_not_the_records() -> None:
    sql = str(GcveVulnerability.record_ids([1, 2]).compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
    selected = sql.split("FROM", maxsplit=1)[0]
    assert "gcve_record.vulnerability_id" in selected
    assert "gcve_record.record_id" in selected
    assert "raw" not in selected  # up to hundreds of kilobytes a record
    assert "gcve_record.vulnerability_id IN (1, 2)" in sql
    assert sql.rstrip().endswith("ORDER BY gcve_record.id")
