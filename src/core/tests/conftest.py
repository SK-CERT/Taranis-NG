"""Pytest bootstrap for the core package.

The core modules read their Docker secrets from ``/run/secrets`` at import time
(``config.Config`` reads them in its class body, and ``managers.crypto_manager``
derives a key from them on import). Tests neither have nor need those secrets, so
a lightweight stub ``config`` module is injected before any application module is
imported: every ``Config.<ATTR>`` yields a throwaway string, which is all the
import-time code requires. This keeps the tests filesystem- and stack-independent
- they never touch ``/run/secrets`` or a database.
"""

from __future__ import annotations

import sys
import types
from typing import TYPE_CHECKING, ClassVar

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from auth.saml_authenticator import SamlAuthenticator

if "config" not in sys.modules:

    class _AnyConfig(type):
        """Metaclass yielding a throwaway value for any Config attribute access."""

        def __getattr__(cls, name: str) -> str:
            return "test-value"

    _module = types.ModuleType("config")

    class Config(metaclass=_AnyConfig):
        """Stub of ``config.Config`` for import-time use in tests."""

        # Declared explicitly because the metaclass fallback hands back a string,
        # and code that iterates this list would then silently walk its characters
        # instead of failing. Empty is also the production default: CORS is off
        # unless TARANIS_NG_CORS_ORIGINS names the origins to trust.
        CORS_ORIGINS: ClassVar[list[str]] = []
        # Empty, as in production: the CVE Services account's own URL is used, not an override.
        CVE_SERVICES_URL: ClassVar[str] = ""
        # HS256 wants a key of at least 32 bytes; PyJWT warns about the 10-byte fallback value.
        JWT_SECRET_KEY: ClassVar[str] = "core-tests-jwt-secret-key-of-32-bytes-or-more"

    _module.Config = Config
    sys.modules["config"] = _module


@pytest.fixture
def make_authenticator() -> Callable[..., SamlAuthenticator]:
    """Return a factory building a SamlAuthenticator around a fake provider row.

    The provider is a lightweight stand-in (id, name, config, secret) so no
    database is involved.
    """

    def _make(config: dict, *, name: str = "Taranis NG", provider_id: int = 1, secret: str | None = None) -> SamlAuthenticator:
        from auth.saml_authenticator import SamlAuthenticator  # noqa: PLC0415 - after the stub config is in place

        provider = types.SimpleNamespace(id=provider_id, name=name, config=config)
        provider.get_secret_plaintext = lambda: secret
        return SamlAuthenticator(provider)

    return _make


@pytest.fixture(autouse=True)
def _clear_federation_cache() -> Iterator[None]:
    """Isolate the in-process federation metadata cache between tests."""
    yield
    from auth import saml_federation  # noqa: PLC0415

    saml_federation._cache.clear()
