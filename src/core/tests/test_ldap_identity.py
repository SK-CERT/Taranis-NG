"""One directory entry is one identity, however its name is typed or spelled.

A direct bind stored the DN it had built from the name typed at the login form as the external
id. A directory matches names regardless of case, so "alice" and then "Alice" bound the same
entry and arrived as two identities: the second was refused (not linked, or a username
collision), or - where the entry returns no username attribute - given an account of its own.
The external id is now the DN of the bound entry as the server returns it, brought to one
spelling when it is stored and when it is matched, and ids stored before that keep matching.

No LDAP server takes part: the connection is a fake that binds, and returns an entry.
"""

from __future__ import annotations

from http import HTTPStatus
from types import SimpleNamespace
from typing import TYPE_CHECKING, ClassVar

import pytest
from auth import ldap_authenticator
from auth.ldap_authenticator import LDAPAuthenticator, normalize_dn
from managers import auth_manager
from model import auth_provider
from model.auth_provider import UserAuthIdentity

if TYPE_CHECKING:
    from collections.abc import Iterator

    from auth.base_authenticator import ExternalIdentity

SERVER_DN = "uid=alice,ou=People,dc=example,dc=org"
ONE_SPELLING = "uid=alice,ou=people,dc=example,dc=org"
TEMPLATE = "uid={username},ou=people,dc=example,dc=org"


# --- the one spelling of a name -----------------------------------------------------------------


@pytest.mark.parametrize(
    "written",
    [
        "uid=alice,ou=people,dc=example,dc=org",
        "uid=Alice,ou=People,dc=example,dc=org",
        "UID=ALICE,OU=PEOPLE,DC=EXAMPLE,DC=ORG",
        "uid=alice, ou=People, dc=example, dc=org",
        " uid = Alice , ou = people , dc = example , dc = org ",
    ],
)
def test_every_spelling_of_a_dn_is_one_id(written: str) -> None:
    assert normalize_dn(written) == ONE_SPELLING


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("CN=Doe\\, Jane,OU=Staff,DC=example,DC=org", "cn=doe\\, jane,ou=staff,dc=example,dc=org"),  # an escaped comma stays in its value
        ("cn=Jane+UID=JDoe,dc=example,dc=org", "cn=jane+uid=jdoe,dc=example,dc=org"),
        ("Alice@Corp.Example", "alice@corp.example"),  # what Active Directory binds with instead of a DN
        ("CORP\\Alice", "corp\\alice"),
        ("  not a dn at all  ", "not a dn at all"),
        ("", ""),
    ],
)
def test_escapes_stay_and_what_is_no_dn_is_folded_whole(written: str, expected: str) -> None:
    assert normalize_dn(written) == expected


@pytest.mark.parametrize(
    "written",
    [
        SERVER_DN,
        " UID = Alice , OU=People,dc=example,dc=org",
        "CN=Doe\\, Jane,OU=Staff",
        "Alice@Corp.Example",
        "Straße=ß\n,x=Y",
        "=",
        "uid=",
        "a=b,,c=d",
    ],
)
def test_normalizing_twice_changes_nothing(written: str) -> None:
    once = normalize_dn(written)

    assert normalize_dn(once) == once


def test_different_entries_stay_different() -> None:
    ids = {
        normalize_dn(dn)
        for dn in (
            "uid=alice,ou=people,dc=example,dc=org",
            "uid=alice,ou=staff,dc=example,dc=org",
            "uid=alice2,ou=people,dc=example,dc=org",
            "cn=alice,ou=people,dc=example,dc=org",
            "uid=alice\\,ou=people,dc=example,dc=org",  # one value with a comma in it, not two parts
        )
    }

    assert len(ids) == 5


# --- what the authenticator reports -------------------------------------------------------------


class _Entry:
    """The bound entry, as the server returns it."""

    entry_dn = SERVER_DN
    entry_attributes_as_dict: ClassVar[dict] = {"uid": ["alice"], "cn": ["Alice Example"], "mail": ["alice@example.org"]}


class _Connection:
    """A connection that binds whoever asks, and finds the entry of ``found``."""

    found: ClassVar[type | None] = _Entry
    bound_as: ClassVar[list[str]] = []
    searched: ClassVar[list[str]] = []

    def __init__(self, _server: object, *, user: str, password: str, **_options: object) -> None:  # noqa: ARG002 - as ldap3 takes it
        self.user = user
        self.entries: list = []

    def bind(self) -> bool:
        _Connection.bound_as.append(self.user)
        return True

    def search(self, base: str, _search_filter: str, **_options: object) -> bool:
        _Connection.searched.append(base)
        self.entries = [_Connection.found()] if _Connection.found else []
        return bool(self.entries)

    def unbind(self) -> None:
        pass


@pytest.fixture
def directory(monkeypatch: pytest.MonkeyPatch) -> type[_Connection]:
    _Connection.found = _Entry
    _Connection.bound_as = []
    _Connection.searched = []
    monkeypatch.setattr(ldap_authenticator, "Connection", _Connection)
    return _Connection


def _authenticator(**config: str) -> LDAPAuthenticator:
    provider = SimpleNamespace(
        name="Directory",
        config={"server_url": "ldaps://ldap.example.org", "use_tls": True, **config},
        get_secret_plaintext=lambda: "service-secret",
    )
    return LDAPAuthenticator(provider)  # ty: ignore[invalid-argument-type]


def _sign_in(authenticator: LDAPAuthenticator, username: str) -> ExternalIdentity:
    identity = authenticator.verify({"username": username, "password": "correct horse"})
    assert identity is not None
    return identity


@pytest.mark.parametrize(
    ("typed", "bind_dn"),
    [
        ("alice", "uid=alice,ou=people,dc=example,dc=org"),
        # A name that would add a branch, a second value or another attribute stays one value.
        ("mallory,ou=contractors", "uid=mallory\\,ou\\=contractors,ou=people,dc=example,dc=org"),
        ("alice+cn=admin", "uid=alice\\+cn\\=admin,ou=people,dc=example,dc=org"),
        ("o'neil", "uid=o'neil,ou=people,dc=example,dc=org"),
    ],
)
def test_a_typed_name_stays_one_value_of_the_bind_dn(typed: str, bind_dn: str) -> None:
    # The explicit template escaped the name as a search filter value, which leaves "," and
    # "+" alone: "mallory,ou=contractors" bound as an entry below the branch the template names.
    assert _authenticator(user_dn_template=TEMPLATE)._direct_bind_dn(typed) == bind_dn
    assert _authenticator(user_dn_template="ou=people,dc=example,dc=org")._direct_bind_dn(typed) == bind_dn


def test_a_direct_bind_reports_the_entry_the_server_bound_not_the_name_typed(directory: type[_Connection]) -> None:
    authenticator = _authenticator(user_dn_template=TEMPLATE)

    identities = [_sign_in(authenticator, typed) for typed in ("alice", "Alice", "ALICE")]

    # The bind itself is sent as typed; the directory does not mind the case.
    assert directory.bound_as == [f"uid={typed},ou=people,dc=example,dc=org" for typed in ("alice", "Alice", "ALICE")]
    assert {identity.external_id for identity in identities} == {ONE_SPELLING}
    assert {identity.username for identity in identities} == {"alice"}


def test_the_dn_of_the_server_wins_over_the_one_sent_for_the_bind(directory: type[_Connection]) -> None:
    """The template may write the entry another way than the server does (an alias, another branch name)."""

    class Moved(_Entry):
        entry_dn = "uid=alice,ou=Employees,dc=example,dc=org"

    directory.found = Moved

    identity = _sign_in(_authenticator(user_dn_template=TEMPLATE), "Alice")

    assert identity.external_id == "uid=alice,ou=employees,dc=example,dc=org"


def test_an_entry_that_cannot_be_read_back_is_still_one_identity(directory: type[_Connection]) -> None:
    """No entry, so no username attribute either: each spelling used to become an account of its own."""
    directory.found = None
    authenticator = _authenticator(user_dn_template=TEMPLATE)

    identities = [_sign_in(authenticator, typed) for typed in ("alice", "Alice")]

    assert {identity.external_id for identity in identities} == {ONE_SPELLING}
    assert [identity.username for identity in identities] == ["alice", "Alice"]  # all there is: the name as typed


def test_a_bind_with_a_principal_name_is_one_identity_too(directory: type[_Connection]) -> None:
    directory.found = None
    authenticator = _authenticator(user_dn_template="{username}@corp.example")

    assert {_sign_in(authenticator, typed).external_id for typed in ("alice", "Alice", "ALICE")} == {"alice@corp.example"}


def test_search_and_bind_reports_the_found_entry_in_the_same_spelling(directory: type[_Connection]) -> None:  # noqa: ARG001
    authenticator = _authenticator(bind_dn="cn=svc,dc=example,dc=org", search_base="dc=example,dc=org")

    assert {_sign_in(authenticator, typed).external_id for typed in ("alice", "Alice")} == {ONE_SPELLING}


# --- matching the stored link -------------------------------------------------------------------


class _Links:
    """Stands in for ``UserAuthIdentity.query`` over a list of links."""

    def __init__(self, rows: list) -> None:
        self.rows = rows

    def filter_by(self, **criteria: object) -> _Links:
        return _Links([row for row in self.rows if all(getattr(row, key) == value for key, value in criteria.items())])

    def first(self) -> object | None:
        return self.rows[0] if self.rows else None

    def all(self) -> list:
        return list(self.rows)


@pytest.fixture
def links(monkeypatch: pytest.MonkeyPatch) -> Iterator[SimpleNamespace]:
    """The identity links in the database, and how often a change to them was committed."""
    state = SimpleNamespace(rows=[], commits=0, warnings=[])

    def commit() -> None:
        state.commits += 1

    monkeypatch.setattr(auth_provider, "db", SimpleNamespace(session=SimpleNamespace(commit=commit)))
    monkeypatch.setattr(auth_provider.logger, "warning", state.warnings.append)
    # Model.query needs an app to read, so monkeypatch can't save it; it lives on db.Model, though.
    assert "query" not in vars(UserAuthIdentity)
    UserAuthIdentity.query = _Links(state.rows)
    try:
        yield state
    finally:
        del UserAuthIdentity.query


def _link(link_id: int, external_id: str | None, username: str = "alice", provider_id: int = 7) -> SimpleNamespace:
    return SimpleNamespace(
        id=link_id,
        auth_provider_id=provider_id,
        external_username=username,
        external_id=external_id,
        issuer=None,
        user=SimpleNamespace(username=f"account-of-link-{link_id}"),
    )


def _find(external_id: str, username: str = "alice") -> SimpleNamespace | None:
    return UserAuthIdentity.find_by_external(7, external_id, username, normalize_id=normalize_dn)


def test_a_link_stored_in_the_one_spelling_matches_without_a_change(links: SimpleNamespace) -> None:
    stored = _link(1, ONE_SPELLING)
    links.rows.append(stored)

    assert _find(ONE_SPELLING) is stored
    assert links.commits == 0


@pytest.mark.parametrize(
    "stored_before",
    [
        "uid=Alice,ou=people,dc=example,dc=org",  # a direct bind: the name as it was typed that day
        SERVER_DN,  # search and bind: the DN as the server writes it
        "UID=alice, OU=People, DC=example, DC=org",
    ],
)
def test_a_link_stored_before_keeps_matching_and_is_rewritten(links: SimpleNamespace, stored_before: str) -> None:
    stored = _link(1, stored_before, username="alice.example")  # found by its id, not by the username
    links.rows.append(stored)

    assert _find(ONE_SPELLING) is stored
    assert stored.external_id == ONE_SPELLING
    assert links.commits == 1
    # From now on it is the direct match.
    assert _find(ONE_SPELLING) is stored
    assert links.commits == 1


def test_the_id_is_brought_to_one_spelling_before_it_is_matched(links: SimpleNamespace) -> None:
    """Whatever the caller passes: stored and matched ids go through the same function."""
    stored = _link(1, ONE_SPELLING)
    links.rows.append(stored)

    assert _find("UID=Alice, OU=People, DC=example, DC=org", username="somebody") is stored
    assert links.commits == 0


def test_a_link_entered_by_an_administrator_gets_its_id_in_the_one_spelling(links: SimpleNamespace) -> None:
    entered = _link(1, None)
    links.rows.append(entered)

    assert _find(SERVER_DN) is entered
    assert entered.external_id == ONE_SPELLING
    assert links.commits == 1


def test_the_link_of_another_entry_is_no_match_even_under_the_same_username(links: SimpleNamespace) -> None:
    links.rows.append(_link(1, "uid=alice,ou=contractors,dc=example,dc=org"))

    assert _find(ONE_SPELLING) is None
    assert links.commits == 0


def test_links_of_other_login_methods_are_not_looked_at(links: SimpleNamespace) -> None:
    links.rows.append(_link(1, "uid=Alice,ou=People,dc=example,dc=org", username="someone.else", provider_id=8))

    assert _find(ONE_SPELLING) is None


def test_accounts_the_old_behaviour_made_for_one_entry_become_the_oldest_one(links: SimpleNamespace) -> None:
    """One account per spelling typed: the entry now signs in to the first of them, and the log names the rest."""
    newer = _link(9, "uid=ALICE,ou=people,dc=example,dc=org", username="ALICE")
    oldest = _link(4, "uid=Alice,ou=people,dc=example,dc=org", username="Alice")
    links.rows.extend([newer, oldest])

    for typed in ("ALICE", "Alice", "alice"):
        assert _find(ONE_SPELLING, username=typed) is oldest

    assert (oldest.external_id, newer.external_id) == (ONE_SPELLING, "uid=ALICE,ou=people,dc=example,dc=org")
    assert links.commits == 1
    assert len(links.warnings) == 1
    assert "Identity links 9 " in links.warnings[0]
    assert "link 4 " in links.warnings[0]


def test_ids_of_other_kinds_of_login_method_are_compared_exactly(links: SimpleNamespace) -> None:
    """An OIDC ``sub`` is an opaque value: "AbC" and "abc" are two subjects."""
    stored = _link(1, "AbC", username="alice")
    links.rows.append(stored)

    assert UserAuthIdentity.find_by_external(7, "abc", "bob") is None
    assert UserAuthIdentity.find_by_external(7, "abc", "alice") is None  # the username's link has another id
    assert UserAuthIdentity.find_by_external(7, "AbC", "bob") is stored
    assert stored.external_id == "AbC"
    assert links.commits == 0


@pytest.mark.parametrize(("kind", "normalizes"), [("ldap", True), ("oidc", False), ("oauth2", False), ("saml", False), ("local", False)])
def test_only_a_directory_has_ids_with_more_than_one_spelling(kind: str, normalizes: bool) -> None:
    normalizer = UserAuthIdentity.id_normalizer(SimpleNamespace(kind=kind, config={}))  # ty: ignore[invalid-argument-type]

    assert (normalizer is normalize_dn) is normalizes


# --- the sign-in as a whole ----------------------------------------------------------------------


@pytest.fixture
def sign_in(monkeypatch: pytest.MonkeyPatch, links: SimpleNamespace, directory: type[_Connection]) -> SimpleNamespace:  # noqa: ARG001
    """``provision_and_issue_jwt`` for an LDAP login method, with accounts kept in memory."""
    state = SimpleNamespace(accounts={}, errors=[], links=links)
    provider = SimpleNamespace(id=7, name="Directory", kind="ldap", config={}, provisioning_mode="automatic", get_allowed_domains=list)

    def provision(
        _cls: type,
        _provider: object,
        username: str,
        _name: str,
        _email: str,
        external_id: str,
        **_kwargs: object,
    ) -> SimpleNamespace:
        account = SimpleNamespace(username=username, status="active", password=None, auth_identities=[1], webauthn_credentials=[])
        state.accounts[username] = account
        link = _link(len(links.rows) + 1, external_id, username=username)
        link.user = account
        link.touch_login = lambda: None
        links.rows.append(link)
        return account

    monkeypatch.setattr(auth_manager, "db", SimpleNamespace(session=SimpleNamespace(rollback=lambda: None)))
    monkeypatch.setattr(
        auth_manager.log_manager,
        "store_auth_error_activity",
        lambda message, *_args, **_kwargs: state.errors.append(message),
    )
    monkeypatch.setattr(auth_manager.log_manager, "store_user_activity", lambda *_args: None)
    monkeypatch.setattr(auth_manager.User, "find", classmethod(lambda _cls, username: state.accounts.get(username)))
    monkeypatch.setattr(auth_manager.User, "provision_external", classmethod(provision))
    monkeypatch.setattr(auth_manager.User, "adopt_external", classmethod(lambda *_args, **_kwargs: pytest.fail("nothing to adopt")))
    monkeypatch.setattr(
        auth_manager,
        "_finalize_login",
        lambda _provider, user: ({"access_token": f"jwt-for-{user.username}"}, HTTPStatus.OK),
    )
    state.provider = provider
    return state


def _login(state: SimpleNamespace, typed: str) -> tuple[dict, HTTPStatus]:
    identity = _sign_in(_authenticator(user_dn_template=TEMPLATE), typed)
    return auth_manager.provision_and_issue_jwt(state.provider, identity)


def test_alice_and_then_Alice_is_one_account(sign_in: SimpleNamespace) -> None:  # noqa: N802 - the two spellings are the point
    """It used to end in ACCOUNT_NOT_LINKED or USERNAME_COLLISION for the second spelling."""
    assert _login(sign_in, "alice") == ({"access_token": "jwt-for-alice"}, HTTPStatus.OK)
    assert _login(sign_in, "Alice") == ({"access_token": "jwt-for-alice"}, HTTPStatus.OK)
    assert _login(sign_in, "ALICE") == ({"access_token": "jwt-for-alice"}, HTTPStatus.OK)

    assert list(sign_in.accounts) == ["alice"]
    assert [link.external_id for link in sign_in.links.rows] == [ONE_SPELLING]
    assert sign_in.errors == []


def test_no_second_account_where_the_entry_returns_no_username(sign_in: SimpleNamespace, directory: type[_Connection]) -> None:
    """Each spelling used to be provisioned as an account of its own - also one whose first account was disabled."""
    directory.found = None

    assert _login(sign_in, "Alice") == ({"access_token": "jwt-for-Alice"}, HTTPStatus.OK)
    assert _login(sign_in, "alice") == ({"access_token": "jwt-for-Alice"}, HTTPStatus.OK)
    assert _login(sign_in, "ALICE") == ({"access_token": "jwt-for-Alice"}, HTTPStatus.OK)

    assert list(sign_in.accounts) == ["Alice"]
    assert [link.external_id for link in sign_in.links.rows] == [ONE_SPELLING]


def test_an_account_linked_before_the_change_is_found_under_every_spelling(sign_in: SimpleNamespace) -> None:
    """A link stored with the DN typed at the first login keeps working, in manual mode too."""
    sign_in.provider.provisioning_mode = "manual"
    account = SimpleNamespace(username="alice", status="active")
    link = _link(1, "uid=Alice,ou=people,dc=example,dc=org", username="alice")
    link.user = account
    link.touch_login = lambda: None
    sign_in.links.rows.append(link)

    for typed in ("alice", "Alice"):
        assert _login(sign_in, typed) == ({"access_token": "jwt-for-alice"}, HTTPStatus.OK)

    assert link.external_id == ONE_SPELLING
    assert sign_in.errors == []
