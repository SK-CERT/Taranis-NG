"""Application factory for bots service."""

from dotenv import load_dotenv
from flask import Flask
from managers import api_manager, bots_manager, sse_manager
from shared.time_manager import SchedulerManager


def create_app() -> Flask:
    """Create and configure the Flask application.

    Returns:
        Flask: The configured Flask application instance.
    """
    app = Flask(__name__)
    load_dotenv()

    with app.app_context():
        SchedulerManager.init_scheduler()
        api_manager.initialize(app)
        bots_manager.initialize()
        sse_manager.initialize()  # ty: ignore[missing-argument]  # ty resolves `managers` to src/core/managers, first on its search path

    return app
