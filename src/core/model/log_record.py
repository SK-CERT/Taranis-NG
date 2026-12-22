"""Model for the system activity log."""

from datetime import datetime

from managers.db_manager import db


class LogRecord(db.Model):
    """One system activity log record.

    Attributes:
        id (int): The ID of the record.
        timestamp (datetime): When the activity happened.
        ip_address (str): The IP address of the client.
        user_id (str): The ID of the user, if any.
        user_name (str): The name of the user, if any.
        system_id (str): The ID of the system, if any.
        system_name (str): The name of the system, if any.
        module_id (str): The ID of the module.
        activity_type (str): The type of activity.
        activity_resource (str): The resource the activity was on.
        activity_detail (str): The details of the activity.
        activity_method (str): The HTTP method of the request.
        activity_data (str): The escaped data of the request.
    """

    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, default=datetime.now)

    ip_address = db.Column(db.String())

    user_id = db.Column(db.String())
    user_name = db.Column(db.String())

    system_id = db.Column(db.String())
    system_name = db.Column(db.String())

    module_id = db.Column(db.String())

    activity_type = db.Column(db.String())
    activity_resource = db.Column(db.String())
    activity_detail = db.Column(db.String())

    activity_method = db.Column(db.String(8))
    activity_data = db.Column(db.String(4096))

    def __init__(
        self,
        ip_address: str | None,
        user_id: int | str | None,
        user_name: str | None,
        system_id: int | str | None,
        system_name: str | None,
        module_id: str | None,
        activity_type: str | None,
        activity_resource: str | None,
        activity_detail: str | None,
        activity_method: str | None,
        activity_data: str | None,
    ) -> None:
        """Initialize a log record.

        Args:
            ip_address (str | None): The IP address of the client.
            user_id (int | str | None): The ID of the user, if any.
            user_name (str | None): The name of the user, if any.
            system_id (int | str | None): The ID of the system, if any.
            system_name (str | None): The name of the system, if any.
            module_id (str | None): The ID of the module.
            activity_type (str | None): The type of activity.
            activity_resource (str | None): The resource the activity was on.
            activity_detail (str | None): The details of the activity.
            activity_method (str | None): The HTTP method of the request.
            activity_data (str | None): The escaped data of the request.
        """
        self.id = None
        self.ip_address = ip_address
        self.user_id = user_id
        self.user_name = user_name
        self.system_id = system_id
        self.system_name = system_name
        self.module_id = module_id
        self.activity_type = activity_type
        self.activity_resource = activity_resource
        self.activity_detail = activity_detail
        self.activity_method = activity_method
        self.activity_data = activity_data

    @classmethod
    def store(
        cls,
        ip_address: str | None,
        user_id: int | str | None,
        user_name: str | None,
        system_id: int | str | None,
        system_name: str | None,
        module_id: str | None,
        activity_type: str | None,
        activity_resource: str | None,
        activity_detail: str | None,
        activity_method: str | None,
        activity_data: str | None,
    ) -> None:
        """Create a log record and commit it.

        Args:
            ip_address (str | None): The IP address of the client.
            user_id (int | str | None): The ID of the user, if any.
            user_name (str | None): The name of the user, if any.
            system_id (int | str | None): The ID of the system, if any.
            system_name (str | None): The name of the system, if any.
            module_id (str | None): The ID of the module.
            activity_type (str | None): The type of activity.
            activity_resource (str | None): The resource the activity was on.
            activity_detail (str | None): The details of the activity.
            activity_method (str | None): The HTTP method of the request.
            activity_data (str | None): The escaped data of the request.
        """
        log_record = LogRecord(
            ip_address,
            user_id,
            user_name,
            system_id,
            system_name,
            module_id,
            activity_type,
            activity_resource,
            activity_detail,
            activity_method,
            activity_data,
        )
        db.session.add(log_record)
        db.session.commit()
