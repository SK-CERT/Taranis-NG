"""Failed-login throttling backed by Redis.

A failed form login (password or LDAP) or a wrong second factor increments a
per-username counter in Redis. Once the counter passes a threshold, further
attempts for that username are refused before any credential check happens, for
a lockout. Each failure once a lockout is over brings another, twice as long (5,
10, 20 ... minutes, up to LOCKOUT_MAX_SECONDS). A success resets the counter, and so does a
FAIL_WINDOW of quiet measured from the later of the last failure and the end of
the last lockout.

Attempts sent in parallel can all pass the gate before the first of them has
failed. Those that fail once the lockout has begun change nothing: if each doubled
it, one burst of wrong passwords would lock anybody whose name is known out for a day.

Each step of a sign-in has a counter of its own, and a success clears only the
counter of its own step. The first step (LOGIN, or a directory's namespace, see
:func:`directory_login`) counts what anyone can send: a wrong password, a name
that does not exist. The second step (MFA) counts wrong codes and passkeys, which
only somebody who has passed a first factor can send. On one shared counter,
whoever knew a username could lock the second step of an account that signs in
with single sign-on or a passkey and never uses the password form; and with a
right password clearing it, whoever knew the password could alternate a sign-in
and four wrong codes for ever.

A wrong code from a user who is already signed in (removing their TOTP) is
counted the same way under a namespace of its own (SIGNED_IN), so a typo spree in
the profile dialog does not lock the person's sign-in, and a stolen session still
gets no more guesses than a login form.

The counters are process-wide singletons reached through Redis, so every
gunicorn worker shares the same view of a username's failures. Redis being
momentarily unavailable degrades to "no throttling" rather than to "no login":
every helper swallows connection errors.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from managers.cache_manager import redis_client
from managers.log_manager import logger

if TYPE_CHECKING:
    from redis.client import Pipeline

# Attempt counter: the count resets once a username goes FAIL_WINDOW seconds
# without a new failure.
FAIL_THRESHOLD = 5
FAIL_WINDOW = 300  # seconds of quiet after which the failure count is forgotten

# Progressive lockout: locked_until = now + LOCKOUT_SECONDS * LOCKOUT_MULTIPLIER ** overkill,
# where overkill counts the failures past FAIL_THRESHOLD (5, 10, 20, ... minutes).
LOCKOUT_SECONDS = 300
LOCKOUT_MULTIPLIER = 2  # each failure beyond the threshold doubles the lockout
LOCKOUT_MAX_SECONDS = 86400  # a day; without a cap the doubling runs away to months

# Counter namespaces: the first step of a sign-in (the password form), its second step (a code
# or a passkey after a passed first factor), and wrong codes given by a signed-in user.
LOGIN = "login_fail"
MFA = "mfa_fail"
SIGNED_IN = "signed_in_code_fail"
# The first step when a directory checks it; no user name can turn a key of another namespace
# into one of these, since every key starts with its namespace.
_DIRECTORY_LOGIN = "ldap_login_fail:{provider_id}"
_KEY = "{namespace}:{username}"


def _now() -> int:
    return int(time.time())


def _encode(fails: int, last_fail: int, locked_until: int) -> str:
    return f"{fails}:{last_fail}:{locked_until}"


def _decode(raw: bytes | str | None) -> tuple[int, int, int]:
    """Decode a counter entry; a missing or malformed one reads as zeroed."""
    if not raw:
        return 0, 0, 0
    try:
        fails_s, last_s, lock_s = raw.decode().split(":") if isinstance(raw, bytes) else str(raw).split(":")
        return int(fails_s), int(last_s), int(lock_s)
    except (ValueError, AttributeError):
        return 0, 0, 0


def _ttl_for(locked_until: int) -> int:
    """Seconds of Redis TTL that keeps the entry only as long as it matters.

    The entry has to outlive the lockout by a whole FAIL_WINDOW: an attacker who
    comes straight back the moment a lock lifts must find the count still there
    to escalate against, and only a genuinely quiet window may forget it.
    """
    return max(0, locked_until - _now()) + FAIL_WINDOW


def _key(username: str, namespace: str = LOGIN) -> str:
    """The counter of a username, exactly as given.

    Local user names are matched exactly: "Admin" and "admin" are two accounts, and so two
    counters. On one folded counter a sign-in as "Admin" cleared the failures of "admin". A
    name that a directory matches loosely is folded by :func:`directory_login` instead.
    """
    return _KEY.format(namespace=namespace, username=str(username))


def directory_login(provider_id: int, username: str) -> tuple[str, str]:
    """The counter of a first step that a directory (LDAP) checks.

    Directories match user names regardless of case and surrounding spaces, so "Alice", "alice"
    and "alice " are one account at an LDAP server: one counter here too, or every spelling got
    its own five attempts. Each directory has its own namespace: a name in it is another
    credential than the local account of that name, or than the same name in another directory.

    Args:
        provider_id (int): The LDAP provider the name is checked against.
        username (str): The name as typed.

    Returns:
        tuple: The name and the namespace to count under, for the functions of this module.
    """
    return str(username).strip().casefold(), _DIRECTORY_LOGIN.format(provider_id=provider_id)


def _read(username: str, namespace: str = LOGIN) -> tuple[int, int, int]:
    try:
        return _decode(redis_client.get(_key(username, namespace)))
    except Exception as ex:  # Redis being down must not break login
        logger.warning(f"Login throttle read failed for '{username}': {ex}")
        return 0, 0, 0


def is_locked(username: str, *, namespace: str = LOGIN) -> bool:
    """Tell whether this username is currently locked out."""
    _, _, locked_until = _read(username, namespace)
    return locked_until > _now()


def check_lock(username: str, *, namespace: str = LOGIN) -> bool:
    """Pass-through gate returning True when the attempt may proceed."""
    if is_locked(username, namespace=namespace):
        logger.warning(f"Login attempt on locked account: {username} ({namespace})")
        return False
    return True


def _count_failure(fails: int, last_fail: int, locked_until: int, now: int) -> tuple[int, int]:
    """The rules of the counter: what one more failure makes of a stored entry.

    Args:
        fails (int): The failures counted so far.
        last_fail (int): When the last of them happened.
        locked_until (int): When the last lockout ends or ended.
        now (int): When this failure happened.

    Returns:
        tuple: The failures including this one, and the seconds to lock the account for (0: not yet).
    """
    # The quiet period is measured from whichever came later: the last failure,
    # or the end of a lockout. Measuring it from the last failure alone would
    # make escalation unreachable - the lockout runs at least as long as the
    # window, so the count would always look stale by the time an attacker is
    # let back in, and every burst would restart at one.
    if fails and now - max(last_fail, locked_until) > FAIL_WINDOW:
        fails = 0  # a genuinely quiet window; start a fresh count
    fails += 1
    if fails < FAIL_THRESHOLD:
        return fails, 0
    # Cap the exponent as well as the result - a long-running attack would
    # otherwise raise 2 to an arbitrarily large power just to clamp it away.
    overkill = min(fails - FAIL_THRESHOLD, 32)
    return fails, min(LOCKOUT_SECONDS * (LOCKOUT_MULTIPLIER**overkill), LOCKOUT_MAX_SECONDS)


def register_failure(username: str, *, namespace: str = LOGIN) -> None:
    """Count one failed attempt, locking the account once past the threshold.

    The entry is read and written in one Redis transaction, which starts over when another
    request changed the entry in between. Read and written separately, failures that arrived
    together all counted up from the same number, and only the last one was kept: guesses sent
    in parallel cost an attacker a fraction of the attempts they made.

    A failure during a running lockout is an attempt that passed the gate before it began. It is
    not counted either: the count would make the next lockout, after a single typo, a day long.
    """
    key = _key(username, namespace)
    fails = lockout = 0

    def count(pipe: Pipeline) -> None:
        nonlocal fails, lockout
        now = _now()
        fails, last_fail, locked_until = _decode(pipe.get(key))
        lockout = 0  # this may be a second run, after another request changed the entry
        if locked_until > now:
            return
        fails, lockout = _count_failure(fails, last_fail, locked_until, now)
        locked_until = now + lockout if lockout else 0
        pipe.multi()
        pipe.set(key, _encode(fails, now, locked_until), ex=_ttl_for(locked_until))

    try:
        redis_client.transaction(count, key)
    except Exception as ex:  # Redis being down must not break login
        logger.warning(f"Login throttle write failed for '{username}': {ex}")
        return
    if lockout:
        logger.warning(f"Account locked for {lockout}s after {fails} failed login attempts: {username} ({namespace})")


def register_success(username: str, *, namespace: str = LOGIN) -> None:
    """Forget the failure history of a username in one namespace: the step it has just passed."""
    try:
        redis_client.delete(_key(username, namespace))
    except Exception as ex:  # Redis being down must not break login
        logger.warning(f"Login throttle reset failed for '{username}': {ex}")
