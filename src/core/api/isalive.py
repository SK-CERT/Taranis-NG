"""API resource that tells whether the core is running."""

from __future__ import annotations

from typing import TYPE_CHECKING

from flask_restful import Resource
from managers.auth_manager import no_auth

if TYPE_CHECKING:
    from flask_restful import Api


class IsAlive(Resource):
    """API Resource for the liveness check."""

    @no_auth
    def get(self) -> dict[str, bool]:
        """Answer that the core is alive.

        Returns:
            dict[str, bool]: Always ``{"isalive": True}``.
        """
        return {"isalive": True}


def initialize(api: Api) -> None:
    """Register the liveness resource.

    Args:
        api (Api): The Flask-RESTful API to register the resource with.
    """
    api.add_resource(IsAlive, "/api/v1/isalive")
