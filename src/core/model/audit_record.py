"""Model for the audit log."""

from datetime import datetime

from managers.db_manager import db


class AuditRecord(db.Model):
    """One audit log record.

    Attributes:
        id (int): The ID of the record.
        timestamp (datetime): When the activity happened.
        ip_address (str): The IP address of the client.
        user_id (str): The ID of the user, if any.
        user_name (str): The name of the user, if any.
        system_id (str): The ID of the system, if any.
        system_name (str): The name of the system, if any.
        activity_type (str): The type of activity.
        activity_resource (str): The resource the activity was on.
        activity_detail (str): The details of the activity.
    """

    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, default=datetime.now)

    ip_address = db.Column(db.String())

    user_id = db.Column(db.String())
    user_name = db.Column(db.String())

    system_id = db.Column(db.String())
    system_name = db.Column(db.String())

    activity_type = db.Column(db.String())
    activity_resource = db.Column(db.String())
    activity_detail = db.Column(db.String())

    def __init__(
        self,
        ip_address: str | None,
        user_id: int | str | None,
        user_name: str | None,
        system_id: int | str | None,
        system_name: str | None,
        activity_type: str | None,
        activity_resource: str | None,
        activity_detail: str | None,
    ) -> None:
        """Initialize an audit record.

        Args:
            ip_address (str | None): The IP address of the client.
            user_id (int | str | None): The ID of the user, if any.
            user_name (str | None): The name of the user, if any.
            system_id (int | str | None): The ID of the system, if any.
            system_name (str | None): The name of the system, if any.
            activity_type (str | None): The type of activity.
            activity_resource (str | None): The resource the activity was on.
            activity_detail (str | None): The details of the activity.
        """
        self.id = None
        self.ip_address = ip_address
        self.user_id = user_id
        self.user_name = user_name
        self.system_id = system_id
        self.system_name = system_name
        self.activity_type = activity_type
        self.activity_resource = activity_resource
        self.activity_detail = activity_detail

    @classmethod
    def store(
        cls,
        ip_address: str | None,
        user_id: int | str | None,
        user_name: str | None,
        system_id: int | str | None,
        system_name: str | None,
        activity_type: str | None,
        activity_resource: str | None,
        activity_detail: str | None,
    ) -> None:
        """Create an audit record and commit it.

        Args:
            ip_address (str | None): The IP address of the client.
            user_id (int | str | None): The ID of the user, if any.
            user_name (str | None): The name of the user, if any.
            system_id (int | str | None): The ID of the system, if any.
            system_name (str | None): The name of the system, if any.
            activity_type (str | None): The type of activity.
            activity_resource (str | None): The resource the activity was on.
            activity_detail (str | None): The details of the activity.
        """
        audit_record = AuditRecord(ip_address, user_id, user_name, system_id, system_name, activity_type, activity_resource, activity_detail)
        db.session.add(audit_record)
        db.session.commit()
