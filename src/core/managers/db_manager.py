"""Database manager module."""

from __future__ import annotations

import socket
import time
from typing import TYPE_CHECKING, Any, cast

from flask_sqlalchemy import SQLAlchemy

if TYPE_CHECKING:
    from flask import Flask
    from sqlalchemy.orm import Relationship

    class _SQLAlchemy(SQLAlchemy):
        """The extension as type checkers see it, with ``relationship`` typed as what it returns.

        Flask-SQLAlchemy annotates it as returning a ``RelationshipProperty``, so an attribute read on
        an instance looked like the property instead of its value (a list, an object or None). It
        returns what ``sqlalchemy.orm.relationship`` returns: a ``Relationship``, which tells the two apart.
        """

        def relationship(self, *args: Any, **kwargs: Any) -> Relationship[Any]: ...  # noqa: ANN401 - the arguments of sqlalchemy.orm.relationship


# The cast changes nothing at run time: only how type checkers read `db.relationship`.
db = cast("_SQLAlchemy", SQLAlchemy())


def initialize(app: Flask) -> None:
    """Initialize the database with the given Flask application.

    This function sets up the database connection for the provided Flask app
    by initializing the database extension with the app instance.

    Args:
        app (Flask): The Flask application instance to initialize the database with.
    """
    db.init_app(app)


def create_tables() -> None:
    """Create all database tables defined in the application's models.

    This function uses the SQLAlchemy `create_all` method to create all tables
    that are defined in the application's database models. It should be called
    during the initial setup of the application to ensure that the database
    schema is properly initialized.
    """
    db.create_all()


def wait_for_db(app: Flask, retries: int = 5, delay: float = 1) -> None:
    """Wait for the database to be ready for connection.

    This function attempts to connect to the database specified in the app's configuration.
    It will retry the connection a specified number of times with an exponential backoff delay
    between attempts.

    Args:
        app (Flask): The application instance containing the configuration with the database URL.
        retries (int, optional): The number of times to retry the connection. Defaults to 5.
        delay (float, optional): The initial delay between retries in seconds. Defaults to 1.

    Raises:
        ConnectionError: If the database is not ready after the specified number of retries.
    """
    from managers.log_manager import logger  # noqa: PLC0415 - log_manager imports this module: a top-level import is circular

    db_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    attempt = 0
    while attempt < retries:
        try:
            db_socket.connect((app.config.get("DB_URL"), 5432))
            db_socket.close()
        except OSError as error:
            attempt += 1
            logger.warning(f"Waiting for database: {error}. Attempt {attempt} of {retries}.")
            time.sleep(delay)
            delay *= 2  # Exponential backoff
        else:
            return
    msg = "Database is not ready after multiple attempts."
    logger.error(msg)
    raise ConnectionError(msg)
