"""A name without an account costs the same password check as a real one.

The password of an unknown name (or of an account without a password) was checked against
``"not-really-a-hash"``, which is refused at once: some 0.005 ms against about 100 ms for a
real hash. The sign-in answer came that much sooner, and told which user names exist.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from auth import password_authenticator
from auth.password_authenticator import PasswordAuthenticator
from werkzeug.security import check_password_hash, generate_password_hash


@pytest.fixture
def accounts(monkeypatch: pytest.MonkeyPatch) -> dict[str, SimpleNamespace]:
    """The accounts ``User.find`` knows."""
    known: dict[str, SimpleNamespace] = {}
    monkeypatch.setattr(password_authenticator.User, "find", classmethod(lambda _cls, username: known.get(username)))
    return known


@pytest.fixture
def checked(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The hashes passwords were checked against; the check itself is the real one."""
    hashes: list[str] = []

    def check(pwhash: str, password: str) -> bool:
        hashes.append(pwhash)
        return check_password_hash(pwhash, password)

    monkeypatch.setattr(password_authenticator, "check_password_hash", check)
    return hashes


def _parameters(pwhash: str) -> str:
    """The method and its cost parameters: the part of a hash before the salt."""
    return pwhash.split("$", 1)[0]


@pytest.mark.usefixtures("accounts")
def test_an_unknown_name_is_checked_against_a_real_hash_made_like_an_accounts(checked: list[str]) -> None:
    assert PasswordAuthenticator.verify({"username": "nobody", "password": "guess"}) is None

    [dummy] = checked
    assert dummy != "not-really-a-hash"
    # the same method and cost as the hash model.user stores for a password
    assert _parameters(dummy) == _parameters(generate_password_hash("any password"))
    assert dummy.count("$") == 2  # method$salt$hash: the check computes it, where it used to return at once


def test_an_account_without_a_password_is_checked_the_same_way(accounts: dict[str, SimpleNamespace], checked: list[str]) -> None:
    accounts["sso-only"] = SimpleNamespace(username="sso-only", password=None)

    assert PasswordAuthenticator.verify({"username": "sso-only", "password": "guess"}) is None
    assert PasswordAuthenticator.verify({"username": "nobody", "password": "guess"}) is None

    assert checked[0] == checked[1] == password_authenticator._no_account_hash()


def test_no_password_signs_in_where_there_is_no_account(accounts: dict[str, SimpleNamespace], monkeypatch: pytest.MonkeyPatch) -> None:
    """Even a password that matched the stand-in hash is nobody's password."""
    accounts["sso-only"] = SimpleNamespace(username="sso-only", password=None)
    monkeypatch.setattr(password_authenticator, "check_password_hash", lambda _pwhash, _password: True)

    assert PasswordAuthenticator.verify({"username": "nobody", "password": "guess"}) is None
    assert PasswordAuthenticator.verify({"username": "sso-only", "password": "guess"}) is None


def test_an_account_is_checked_against_its_own_hash(accounts: dict[str, SimpleNamespace], monkeypatch: pytest.MonkeyPatch) -> None:
    alice = SimpleNamespace(username="alice", password="hash-of-correct horse")
    accounts["alice"] = alice
    monkeypatch.setattr(password_authenticator, "check_password_hash", lambda pwhash, password: pwhash == f"hash-of-{password}")

    assert PasswordAuthenticator.verify({"username": "alice", "password": "correct horse"}) is alice
    assert PasswordAuthenticator.verify({"username": "alice", "password": "wrong"}) is None
