"""API resources for managing presenters nodes."""

from __future__ import annotations

from typing import TYPE_CHECKING

from flask import request
from flask_restful import Resource
from managers import presenters_manager
from managers.auth_manager import auth_required
from model import presenters_node
from model.permission import Permission

if TYPE_CHECKING:
    from http import HTTPStatus

    from flask_restful import Api


class AddPresentersNode(Resource):
    """API Resource for adding a new presenters node."""

    @auth_required("CONFIG_PRESENTERS_NODE_CREATE")
    def post(self) -> tuple[str, int]:
        """Add a presenters node from the JSON body.

        Returns:
            tuple[str, int]: An empty body and the status of the operation.
        """
        return "", presenters_manager.add_presenters_node(request.json)


class PresentersNodes(Resource):
    """API Resource for listing presenters nodes."""

    @auth_required("CONFIG_PRESENTERS_NODE_ACCESS")
    def get(self) -> dict:
        """List the presenters nodes, optionally filtered by the "search" argument.

        Returns:
            dict: The presenters nodes in JSON form.
        """
        search = None
        if request.args.get("search"):
            search = request.args["search"]
        return presenters_node.PresentersNode.get_all_json(search)


class PresentersNode(Resource):
    """API Resource for one presenters node."""

    @auth_required("CONFIG_PRESENTERS_NODE_UPDATE")
    def put(self, node_id: str) -> None:
        """Update a presenters node from the JSON body.

        Args:
            node_id (str): The ID of the presenters node.
        """
        presenters_manager.update_presenters_node(node_id, request.json)

    @auth_required("CONFIG_PRESENTERS_NODE_DELETE")
    def delete(self, node_id: str) -> tuple[dict, HTTPStatus] | None:
        """Delete a presenters node.

        Args:
            node_id (str): The ID of the presenters node.

        Returns:
            tuple[dict, HTTPStatus] | None: An error and its status when the node is still in use, else None.
        """
        return presenters_node.PresentersNode.delete(node_id)


def initialize(api: Api) -> None:
    """Register the presenters node resources and their permissions.

    Args:
        api (Api): The Flask-RESTful API to register the resources with.
    """
    api.add_resource(PresentersNodes, "/api/presenters/nodes")
    api.add_resource(AddPresentersNode, "/api/presenters/nodes/add")
    api.add_resource(PresentersNode, "/api/presenters/node/<node_id>")

    Permission.add("CONFIG_PRESENTERS_NODE_ACCESS", "Config presenters nodes access", "Access to presenters nodes configuration")
    Permission.add("CONFIG_PRESENTERS_NODE_CREATE", "Config presenters node create", "Create presenters node configuration")
    Permission.add("CONFIG_PRESENTERS_NODE_UPDATE", "Config presenters node update", "Update presenters node configuration")
    Permission.add("CONFIG_PRESENTERS_NODE_DELETE", "Config presenters node delete", "Delete presenters node configuration")
