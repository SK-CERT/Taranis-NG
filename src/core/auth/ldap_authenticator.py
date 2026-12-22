"""LDAP/Active Directory authenticator driven by a database-configured provider.

Provider ``config`` keys:
    server_url (str): LDAP server URL or host (e.g. "ldaps://ldap.example.org").
    use_tls (bool): Protect the connection with TLS: LDAPS for an ``ldaps://`` URL or a bare
        host, StartTLS before the bind for an ``ldap://`` URL. An ``ldaps://`` URL is always
        TLS, and its certificate is always checked, whatever this says.
    ca_cert (str): PEM CA certificate text; empty uses the system trust store.
    user_dn_template (str): Direct-bind template, e.g. "uid={username},ou=people,dc=example,dc=org".
    bind_dn (str): Service account DN for search+bind mode (password = provider secret).
    search_base (str): Search base for search+bind mode.
    search_filter (str): Search filter template, default "(uid={username})".
    username_attr (str): Attribute holding the canonical username (default "uid").
    name_attr (str): Attribute holding the display name (default "cn").

Either ``user_dn_template`` (direct bind) or ``bind_dn``+``search_base``
(search+bind) must be configured.
"""

from __future__ import annotations

import ssl
from typing import TYPE_CHECKING

from auth.base_authenticator import BaseAuthenticator, ExternalIdentity
from ldap3 import ALL, BASE, SUBTREE, Connection, Server, Tls
from ldap3.utils.conv import escape_filter_chars
from ldap3.utils.dn import escape_rdn, parse_dn
from managers import log_manager

if TYPE_CHECKING:
    from model.auth_provider import AuthProvider


def normalize_dn(dn: str) -> str:
    r"""Bring the name of a directory entry to one spelling, for use as its external id.

    A directory compares names without regard to case or to spaces around the separators, so
    one entry can be written many ways: "uid=Alice,ou=People,dc=example,dc=org" and
    "UID=alice, OU=people, DC=example, DC=org" are the same person. Stored as written, each
    spelling was an identity of its own - the second one refused, or given a second account.

    The same function is applied to what is stored and to what is matched (see
    ``UserAuthIdentity.id_normalizer``); normalizing twice changes nothing. Escapes are kept as
    written. What a direct bind uses instead of a DN (an Active Directory ``name@domain`` or
    ``DOMAIN\name``) is folded as a whole.

    Args:
        dn (str): The DN as the server returned it, or as it was sent for the bind.

    Returns:
        str: The DN with attribute types and values case-folded and no optional spaces.
    """
    # Folded before it is taken apart, so that a second pass sees what the first one produced.
    text = str(dn).strip().casefold()
    try:
        parts = parse_dn(text, escape=False, strip=True)
    except Exception:  # not a DN: there is nothing to take apart
        return text
    return "".join(f"{attribute}={value}{separator}" for attribute, value, separator in parts)


class LDAPAuthenticator(BaseAuthenticator):
    """Authenticate users against the LDAP server configured on an auth provider."""

    def __init__(self, provider: AuthProvider) -> None:
        """Initialize the authenticator from a provider row.

        Args:
            provider (AuthProvider): The LDAP-kind provider configuration.
        """
        self.provider = provider
        self.config = provider.config or {}

    def _transport(self) -> str:
        """How the connection is protected: "ldaps", "starttls" or "plain".

        The URL scheme and ``use_tls`` used to disagree silently: ldap3 follows the scheme, so
        ``ldap://`` with "Use TLS" on sent the bind password in clear text, and ``ldaps://`` with
        it off encrypted the connection but checked no certificate at all.
        """
        url = str(self.config.get("server_url") or "").strip().lower()
        use_tls = bool(self.config.get("use_tls", True))
        if url.startswith("ldaps://"):
            return "ldaps"
        if url.startswith("ldap://"):
            return "starttls" if use_tls else "plain"
        return "ldaps" if use_tls else "plain"

    def _tls(self) -> Tls:
        """TLS settings that check the server's certificate (against ``ca_cert`` when given)."""
        ca_cert = self.config.get("ca_cert") or None
        return Tls(ca_certs_data=ca_cert, validate=ssl.CERT_REQUIRED, version=ssl.PROTOCOL_TLSv1_2)

    def _build_server(self) -> Server:
        """Build the ldap3 Server from the provider configuration."""
        transport = self._transport()
        tls = None if transport == "plain" else self._tls()
        return Server(self.config.get("server_url"), use_ssl=transport == "ldaps", tls=tls, get_info=ALL)

    def _connection(self, server: Server, user: str, password: str) -> Connection:
        """An unbound connection, already upgraded with StartTLS when the transport asks for it.

        Referrals are not followed: ldap3 would bind to whichever host a referral names with the
        same DN and password, over whatever transport the referral URL says and without our CA.

        Raises:
            ConnectionError: When the server does not take StartTLS: nothing is sent in clear.
        """
        conn = Connection(server, user=user, password=password, read_only=True, auto_referrals=False)
        if self._transport() == "starttls":
            conn.open()
            if not conn.start_tls():
                msg = f"LDAP server of provider '{self.provider.name}' refused StartTLS"
                raise ConnectionError(msg)
        return conn

    def _fetch_entry(self, conn: Connection, dn: str) -> tuple[str | None, dict]:
        """Read the user's entry after a successful bind: its DN as the server writes it, and its attributes.

        Args:
            conn (Connection): A bound connection able to read the entry.
            dn (str): The user's DN, as it was sent for the bind.

        Returns:
            tuple: The entry's DN from the server (None when the entry could not be read) and
                its attributes (possibly empty).
        """
        attributes = [self.config.get("username_attr") or "uid", self.config.get("name_attr") or "cn", "mail"]
        try:
            if conn.search(dn, "(objectClass=*)", search_scope=BASE, attributes=attributes) and conn.entries:
                return conn.entries[0].entry_dn or None, conn.entries[0].entry_attributes_as_dict
        except Exception as ex:
            log_manager.store_auth_error_activity(f"LDAP attribute lookup failed for {dn}", ex)
        return None, {}

    def _identity_from_entry(self, login_username: str, dn: str, entry: dict) -> ExternalIdentity:
        """Build the external identity from an LDAP entry.

        Args:
            login_username (str): The username typed at login.
            dn (str): The entry DN; in one spelling (see ``normalize_dn``) it is the stable external id.
            entry (dict): The entry attributes.
        """

        def first(attr: str) -> str | None:
            values = entry.get(attr) or []
            return values[0] if values else None

        username = first(self.config.get("username_attr") or "uid") or login_username
        return ExternalIdentity(
            username=username,
            external_id=normalize_dn(dn),
            name=first(self.config.get("name_attr") or "cn"),
            email=first("mail"),
        )

    @staticmethod
    def _bind_failure_reason(conn: Connection) -> str:
        """Best-effort readable reason why ``conn.bind()`` returned False.

        ldap3 populates ``conn.last_error`` and ``conn.result`` (a dict whose
        ``description`` carries the server's LDAP result code, e.g.
        ``invalidCredentials``) when a bind is rejected. Surface both so an
        admin debugging a misconfigured provider sees what the LDAP server
        actually said instead of a bare "Authentication failed".
        """
        parts: list[str] = []
        error = getattr(conn, "last_error", None)
        if error:
            parts.append(f"last_error={error}")
        result = getattr(conn, "result", None) or {}
        if isinstance(result, dict):
            description = result.get("description")
            if description:
                parts.append(f"description={description}")
            code = result.get("result")
            if code not in (None, "", 0, "success"):
                parts.append(f"code={code}")
        return ", ".join(parts).strip() or "no error reported"

    def verify(self, credentials: dict) -> ExternalIdentity | None:
        """Try to authenticate the user against the LDAP server.

        Args:
            credentials (dict): The user's credentials.

        Returns:
            ExternalIdentity: The authenticated identity, or None on failure.
        """
        username = credentials["username"]
        password = credentials["password"]
        if not password:
            return None
        try:
            server = self._build_server()
            if self.config.get("user_dn_template"):
                return self._verify_direct_bind(server, username, password)
            if self.config.get("bind_dn") and self.config.get("search_base"):
                return self._verify_search_bind(server, username, password)
            log_manager.store_auth_error_activity(
                f"LDAP provider '{self.provider.name}' has neither user_dn_template nor bind_dn/search_base",
            )
        except Exception as ex:
            log_manager.store_auth_error_activity(f"LDAP authentication error for provider '{self.provider.name}'", ex)
        return None

    def _direct_bind_dn(self, username: str) -> str:
        r"""Build the user DN for direct bind from the configured template or base DN.

        ``user_dn_template`` may be either:
          * a full template with a ``{username}`` placeholder, e.g.
            ``uid={username},ou=people,dc=example,dc=org`` (explicit form), or
          * a plain base DN, e.g. ``ou=people,dc=example,dc=org`` (base-DN
            form), in which case the bind DN is auto-constructed as
            ``<username_attr>=<username>,<base_dn>`` using the configured
            ``username_attr`` (default ``uid``). This avoids asking the admin
            to repeat the RDN attribute they already declared in
            ``username_attr``.

        The username is escaped per RFC 4514 (ldap3 ``escape_rdn``) in both
        forms, so a username containing ``,`` ``+`` ``=`` ``\"`` etc. cannot
        inject DN components. The explicit form used to escape it as a search
        filter value, which leaves ``,`` and ``+`` alone: ``mallory,ou=contractors``
        then bound as an entry of a branch below the one the template names.
        """
        template = self.config["user_dn_template"]
        if "{username}" in template:
            return template.format(username=escape_rdn(username))
        username_attr = self.config.get("username_attr") or "uid"
        return f"{username_attr}={escape_rdn(username)},{template}"

    def _verify_direct_bind(self, server: Server, username: str, password: str) -> ExternalIdentity | None:
        """Authenticate by binding directly with a DN built from the template.

        The identity is the entry the server bound, under the DN the server gives it: the DN
        sent for the bind carries the name as it was typed ("Alice", "alice"), and each
        spelling used to become an identity of its own. Where the entry cannot be read back,
        the DN that was sent is all there is; ``normalize_dn`` makes its spellings one.
        """
        dn = self._direct_bind_dn(username)
        conn = self._connection(server, dn, password)
        if not conn.bind():
            log_manager.store_auth_error_activity(
                f"LDAP user bind failed for provider '{self.provider.name}', user '{username}' (DN: '{dn}'): "
                f"{self._bind_failure_reason(conn)}",
            )
            return None
        entry_dn, entry = self._fetch_entry(conn, dn)
        conn.unbind()
        return self._identity_from_entry(username, entry_dn or dn, entry)

    def _verify_search_bind(self, server: Server, username: str, password: str) -> ExternalIdentity | None:
        """Authenticate by finding the user with a service account, then rebinding."""
        service_conn = self._connection(server, self.config["bind_dn"], self.provider.get_secret_plaintext())
        if not service_conn.bind():
            log_manager.store_auth_error_activity(
                f"LDAP service bind failed for provider '{self.provider.name}' (bind_dn: '{self.config['bind_dn']}'): "
                f"{self._bind_failure_reason(service_conn)}",
            )
            return None
        search_filter = (self.config.get("search_filter") or "(uid={username})").format(username=escape_filter_chars(username))
        found = service_conn.search(
            self.config["search_base"],
            search_filter,
            search_scope=SUBTREE,
            attributes=[self.config.get("username_attr") or "uid", self.config.get("name_attr") or "cn", "mail"],
        )
        if not found or not service_conn.entries:
            log_manager.store_auth_error_activity(
                f"LDAP search matched no entries for provider '{self.provider.name}', user '{username}' "
                f"(search_base: '{self.config['search_base']}', filter: '{search_filter}')",
            )
            service_conn.unbind()
            return None
        entry = service_conn.entries[0]
        dn = entry.entry_dn
        attributes = entry.entry_attributes_as_dict
        service_conn.unbind()

        user_conn = self._connection(server, dn, password)
        if not user_conn.bind():
            log_manager.store_auth_error_activity(
                f"LDAP user bind failed for provider '{self.provider.name}', user '{username}' (DN: '{dn}'): "
                f"{self._bind_failure_reason(user_conn)}",
            )
            return None
        user_conn.unbind()
        return self._identity_from_entry(username, dn, attributes)
