"""API manager to initialize all API endpoints."""

from api import isalive, publishers
from flask import Flask
from flask_restful import Api


def initialize(app: Flask) -> None:
    """Initialize all API endpoints.

    Args:
        app (Flask): The Flask application to register the endpoints on.
    """
    api = Api(app)

    isalive.initialize(api)
    publishers.initialize(api)
