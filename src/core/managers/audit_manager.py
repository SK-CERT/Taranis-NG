"""Helpers that store audit records for the current request."""

from typing import TYPE_CHECKING

from flask import request
from model.audit_record import AuditRecord

if TYPE_CHECKING:
    from model.user import User


def resolve_ip_address() -> str | None:
    """Return the client address of the current request.

    Returns:
        str | None: The first X-Forwarded-For address, else the peer address.
    """
    headers_list = request.headers.getlist("X-Forwarded-For")
    return headers_list[0] if headers_list else request.remote_addr


def resolve_resource() -> str:
    """Return the path of the current request without its query string.

    Returns:
        str: The requested path.
    """
    fp_len = len(request.full_path)
    if request.full_path[fp_len - 1] == "?":
        return request.full_path[: fp_len - 1]
    return request.full_path.split("?")[0]


def store_activity(activity_type: str, activity_detail: str | None) -> None:
    """Store an anonymous activity.

    Args:
        activity_type (str): The type of activity.
        activity_detail (str | None): The details of the activity.
    """
    AuditRecord.store(resolve_ip_address(), None, None, None, None, activity_type, resolve_resource(), activity_detail)


def store_user_activity(user: "User", activity_type: str, activity_detail: str | None) -> None:
    """Store an activity of a user.

    Args:
        user (User): The user who acted.
        activity_type (str): The type of activity.
        activity_detail (str | None): The details of the activity.
    """
    AuditRecord.store(resolve_ip_address(), user.id, user.name, None, None, activity_type, resolve_resource(), activity_detail)


def store_auth_error_activity(activity_detail: str | None) -> None:
    """Store an authentication error with no known user.

    Args:
        activity_detail (str | None): The details of the error.
    """
    AuditRecord.store(resolve_ip_address(), None, None, None, None, "AUTH_ERROR", resolve_resource(), activity_detail)


def store_user_auth_error_activity(user: "User", activity_detail: str | None) -> None:
    """Store an authentication error of a known user.

    Args:
        user (User): The user whose authentication failed.
        activity_detail (str | None): The details of the error.
    """
    AuditRecord.store(resolve_ip_address(), user.id, user.name, None, None, "AUTH_ERROR", resolve_resource(), activity_detail)


def store_system_activity(system_id: int | str | None, system_name: str | None, activity_type: str, activity_detail: str | None) -> None:
    """Store an activity of a system, such as a remote node.

    Args:
        system_id (int | str | None): The ID of the system.
        system_name (str | None): The name of the system.
        activity_type (str): The type of activity.
        activity_detail (str | None): The details of the activity.
    """
    AuditRecord.store(resolve_ip_address(), None, None, system_id, system_name, activity_type, resolve_resource(), activity_detail)
