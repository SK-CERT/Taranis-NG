"""Failed-login throttling semantics (Redis faked in-process)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from managers import login_throttle

if TYPE_CHECKING:
    from collections.abc import Callable


class _FakePipeline:
    """A transaction in the making: reads at once, writes kept until it is executed."""

    def __init__(self, redis: _FakeRedis) -> None:
        self.redis = redis
        self.writes: list[tuple[str, str, int]] = []

    def get(self, key: str) -> str | None:
        return self.redis.get(key)

    def multi(self) -> None:
        """From here on commands are queued; ``set`` below always is."""

    def set(self, key: str, value: str, ex: int = 0) -> None:
        self.writes.append((key, value, ex))


class _FakeRedis:
    """Just enough Redis: get/set(TTL)/delete keyed by string, and a transaction watching its keys."""

    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        self.ttls: dict[str, int] = {}
        # What other requests do between the reads and the writes of the next transactions.
        self.meanwhile: list[Callable[[], None]] = []

    def transaction(self, func: Callable[[_FakePipeline], None], *watches: str) -> None:
        while True:
            watched = [self.store.get(key) for key in watches]
            pipe = _FakePipeline(self)
            func(pipe)
            if self.meanwhile:
                self.meanwhile.pop()()
            if [self.store.get(key) for key in watches] != watched:
                continue  # a watched key changed: Redis refuses the writes, redis-py starts over
            for key, value, ex in pipe.writes:
                self.set(key, value, ex=ex)
            return

    def get(self, key: str) -> str | None:
        return self.store.get(key)

    def set(self, key: str, value: str, ex: int = 0) -> None:
        self.store[key] = value
        self.ttls[key] = ex

    def delete(self, key: str) -> None:
        self.store.pop(key, None)


@pytest.fixture
def fake_redis(monkeypatch: pytest.MonkeyPatch) -> _FakeRedis:
    redis_state = _FakeRedis()
    monkeypatch.setattr(login_throttle, "redis_client", redis_state)
    return redis_state


@pytest.mark.usefixtures("fake_redis")
def test_under_threshold_attempts_are_allowed() -> None:
    for _ in range(login_throttle.FAIL_THRESHOLD - 1):
        login_throttle.register_failure("alice")
    assert login_throttle.check_lock("alice") is True


@pytest.mark.usefixtures("fake_redis")
def test_threshold_failure_locks_the_account() -> None:
    for _ in range(login_throttle.FAIL_THRESHOLD):
        login_throttle.register_failure("alice")
    assert login_throttle.check_lock("alice") is False


def test_failures_that_arrive_together_are_all_counted(fake_redis: _FakeRedis) -> None:
    """Read and written separately, the counter kept one of the guesses that were sent in parallel."""
    fake_redis.meanwhile = [lambda: login_throttle.register_failure("alice")] * (login_throttle.FAIL_THRESHOLD - 1)

    login_throttle.register_failure("alice")

    assert login_throttle._read("alice")[0] == login_throttle.FAIL_THRESHOLD
    assert login_throttle.is_locked("alice") is True


def test_a_burst_of_failures_locks_for_the_first_lockout_only(fake_redis: _FakeRedis, monkeypatch: pytest.MonkeyPatch) -> None:
    """Attempts sent in parallel all pass the gate; 14 wrong passwords at once locked their owner out for a day."""
    clock = {"now": 1_000_000}
    monkeypatch.setattr(login_throttle, "_now", lambda: clock["now"])
    fake_redis.meanwhile = [lambda: login_throttle.register_failure("alice")] * 30

    login_throttle.register_failure("alice")

    locked_until = clock["now"] + login_throttle.LOCKOUT_SECONDS
    assert login_throttle._read("alice") == (login_throttle.FAIL_THRESHOLD, clock["now"], locked_until)

    # one that took longer to fail does not move the end of the lockout either
    clock["now"] += login_throttle.LOCKOUT_SECONDS - 1
    login_throttle.register_failure("alice")
    assert login_throttle._read("alice")[2] == locked_until

    # nor did the burst count towards the next one: a typo after the wait costs one step, not a day
    clock["now"] = locked_until
    assert login_throttle.check_lock("alice") is True
    login_throttle.register_failure("alice")
    assert login_throttle._read("alice")[2] == locked_until + login_throttle.LOCKOUT_SECONDS * login_throttle.LOCKOUT_MULTIPLIER


def test_a_failure_during_a_lockout_is_not_logged_as_another_lockout(fake_redis: _FakeRedis, monkeypatch: pytest.MonkeyPatch) -> None:
    """Also when the lockout begins between the read and the write, and the count is done a second time."""
    logged: list[str] = []
    monkeypatch.setattr(login_throttle.logger, "warning", logged.append)
    for _ in range(login_throttle.FAIL_THRESHOLD - 1):
        login_throttle.register_failure("alice")
    fake_redis.meanwhile = [lambda: login_throttle.register_failure("alice")]

    login_throttle.register_failure("alice")

    lockouts = [message for message in logged if message.startswith("Account locked")]
    assert len(lockouts) == 1
    assert lockouts[0].startswith(f"Account locked for {login_throttle.LOCKOUT_SECONDS}s after {login_throttle.FAIL_THRESHOLD} failed")


@pytest.mark.usefixtures("fake_redis")
def test_lockout_duration_grows_with_each_extra_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """Escalation must survive the wait it imposes.

    The gate refuses an attempt made *during* a lockout before any credential
    check, and one that was already under way is not counted, so the only way to
    reach the sixth failure is to wait the lockout out. This advances time
    exactly the way an attacker would experience it.
    """
    clock = {"now": 1_000_000}
    monkeypatch.setattr(login_throttle, "_now", lambda: clock["now"])

    for _ in range(login_throttle.FAIL_THRESHOLD):
        login_throttle.register_failure("alice")
        clock["now"] += 1  # attempts take a moment each
    _, _, locked_until = login_throttle._read("alice")
    assert locked_until == clock["now"] - 1 + login_throttle.LOCKOUT_SECONDS

    # wait out the lock, then come straight back: the count must carry over
    clock["now"] = locked_until + 1
    assert login_throttle.check_lock("alice") is True
    login_throttle.register_failure("alice")

    fails, _, locked_until = login_throttle._read("alice")
    assert fails == login_throttle.FAIL_THRESHOLD + 1
    assert locked_until == clock["now"] + login_throttle.LOCKOUT_SECONDS * login_throttle.LOCKOUT_MULTIPLIER


@pytest.mark.usefixtures("fake_redis")
def test_lockout_is_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    # without a cap the doubling reaches months; walk far enough past the
    # threshold that the clamp has to engage
    clock = {"now": 1_000_000}
    monkeypatch.setattr(login_throttle, "_now", lambda: clock["now"])
    for _ in range(login_throttle.FAIL_THRESHOLD + 20):
        login_throttle.register_failure("alice")
        _, _, locked_until = login_throttle._read("alice")
        clock["now"] = max(clock["now"] + 1, locked_until + 1)

    assert locked_until - (clock["now"] - 1) <= login_throttle.LOCKOUT_MAX_SECONDS


def test_success_resets_the_counter(fake_redis: _FakeRedis) -> None:
    login_throttle.register_failure("alice")
    login_throttle.register_success("alice")
    assert login_throttle.check_lock("alice") is True
    assert "login_fail:alice" not in fake_redis.store


@pytest.mark.usefixtures("fake_redis")
def test_lock_expires(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = {"now": 1_000_000}
    monkeypatch.setattr(login_throttle, "_now", lambda: clock["now"])
    for _ in range(login_throttle.FAIL_THRESHOLD):
        login_throttle.register_failure("alice")
    assert login_throttle.is_locked("alice") is True

    clock["now"] += login_throttle.LOCKOUT_SECONDS + 1
    assert login_throttle.is_locked("alice") is False


@pytest.mark.usefixtures("fake_redis")
def test_failures_outside_the_window_start_a_fresh_count(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = {"now": 1_000_000}
    monkeypatch.setattr(login_throttle, "_now", lambda: clock["now"])
    login_throttle.register_failure("alice")  # first failure: window starts
    clock["now"] += login_throttle.FAIL_WINDOW + 10  # the window has expired
    login_throttle.register_failure("alice")  # this is a fresh count, not #2

    fails, last_fail, _ = login_throttle._read("alice")
    assert fails == 1
    assert last_fail == clock["now"]


@pytest.mark.usefixtures("fake_redis")
def test_usernames_are_counted_separately() -> None:
    for _ in range(login_throttle.FAIL_THRESHOLD):
        login_throttle.register_failure("alice")
    assert login_throttle.check_lock("bob") is True


def test_redis_outage_never_blocks_login(fake_redis: _FakeRedis, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_args: object, **_kwargs: object) -> None:
        msg = "connection refused"
        raise ConnectionError(msg)

    monkeypatch.setattr(fake_redis, "get", broken)
    monkeypatch.setattr(fake_redis, "set", broken)
    assert login_throttle.check_lock("alice") is True  # degrade open, not closed
    login_throttle.register_failure("alice")  # must not raise
    monkeypatch.setattr(fake_redis, "delete", broken)
    login_throttle.register_success("alice")  # must not raise


def _directory(spelling: str, provider_id: int = 7) -> dict[str, str]:
    """The counter of a name at an LDAP provider, as keyword arguments for the throttle."""
    username, namespace = login_throttle.directory_login(provider_id, spelling)
    return {"username": username, "namespace": namespace}


@pytest.mark.usefixtures("fake_redis")
def test_spellings_of_one_name_share_a_counter_at_a_directory() -> None:
    # An LDAP directory matches names regardless of case and surrounding spaces: each
    # spelling used to get its own five attempts.
    for spelling in ("Alice", "alice", " ALICE ", "alice\t", "AlIcE"):
        login_throttle.register_failure(**_directory(spelling))

    assert login_throttle.is_locked(**_directory("alice")) is True
    assert login_throttle.check_lock(**_directory("Alice")) is False


def test_local_names_that_differ_in_case_are_two_counters(fake_redis: _FakeRedis) -> None:
    """Local user names are matched exactly: a sign-in as "Admin" used to clear the failures of "admin"."""
    for _ in range(login_throttle.FAIL_THRESHOLD - 1):
        login_throttle.register_failure("admin")

    login_throttle.register_success("Admin")
    login_throttle.register_success("  ADMIN ")

    assert login_throttle._read("admin")[0] == login_throttle.FAIL_THRESHOLD - 1
    login_throttle.register_failure("admin")
    assert login_throttle.is_locked("admin") is True
    assert login_throttle.check_lock("Admin") is True  # another account: its own five attempts
    assert set(fake_redis.store) == {"login_fail:admin"}


@pytest.mark.usefixtures("fake_redis")
def test_a_directory_counter_is_apart_from_the_local_one_and_from_other_directories() -> None:
    """A name at a directory is another credential than the local account of that name."""
    for _ in range(login_throttle.FAIL_THRESHOLD):
        login_throttle.register_failure(**_directory("Alice", provider_id=7))

    assert login_throttle.is_locked(**_directory("alice", provider_id=7)) is True
    assert login_throttle.is_locked("alice") is False
    assert login_throttle.is_locked(**_directory("alice", provider_id=8)) is False

    login_throttle.register_success("alice")  # a local sign-in, or one at another directory
    login_throttle.register_success(**_directory("alice", provider_id=8))
    assert login_throttle.is_locked(**_directory("alice", provider_id=7)) is True


def test_no_local_name_reaches_the_counter_of_a_directory(fake_redis: _FakeRedis) -> None:
    login_throttle.register_failure(**_directory("alice", provider_id=7))
    directory_key = next(iter(fake_redis.store))

    for name in ("ldap_login_fail:7:alice", "7:alice", ":7:alice", "alice"):
        for namespace in (login_throttle.LOGIN, login_throttle.MFA, login_throttle.SIGNED_IN):
            login_throttle.register_success(name, namespace=namespace)

    assert directory_key in fake_redis.store


@pytest.mark.usefixtures("fake_redis")
def test_each_step_of_a_sign_in_has_a_counter_of_its_own() -> None:
    """Failures at the password form lock the form only, wrong codes the second step only."""
    for _ in range(login_throttle.FAIL_THRESHOLD):
        login_throttle.register_failure("alice")

    assert login_throttle.check_lock("alice") is False
    assert login_throttle.check_lock("alice", namespace=login_throttle.MFA) is True

    login_throttle.register_success("alice", namespace=login_throttle.MFA)  # clears its own counter only
    assert login_throttle.is_locked("alice") is True

    login_throttle.register_success("alice")
    for _ in range(login_throttle.FAIL_THRESHOLD):
        login_throttle.register_failure("alice", namespace=login_throttle.MFA)

    assert login_throttle.check_lock("alice") is True
    assert login_throttle.check_lock("alice", namespace=login_throttle.MFA) is False
    login_throttle.register_success("alice")
    assert login_throttle.is_locked("alice", namespace=login_throttle.MFA) is True


@pytest.mark.usefixtures("fake_redis")
def test_account_names_that_differ_in_case_have_second_step_counters_of_their_own() -> None:
    """The second step counts under the account's name: "Admin" completing it must not clear "admin"."""
    for _ in range(login_throttle.FAIL_THRESHOLD - 1):
        login_throttle.register_failure("admin", namespace=login_throttle.MFA)

    login_throttle.register_success("Admin", namespace=login_throttle.MFA)

    assert login_throttle._read("admin", login_throttle.MFA)[0] == login_throttle.FAIL_THRESHOLD - 1


@pytest.mark.usefixtures("fake_redis")
def test_codes_given_while_signed_in_have_a_counter_of_their_own() -> None:
    # A typo spree in the profile dialog must not lock the person's sign-in, nor the reverse.
    for _ in range(login_throttle.FAIL_THRESHOLD):
        login_throttle.register_failure("alice", namespace=login_throttle.SIGNED_IN)

    assert login_throttle.check_lock("alice", namespace=login_throttle.SIGNED_IN) is False
    assert login_throttle.check_lock("alice") is True
    login_throttle.register_success("alice")
    assert login_throttle.is_locked("alice", namespace=login_throttle.SIGNED_IN) is True
    login_throttle.register_success("alice", namespace=login_throttle.SIGNED_IN)
    assert login_throttle.is_locked("alice", namespace=login_throttle.SIGNED_IN) is False
