"""Module containing functions to log the activities of the core."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from model.user import User

import hashlib
import json
import logging.handlers
import os
import re
from base64 import b64decode, b64encode
from logging import getLogger

from Cryptodome.Cipher import AES
from Cryptodome.Random import get_random_bytes
from flask import request
from managers import ip_allowlist
from managers.db_manager import db
from model.log_record import LogRecord
from shared.log import TaranisLogger

# setup logger level
taranis_logging_level_str = os.environ.get("TARANIS_LOG_LEVEL", "DEBUG")
modules_logging_level_str = os.environ.get("MODULES_LOG_LEVEL", "WARNING")
syslog_addr = os.environ.get("SYSLOG_ADDRESS")

logger = TaranisLogger(taranis_logging_level_str, modules_logging_level_str, colored=True, syslog_address=syslog_addr)

logging_level = getattr(logging, taranis_logging_level_str.upper(), logging.INFO)
# setup Flask logger
gunicorn_logger = getLogger("gunicorn.error")
gunicorn_logger.setLevel(logging_level)

# setup syslog logger
sys_logger = logging.getLogger("SysLogger")
sys_logger.setLevel(logging_level)
# DEBUG SQL Queries
if os.getenv("DEBUG_SQL", "false").lower() == "true":
    sql_logger = logging.getLogger("sqlalchemy.engine")
    sql_logger.setLevel(logging.INFO)


# LOG_SENSITIVE_DATA=no (or undefined) - remove sensitive data
# LOG_SENSITIVE_DATA=encrypt:abcdefg - encrypt the sensitive data with supplied passphrase
# LOG_SENSITIVE_DATA=yes - log all data as-is
def sensitive_value(value: str) -> str:
    """Encrypt or mask sensitive data based on the logging mode.

    Args:
        value (str): The sensitive data to be encrypted or masked.

    Returns:
        (str): The encrypted string if logging mode is set to 'encrypt', the masked string if logging mode is set to 'no',
          or the original value if logging mode is set to 'yes'.
    """
    logging_mode = os.environ.get("LOG_SENSITIVE_DATA", "no")
    if logging_mode.lower() == "yes":
        return value
    if logging_mode.startswith("encrypt:"):
        key = logging_mode.split(":")[1]
        salt = get_random_bytes(AES.block_size)
        private_key = hashlib.scrypt(key.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
        cipher_config = AES.new(private_key, AES.MODE_GCM)
        cipher_text, tag = cipher_config.encrypt_and_digest(bytes(value, "utf-8"))
        encrypted_dict = {
            "cipher_text": b64encode(cipher_text).decode("utf-8"),
            "salt": b64encode(salt).decode("utf-8"),
            "nonce": b64encode(cipher_config.nonce).decode("utf-8"),
            "tag": b64encode(tag).decode("utf-8"),
        }
        return f"{encrypted_dict['cipher_text']}*{encrypted_dict['salt']}*{encrypted_dict['nonce']}*{encrypted_dict['tag']}"

    return "•••••"


# source: https://github.com/gdavid7/cryptocode/blob/main/cryptocode.py
# TODO (*): add a command line wrapper around this function
def decrypt(enc_dict: str, password: str) -> str:
    """Decrypt the given encrypted dictionary using the provided password.

    Args:
        enc_dict (str): The encrypted dictionary in the format "cipher_text*salt*nonce*tag".
        password (str): The password used to generate the private key.

    Returns:
        (str): The decrypted text.
    """
    enc_dict = enc_dict.split("*")
    try:
        enc_dict = {
            "cipher_text": enc_dict[0],
            "salt": enc_dict[1],
            "nonce": enc_dict[2],
            "tag": enc_dict[3],
        }

        # decode the dictionary entries from base64
        salt = b64decode(enc_dict["salt"])
        cipher_text = b64decode(enc_dict["cipher_text"])
        nonce = b64decode(enc_dict["nonce"])
        tag = b64decode(enc_dict["tag"])

        # generate the private key from the password and salt
        private_key = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)

        # create the cipher config
        cipher = AES.new(private_key, AES.MODE_GCM, nonce=nonce)

        # decrypt the cipher text
        decrypted = cipher.decrypt_and_verify(cipher_text, tag)
    except:  # noqa: E722
        return ""

    return decrypted.decode("UTF-8")


# Request bodies we are willing to log verbatim. Anything else - an upload, an
# octet-stream - is summarised by _request_body_for_log instead of dumped.
_TEXTUAL_MIMETYPES = frozenset({"", "application/json", "application/x-www-form-urlencoded", "text/plain"})
# The longest body read for the log. The record keeps 4 kB of it; this also runs for requests
# that were refused (a failed sign-in, a bad token), and reading a body of the full application
# limit there would let anyone have core hold that much in memory.
_LOGGED_BODY_BYTES = 64 * 1024


def _request_body_for_log() -> bytes | str:
    """Return something loggable for the current request body.

    Only used when a caller passed no ``request_data`` of its own. A file upload
    must never reach the log verbatim: the body is the file, so the record would
    hold kilobytes of image bytes, and PostgreSQL rejects the insert outright
    because a text column cannot contain NUL. Summarise those instead.

    Note that the body is readable here at all only because ``auth_required``
    calls ``get_json(force=True)``, which reads and caches it regardless of
    content type.

    Returns:
        bytes | str: The raw body for textual requests, or a short summary.
    """
    if request.mimetype in _TEXTUAL_MIMETYPES:
        declared = request.content_length
        # A body sent in chunks declares no length: it may be as long as the application allows.
        chunked = declared is None and "chunked" in request.headers.get("Transfer-Encoding", "").lower()
        if not chunked and (declared or 0) <= _LOGGED_BODY_BYTES:
            return request.data
        # Long, or of unknown length: described, not read.
        size = "sent in chunks" if chunked else f"{declared} bytes"
        return f"<{request.mimetype or 'untyped'} body, {size}>"

    described = ""
    try:
        described = ", ".join(f"{field}={file.filename!r} ({file.mimetype})" for field, file in request.files.items())
    except Exception:  # form parsing is best-effort; never break logging over it
        described = ""
    return f"<{request.mimetype or 'binary'} body, {request.content_length or 0} bytes{': ' + described if described else ''}>"


def generate_escaped_data(request_data: dict) -> str:
    """Generate escaped data from the given request data.

    Prepare the "data" argument for logging: use request.body or supplied parameter, strip whitespace, truncate to 4k of text.

    When ``request_data`` is ``None``, the raw request body (``request.data``)
    is used. Because login and other auth endpoints put credentials directly in
    the JSON body (e.g. ``{"username": ..., "password": ...}``) and many auth
    error call sites pass no ``request_data``, the fallback body is parsed and
    known-sensitive keys are redacted via :func:`sensitive_value` before logging
    — never dump the raw body verbatim.

    Args:
        request_data: The request data to generate escaped data from.

    Returns:
        data (str): The generated escaped data.
    """
    if request_data is None:
        request_data = _request_body_for_log()

    if request_data is None:
        return ""

    data = request_data
    if isinstance(data, (dict, list)):
        # Callers holding a parsed body (e.g. the API authorization wrapper)
        # pass it verbatim - redact it the same way as a raw JSON body so no
        # path dodges the masking.
        data = json.dumps(_redact_dict(data), ensure_ascii=False)
    elif isinstance(data, (bytes, bytearray)):
        data = _redact_sensitive_body(data.decode("utf-8", errors="replace"))
    else:
        data = str(data)

    data = data[:4096]
    # str.strip() rather than a trimming regex: `(^\s+)|(\s+$)` backtracks
    # quadratically on a long run of whitespace (CodeQL py/polynomial-redos).
    return re.sub(r"\s+", " ", data).strip()


# Keys whose values are redacted from logged request bodies. Lower-cased for
# case-insensitive matching. Covers login forms and other credential payloads.
_SENSITIVE_JSON_KEYS = {
    "password",
    "passwd",
    "secret",
    "client_secret",
    "api_key",
    "apikey",
    "token",
    "access_token",
    "refresh_token",
    "mfa_token",
    "credential",
    "credentials",
    "totp",
    "otp",
    # Completes MFA enrollment and so a login, for five minutes.
    "enroll_token",
    # A bearer token: clients of the product preview used to send theirs in its body.
    "jwt",
    # The feedback mail password of a public web (its config, and the test mail).
    "smtp_password",
    # TLS private keys: of a public web, and the default certificate's in the routing settings.
    "tls_key",
    "default_key",
}


def _redact_sensitive_body(raw: str) -> str:
    """Redact known-sensitive values from a JSON request body string.

    Falls back to the original string if the body is not valid JSON, so logging
    of non-JSON payloads is unaffected.

    Args:
        raw (str): The raw request body text.

    Returns:
        str: The body with sensitive values redacted (or the original text).
    """
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return raw
    parsed = _redact_dict(parsed)
    return json.dumps(parsed, ensure_ascii=False)


def _redact_dict(obj: object) -> object:
    """Return a copy of ``obj`` with sensitive key values redacted recursively."""
    if isinstance(obj, dict):
        return {key: (sensitive_value(value) if key.lower() in _SENSITIVE_JSON_KEYS else _redact_dict(value)) for key, value in obj.items()}
    if isinstance(obj, list):
        return [_redact_dict(item) for item in obj]
    return obj


def resolve_ip_address() -> str | None:
    """Resolve the IP address of the client making the request.

    It is the address the trusted proxies report (see :func:`managers.ip_allowlist.client_ip`).
    The ``X-Forwarded-For`` header is not read here: its first entry is whatever the client sent
    whenever a proxy appends to the header, so a client could choose the address it is logged with.

    Returns:
        ip_address (str | None): The IP address of the client; None when it is unknown.
    """
    return ip_allowlist.client_ip()


def resolve_method() -> str:
    """Return the HTTP method of the current request.

    Returns:
        (str): The HTTP method of the current request.
    """
    return request.method


def resolve_resource() -> str:
    """Resolve the resource path by removing any trailing question mark from the request's full path.

    Returns:
        (str): The resolved resource path.
    """
    fp_len = len(request.full_path)
    if request.full_path[fp_len - 1] == "?":
        return request.full_path[: fp_len - 1]
    return request.full_path


def store_activity(activity_type: str, activity_detail: str, request_data: dict | None = None) -> None:
    """Store an activity record in the log.

    Args:
        activity_type (str): The type of activity.
        activity_detail (str): The details of the activity.
        request_data (dict, optional): The data associated with the request.
    """
    store_record(None, None, None, None, None, None, activity_type, activity_detail, request_data)


def _recover_user() -> User | None:
    """Re-resolve the requesting user once the session is usable again.

    Callers pass ``get_user_from_jwt()``, which Python evaluates before this module gets to
    roll back. That lookup rolls back a session a failed flush left unusable, but a failed
    query leaves the database transaction aborted while the session still looks usable, so
    the lookup fails, hands back None, and the activity record loses its attribution.
    Retrying after the rollback recovers it.

    Returns:
        User | None: The requesting user, or None if there is genuinely no session.
    """
    try:
        # Imported here: auth_manager imports this module, so a module-level import is circular.
        from managers.auth_manager import get_user_from_jwt  # noqa: PLC0415

        return get_user_from_jwt()
    except Exception:
        # Logging must never be the thing that fails a request.
        return None


def _identify(user: User | None) -> tuple[int | None, str | None]:
    """Return (id, name) for an activity record, tolerating a user that could not be resolved.

    The callers pass `get_user_from_jwt()`, which returns None whenever the lookup fails -
    most notably when a failed flush has left the session unusable, which is exactly when
    the surrounding endpoint is trying to report its error. Dereferencing the user there
    replaced the intended error response with an AttributeError, so the caller's 400 turned
    into an opaque 500 and the real cause never reached the client.

    Args:
        user (User | None): The user associated with the activity, if one could be resolved.

    Returns:
        tuple[int | None, str | None]: The user's id and name, or (None, None).
    """
    if user is None:
        return None, None
    return user.id, user.name


def store_user_activity(user: User | None, activity_type: str, activity_detail: str, request_data: dict | None = None) -> None:
    """Store a user activity record in the log.

    Args:
        user (User | None): The user associated with the activity, if one could be resolved.
        activity_type (str): The type of activity.
        activity_detail (str): The details of the activity.
        request_data (dict, optional): The data associated with the request.
    """
    user_id, user_name = _identify(user)
    store_record(None, user_id, user_name, None, None, None, activity_type, activity_detail, request_data)


def store_access_error_activity(user: User | None, activity_detail: str, request_data: dict | None = None) -> None:
    """Store an access error activity record in the log.

    Args:
        user (User | None): The user associated with the activity, if one could be resolved.
        activity_detail (str): The details of the activity.
        request_data (dict, optional): The data associated with the request.
    """
    user_id, user_name = _identify(user)
    ip = resolve_ip_address()
    log_text = (
        f"TARANIS NG Access Error (IP: {ip}, User ID: {user_id}, User Name: {user_name}, Method: {resolve_method()},"
        f"Resource: {resolve_resource()}, Activity Detail: {activity_detail}, Activity Data: {generate_escaped_data(request_data)})"
    )
    if sys_logger is not None:
        try:
            sys_logger.critical(log_text)
        except Exception as ex:
            logger.exception(f"Storing access error failed: {ex}")

    db.session.rollback()
    store_record(ip, user_id, user_name, None, None, None, "ACCESS_ERROR", activity_detail, request_data)


def store_data_error_activity(
    user: User | None,
    activity_detail: str,
    exception: Exception | None = None,
    request_data: dict | None = None,
) -> None:
    """Store a data error activity record in the log.

    Args:
        user (User | None): The user associated with the activity, if one could be resolved.
        activity_detail (str): The details of the activity.
        exception (Exception): Exception object.
        request_data (dict, optional): The data associated with the request.
    """
    if exception:
        # .error, not .exception: `exception` is a parameter here, not a caught
        # exception, so .exception() would append a bogus "NoneType: None" traceback.
        logger.error(f"{activity_detail}: {exception}")
    db.session.rollback()
    user_id, user_name = _identify(user if user is not None else _recover_user())
    ip = resolve_ip_address()
    log_text = (
        f"TARANIS NG Data Error (IP: {ip}, User ID: {user_id}, User Name: {user_name}, Method: {resolve_method()}, "
        f"Resource: {resolve_resource()}, Activity Detail: {activity_detail}, Activity Data: {generate_escaped_data(request_data)})"
    )
    if sys_logger is not None:
        try:
            sys_logger.critical(log_text)
        except Exception as ex:
            logger.exception(f"Storing data error failed: {ex}")

    store_record(ip, user_id, user_name, None, None, None, "DATA_ERROR", activity_detail, request_data)


def store_data_error_activity_no_user(activity_detail: str, exception: Exception | None = None, request_data: dict | None = None) -> None:
    """Store a data error activity record in the log without a user.

    Args:
        activity_detail (str): The details of the activity.
        exception (Exception): Exception object.
        request_data (dict, optional): The data associated with the request.
    """
    if exception:
        # .error, not .exception: `exception` is a parameter here, not a caught
        # exception, so .exception() would append a bogus "NoneType: None" traceback.
        logger.error(f"{activity_detail}: {exception}")
    db.session.rollback()
    ip = resolve_ip_address()
    log_text = (
        f"TARANIS NG Public Access Data Error (IP: {ip}, Method: {resolve_method()}, Resource: {resolve_resource()}, "
        f"Activity Detail: {activity_detail}, Activity Data: {generate_escaped_data(request_data)})"
    )
    if sys_logger is not None:
        try:
            sys_logger.critical(log_text)
        except Exception as ex:
            logger.exception(f"Storing data error (no user) failed: {ex}")

    store_record(ip, None, None, None, None, None, "PUBLIC_ACCESS_DATA_ERROR", activity_detail, request_data)


def store_auth_error_activity(activity_detail: str, exception: Exception | None = None, request_data: dict | None = None) -> None:
    """Store an authentication error activity record in the log.

    Use for genuine authentication faults (bad tokens, callback exceptions,
    missing credentials). For expected security-policy rejections (disabled
    users, pending approval, domain filter, etc.) use
    :func:`store_auth_warning_activity` instead, so the error stream stays
    focused on real faults.

    Args:
        activity_detail (str): The details of the activity.
        exception (Exception): Exception object.
        request_data (dict, optional): The data associated with the request.
    """
    if exception:
        # .error, not .exception: `exception` is a parameter here, not a caught
        # exception, so .exception() would append a bogus "NoneType: None" traceback.
        logger.error(f"{activity_detail}: {exception}")
    db.session.rollback()
    log_text = (
        f"TARANIS NG Auth Error (Method: {resolve_method()}, Resource: {resolve_resource()}, Activity Detail: {activity_detail}, "
        f"Activity Data: {generate_escaped_data(request_data)})"
    )
    if sys_logger is not None:
        try:
            sys_logger.error(log_text)
        except Exception as ex:
            logger.exception(f"Storing authentication error failed: {ex}")

    store_record(None, None, None, None, None, None, "AUTH_ERROR", activity_detail, request_data)


def store_auth_warning_activity(activity_detail: str, exception: Exception | None = None, request_data: dict | None = None) -> None:
    """Store an authentication warning activity record in the log.

    Use for expected security-policy rejections that are auditor-relevant but
    not system faults — e.g. a disabled user or a user pending administrator
    approval attempting to log in. These represent the system working as
    designed, so they are logged at WARNING severity rather than ERROR to keep
    the error stream focused on real failures.

    Args:
        activity_detail (str): The details of the activity.
        exception (Exception): Exception object.
        request_data (dict, optional): The data associated with the request.
    """
    if exception:
        # .error, not .exception: `exception` is a parameter here, not a caught
        # exception, so .exception() would append a bogus "NoneType: None" traceback.
        logger.error(f"{activity_detail}: {exception}")
    db.session.rollback()
    log_text = (
        f"TARANIS NG Auth Warning (Method: {resolve_method()}, Resource: {resolve_resource()}, Activity Detail: {activity_detail}, "
        f"Activity Data: {generate_escaped_data(request_data)})"
    )
    if sys_logger is not None:
        try:
            sys_logger.warning(log_text)
        except Exception as ex:
            logger.exception(f"Storing authentication warning failed: {ex}")

    store_record(None, None, None, None, None, None, "AUTH_WARNING", activity_detail, request_data)


def store_user_auth_error_activity(user: User | None, activity_detail: str, request_data: dict | None = None) -> None:
    """Store a user authentication error activity record in the log.

    Args:
        user (User | None): The user associated with the activity, if one could be resolved.
        activity_detail (str): The details of the activity.
        request_data (dict, optional): The data associated with the request.
    """
    db.session.rollback()
    user_id, user_name = _identify(user if user is not None else _recover_user())
    ip = resolve_ip_address()
    log_text = (
        f"TARANIS NG Auth Critical (IP: {ip}, User ID: {user_id}, User Name: {user_name}, Method: {resolve_method()},"
        f"Resource: {resolve_resource()}, Activity Detail: {activity_detail}, Activity Data: {generate_escaped_data(request_data)})"
    )
    if sys_logger is not None:
        try:
            sys_logger.error(log_text)
        except Exception as ex:
            logger.exception(f"Storing user authentication error failed: {ex}")

    store_record(ip, user_id, user_name, None, None, None, "AUTH_ERROR", activity_detail, request_data)


def store_system_activity(
    system_id: int,
    system_name: str,
    activity_type: str,
    activity_detail: str,
    request_data: dict | None = None,
) -> None:
    """Store a system activity record in the log.

    Args:
        system_id (int): The ID of the system.
        system_name (str): The name of the system.
        activity_type (str): The type of activity.
        activity_detail (str): The details of the activity.
        request_data (dict, optional): The data associated with the request.
    """
    store_record(None, None, None, system_id, system_name, None, activity_type, activity_detail, request_data)


def store_system_error_activity(
    system_id: int,
    system_name: str,
    activity_type: str,
    activity_detail: str,
    request_data: dict | None = None,
) -> None:
    """Store a system error activity record in the log.

    Args:
        system_id (int): The ID of the system.
        system_name (str): The name of the system.
        activity_type (str): The type of activity.
        activity_detail (str): The details of the activity.
        request_data (dict, optional): The data associated with the request.
    """
    db.session.rollback()
    ip = resolve_ip_address()
    log_text = (
        f"TARANIS NG System Critical (System ID: {ip}, System Name: {system_id}, Activity Type: {system_name}, "
        f"Method: {resolve_method()}, Resource: {resolve_resource()}, Activity Detail: {activity_detail}, "
        f"Activity Data: {generate_escaped_data(request_data)})"
    )
    if sys_logger is not None:
        try:
            sys_logger.critical(log_text)
        except Exception as ex:
            logger.exception(f"Storing system error failed: {ex}")

    store_record(ip, None, None, system_id, system_name, None, activity_type, activity_detail, request_data)


def _no_nul(value: str | None) -> str | None:
    r"""Strip NUL from a value bound for a text column.

    PostgreSQL refuses ``\x00`` in text outright and fails the whole
    transaction, so a log write can take down the request it was only meant to
    record. Callers should keep binary out of here in the first place - see
    :func:`_request_body_for_log` - and this is the last line of defence for
    anything that still slips through.

    Args:
        value (str | None): The value about to be stored.

    Returns:
        str | None: The value without NUL bytes.
    """
    return value.replace("\x00", "") if isinstance(value, str) else value


def store_record(
    ip_address: str | None,
    user_id: int,
    user_name: str,
    system_id: int,
    system_name: str,
    module_id: str,
    activity_type: str,
    activity_detail: str,
    request_data: dict,
) -> None:
    """Store a system activity record in the log.

    Args:
        ip_address (str | None): IP Address (None for auto resolving).
        user_id (int): The user ID associated with the activity.
        user_name (str): The user name associated with the activity.
        system_id (int): The ID of the system.
        system_name (str): The name of the system.
        module_id (str): The ID of the module.
        activity_type (str): The type of activity.
        activity_detail (str): The details of the activity.
        request_data (dict, optional): The data associated with the request.
    """
    if ip_address is None:
        ip_address = resolve_ip_address()

    LogRecord.store(
        ip_address,
        user_id,
        user_name,
        system_id,
        system_name,
        module_id,
        activity_type,
        resolve_resource(),
        _no_nul(activity_detail),
        resolve_method(),
        _no_nul(generate_escaped_data(request_data)),
    )
