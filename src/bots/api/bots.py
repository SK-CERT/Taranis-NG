"""API endpoint listing the bots this node runs."""

from flask_restful import Api, Resource
from managers import bots_manager
from managers.auth_manager import api_key_required


class Bots(Resource):
    """API endpoint listing the registered bots."""

    @api_key_required
    def get(self) -> list:
        """Get information about the registered bots.

        Returns:
            (list): The information of every registered bot.
        """
        return bots_manager.get_registered_bots_info()


def initialize(api: Api) -> None:
    """Initialize the API endpoint.

    Args:
        api (Api): The Flask-RESTful API to register the resource on.
    """
    api.add_resource(Bots, "/api/v1/bots")
