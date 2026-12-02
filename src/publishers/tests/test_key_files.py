"""The shared diagnostic for a key file a channel names but the publisher cannot read.

Both publishers that read a mounted key report the failure through
``unreadable_key_error``, so what an operator is told - which path was actually
opened, and that an unprivileged service could not open it - is asserted here
once.
"""

from __future__ import annotations

import errno
import os
from pathlib import Path

import pytest
from managers.key_files import unreadable_key_error

# Naming the uid only makes sense where uids exist.
posix = pytest.mark.skipif(not hasattr(os, "getuid"), reason="os.getuid is POSIX-only")


def _permission_denied(path: str) -> PermissionError:
    """Build the error the OS raises for a file the service may not read."""
    return PermissionError(errno.EACCES, os.strerror(errno.EACCES), path)


def _not_found(path: str) -> FileNotFoundError:
    """Build the error the OS raises for a path that does not exist."""
    return FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), path)


def test_relative_path_is_reported_as_the_absolute_one_opened() -> None:
    """A channel's relative path means nothing outside the container; resolve it.

    The failure that prompted this named ``crypto/taranis``, which exists
    nowhere the operator could look - it is ``/app/crypto/taranis`` inside the
    publishers image.
    """
    error = unreadable_key_error("crypto/taranis", "SSH key", _permission_denied("crypto/taranis"))

    reported = str(error)
    resolved = Path("crypto/taranis").resolve()
    assert str(resolved) in reported
    # The path is reported absolute, never as the bare relative string given. On POSIX
    # that means it starts with "/", on Windows with a drive anchor.
    assert f" at {resolved.anchor}" in reported


@posix
def test_permission_denied_names_the_uid_and_the_remedy() -> None:
    """The service no longer runs as root, so say so and how to fix it."""
    message = str(unreadable_key_error("/app/crypto/taranis", "SSH key", _permission_denied("/app/crypto/taranis")))

    uid = os.getuid()
    assert "Permission denied" in message
    assert "only root can read is unusable" in message
    assert f"runs as {uid}" in message
    assert f"chown {uid}" in message


def test_permission_denied_without_posix_ownership_still_explains_the_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """Where there is no uid to name, the service is described generically instead of crashing."""
    monkeypatch.setattr("managers.key_files._get_uid", lambda: None)

    message = str(unreadable_key_error("/app/crypto/taranis", "SSH key", _permission_denied("/app/crypto/taranis")))

    assert "Permission denied" in message
    assert "runs as an unprivileged user" in message


def test_other_errors_do_not_claim_a_permission_problem() -> None:
    """A missing key is not an ownership problem; do not send the operator chowning."""
    message = str(unreadable_key_error("/app/crypto/typo", "SSH key", _not_found("/app/crypto/typo")))

    assert "No such file or directory" in message
    assert "chown" not in message
    assert "uid" not in message


def test_description_identifies_which_configured_file_failed() -> None:
    """A channel can name three key files; the message has to say which one."""
    path = "/app/crypto/sign.pem"

    assert "email signing key" in str(unreadable_key_error(path, "email signing key", _not_found(path)))
    assert "SSH key" in str(unreadable_key_error(path, "SSH key", _not_found(path)))


def test_the_original_error_is_available_as_the_cause() -> None:
    """The replacement carries the message; the original still carries the errno."""
    original = _permission_denied("/app/crypto/taranis")
    replacement = unreadable_key_error("/app/crypto/taranis", "SSH key", original)

    with pytest.raises(OSError, match="Cannot read the SSH key") as caught:
        raise replacement from original

    assert caught.value.__cause__ is original
    assert caught.value.__cause__.errno == errno.EACCES
