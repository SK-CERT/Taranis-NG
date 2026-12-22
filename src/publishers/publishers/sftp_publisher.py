"""Publisher for SFTP server."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from paramiko.pkey import PKey


import mimetypes
import time
from base64 import b64decode
from datetime import datetime
from http import HTTPStatus
from io import BytesIO
from pathlib import Path

import paramiko
from managers.key_files import unreadable_key_error
from managers.ssh_host_keys import apply_host_key_policy
from shared.common import TZ
from shared.config_publisher import ConfigPublisher
from shared.log_manager import logger

from .base_publisher import BasePublisher

# Seconds the command run after an upload may take. Core waits 60 for the whole publication.
COMMAND_TIMEOUT = 30


class SFTPPublisher(BasePublisher):
    """SFTP Publisher class."""

    publisher_type = "SFTP_PUBLISHER"
    config = ConfigPublisher().get_config_by_type(publisher_type)
    name = config.name
    description = config.description
    parameters = config.parameters

    def publish(self, publisher_input: dict) -> tuple[dict, HTTPStatus]:
        """Publish to SFTP server.

        This method publishes the data to the SFTP server based on the provided input.

        Args:
            publisher_input (PublisherInput): The input data for the publisher.

        Raises:
            Exception: If there is an error during the publishing process.

        """
        self.logger = logger
        self.logger.log_prefix = f"{self.name} '{publisher_input.name}'"
        url = publisher_input.param_key_values["SFTP_URL"]
        port = publisher_input.param_key_values["PORT"]
        username = publisher_input.param_key_values["USERNAME"]
        password = publisher_input.param_key_values["PASSWORD"]
        path = publisher_input.param_key_values["PATH"]
        filename = publisher_input.param_key_values["FILENAME"]
        command = publisher_input.param_key_values["COMMAND"]
        ssh_key = publisher_input.param_key_values["SSH_KEY"]
        ssh_key_password = publisher_input.param_key_values["SSH_KEY_PASSWORD"]

        now = datetime.now(TZ).strftime("%Y%m%d%H%M%S")

        def _get_key(key_path: str, ssh_key_password: str | None) -> PKey:
            """Load the configured private key, trying every type paramiko supports.

            Args:
                key_path (str): Path to the private key, absolute or relative to the
                    publishers working directory.
                ssh_key_password (str | None): Passphrase, if the key is encrypted.

            Returns:
                PKey: The loaded private key.

            Raises:
                OSError: The key file cannot be read.
                paramiko.ssh_exception.SSHException: The file is not a private key of
                    any supported type, or its passphrase is missing or wrong.
            """
            resolved = str(Path(key_path).resolve())
            # An unset channel field arrives as "", which paramiko takes for a real
            # passphrase and fails deep in bcrypt with "password and salt must not
            # be empty". None gets the meaningful "private key file is encrypted".
            ssh_key_password = ssh_key_password or None
            last_error = None
            # paramiko 5 dropped DSSKey along with DSA support, so these three are
            # every private key type it can still load.
            key_classes = (paramiko.RSAKey, paramiko.Ed25519Key, paramiko.ECDSAKey)
            for key_class in key_classes:
                try:
                    return key_class(filename=resolved, password=ssh_key_password)
                except paramiko.PasswordRequiredException:
                    # The OpenSSH envelope is decrypted before the key type inside it
                    # matters, so no other class gets further with this passphrase.
                    raise
                except paramiko.ssh_exception.SSHException as error:
                    last_error = error
                except OSError as error:
                    raise unreadable_key_error(key_path, "SSH key", error) from error
            supported = ", ".join(key_class.__name__.removesuffix("Key") for key_class in key_classes)
            msg = f"{resolved} is not a private key of any supported type ({supported}): {last_error}"
            raise paramiko.ssh_exception.SSHException(msg)

        try:
            # decide filename and extension
            mime_type = publisher_input.mime_type[:]
            file_extension = mimetypes.guess_extension(mime_type)
            filename = f"{filename}{file_extension}" if filename else f"file_{now}{file_extension}"
            full_path = Path(path) / filename

            # fill file with data
            data = publisher_input.data[:]
            bytes_data = b64decode(data, validate=True)
            file_object = BytesIO(bytes_data)

            # The port is a number from here on. Paramiko looks a pinned host key up under the
            # bare host name only when the port *equals* 22; the string "22" made it look under
            # "[host]:22", so a channel with a pinned key and its port typed in always failed.
            port = int(str(port).strip()) if str(port or "").strip() else 22

            # determine SSH key type
            ssh_key = _get_key(ssh_key, ssh_key_password) if ssh_key else None

            ssh = paramiko.SSHClient()
            apply_host_key_policy(ssh, publisher_input.param_key_values.get("HOST_KEY"), url, port, self.logger)
            self.logger.debug(f"Connecting to {url}, port {port}, user {username}")
            if ssh_key:
                ssh.connect(hostname=url, port=port, username=username, pkey=ssh_key)
            else:
                ssh.connect(hostname=url, port=port, username=username, password=password)
            sftp = ssh.open_sftp()
            self.logger.info(f"Successfully connected to {url} on port {port}")
            status = HTTPStatus.OK
            try:
                sftp.putfo(file_object, f"{full_path}", confirm=True)
                msg = f"Data saved to {full_path} on remote machine"
                self.logger.info(msg)
            except Exception as error:
                msg = f"Failed to save data to {full_path} on remote machine"
                self.logger.exception(f"{msg}: {error}")
                status = HTTPStatus.INTERNAL_SERVER_ERROR
            # Only after an upload that worked: the command is there for the file just saved, and
            # its message would replace the reason the upload failed.
            if command and status == HTTPStatus.OK:
                try:
                    # exec_command() only starts the command. Not waited for, a command that
                    # failed, or was cut off when this connection closed, counted as executed.
                    _stdin, stdout, _stderr = ssh.exec_command(command, timeout=COMMAND_TIMEOUT)
                    channel = stdout.channel
                    deadline = time.monotonic() + COMMAND_TIMEOUT
                    while not channel.exit_status_ready() and time.monotonic() < deadline:
                        time.sleep(0.1)
                    if not channel.exit_status_ready():
                        msg = f"Command {command} did not finish within {COMMAND_TIMEOUT} seconds on remote machine"
                        self.logger.error(msg)
                        status = HTTPStatus.INTERNAL_SERVER_ERROR
                    elif exit_status := channel.recv_exit_status():
                        details = channel.recv_stderr(1000).decode(errors="replace").strip() if channel.recv_stderr_ready() else ""
                        msg = f"Command {command} failed on remote machine with exit status {exit_status}"
                        msg += f": {details}" if details else ""
                        self.logger.error(msg)
                        status = HTTPStatus.INTERNAL_SERVER_ERROR
                    else:
                        msg = f"Command {command} executed on remote machine"
                        self.logger.info(msg)
                except Exception as error:
                    msg = f"Failed to execute command {command} on remote machine"
                    self.logger.exception(f"{msg}:: {error}")
                    status = HTTPStatus.INTERNAL_SERVER_ERROR
            sftp.close()
            type_msg = "message" if status == HTTPStatus.OK else "error"
            return {type_msg: msg}, status

        except Exception as error:
            self.logger.exception(f"Error: {error}")
            return {"error": str(error)}, HTTPStatus.INTERNAL_SERVER_ERROR
