"""The command an SFTP channel runs after the upload.

``exec_command`` only starts a command. The publisher did not wait for it, so a command that
failed - or was cut off when the connection closed behind it - was reported as executed. And
it was started after a failed upload too, to act on a file that was not there. No SFTP server
is asked here: paramiko's client is replaced.
"""

from __future__ import annotations

import time
from http import HTTPStatus
from typing import TYPE_CHECKING

import paramiko
import pytest
from publishers.sftp_publisher import SFTPPublisher

from publishers import sftp_publisher

if TYPE_CHECKING:
    from collections.abc import Callable


class FakeChannel:
    """The channel a command runs on: when it ends, how, and what it wrote to stderr."""

    def __init__(self, exit_status: int | None, stderr: bytes = b"", ready_after: int = 0) -> None:
        """A command that ends with ``exit_status`` after ``ready_after`` looks; None never ends."""
        self.exit_status = exit_status
        self.stderr = stderr
        self.looks_left = ready_after

    def exit_status_ready(self) -> bool:
        """Whether the command has ended."""
        if self.exit_status is None:
            return False
        self.looks_left -= 1
        return self.looks_left < 0

    def recv_exit_status(self) -> int:
        """The exit status; real paramiko would wait here for a command still running."""
        assert self.exit_status is not None, "waited without a limit for a command that never ends"
        return self.exit_status

    def recv_stderr_ready(self) -> bool:
        """Whether the command wrote to stderr."""
        return bool(self.stderr)

    def recv_stderr(self, size: int) -> bytes:
        """What it wrote."""
        return self.stderr[:size]


class FakeSFTP:
    """The SFTP channel: uploads work unless told to fail."""

    def __init__(self, upload_error: Exception | None) -> None:
        """Keep how the upload ends."""
        self.upload_error = upload_error
        self.uploaded: list[str] = []

    def putfo(self, _file_object: object, path: str, confirm: bool = True) -> None:  # noqa: ARG002 - paramiko's signature
        """Store the file, or fail."""
        if self.upload_error:
            raise self.upload_error
        self.uploaded.append(path)

    def close(self) -> None:
        """Close the channel."""


@pytest.fixture
def publish(monkeypatch: pytest.MonkeyPatch, publisher_input: Callable[..., object]) -> Callable[..., tuple[dict, HTTPStatus, list]]:
    """Publish to an SFTP server whose command and upload behave as told; returns the result and the commands run."""

    def _publish(channel: FakeChannel | None = None, upload_error: Exception | None = None, command: str = "refresh-site") -> tuple:
        commands: list[tuple[str, dict]] = []

        class FakeSSHClient:
            def set_missing_host_key_policy(self, _policy: object) -> None:
                pass

            def get_host_keys(self) -> dict:
                return {}

            def connect(self, **_kwargs: object) -> None:
                pass

            def open_sftp(self) -> FakeSFTP:
                return FakeSFTP(upload_error)

            def exec_command(self, command: str, **kwargs: object) -> tuple:
                commands.append((command, kwargs))
                stream = type("Stream", (), {"channel": channel})()
                return stream, stream, stream

        monkeypatch.setattr(paramiko, "SSHClient", FakeSSHClient)
        monkeypatch.setattr(time, "sleep", lambda _seconds: None)
        values = {"SFTP_URL": "sftp.example.org", "PORT": "22", "USERNAME": "taranis", "PASSWORD": "secret-value", "PATH": "/upload"}
        values |= {"FILENAME": "report", "COMMAND": command, "SSH_KEY": "", "SSH_KEY_PASSWORD": "", "HOST_KEY": ""}
        body, status = SFTPPublisher().publish(publisher_input(**values))
        return body, status, commands

    return _publish


def test_a_command_that_succeeds_is_reported_after_it_has_ended(publish: Callable) -> None:
    channel = FakeChannel(exit_status=0, ready_after=3)

    body, status, commands = publish(channel)

    assert (body, status) == ({"message": "Command refresh-site executed on remote machine"}, HTTPStatus.OK)
    assert commands == [("refresh-site", {"timeout": sftp_publisher.COMMAND_TIMEOUT})]
    assert channel.looks_left < 0  # it was waited for


def test_a_command_that_fails_is_reported_as_a_failure(publish: Callable) -> None:
    body, status, _commands = publish(FakeChannel(exit_status=2, stderr=b"refresh-site: no such site\n"))

    assert status == HTTPStatus.INTERNAL_SERVER_ERROR
    assert body == {"error": "Command refresh-site failed on remote machine with exit status 2: refresh-site: no such site"}


def test_a_command_that_fails_silently_is_reported_with_its_exit_status(publish: Callable) -> None:
    body, status, _commands = publish(FakeChannel(exit_status=127))

    assert status == HTTPStatus.INTERNAL_SERVER_ERROR
    assert body == {"error": "Command refresh-site failed on remote machine with exit status 127"}


def test_a_command_that_does_not_end_is_given_up_on(publish: Callable, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sftp_publisher, "COMMAND_TIMEOUT", 0.05)

    body, status, _commands = publish(FakeChannel(exit_status=None))

    assert status == HTTPStatus.INTERNAL_SERVER_ERROR
    assert body == {"error": "Command refresh-site did not finish within 0.05 seconds on remote machine"}


def test_the_command_is_not_run_after_a_failed_upload(publish: Callable) -> None:
    body, status, commands = publish(FakeChannel(exit_status=0), upload_error=OSError("No space left on device"))

    assert commands == []
    assert status == HTTPStatus.INTERNAL_SERVER_ERROR
    # The reason the upload failed is what is reported, not a command that ran.
    assert body == {"error": "Failed to save data to /upload/report.json on remote machine"}


def test_without_a_command_an_upload_is_a_success(publish: Callable) -> None:
    body, status, commands = publish(command="")

    assert commands == []
    assert (body, status) == ({"message": "Data saved to /upload/report.json on remote machine"}, HTTPStatus.OK)
