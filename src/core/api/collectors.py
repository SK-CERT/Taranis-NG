"""Collectors API endpoints."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flask_restful import Api
    from model.collectors_node import CollectorsNode

from http import HTTPStatus

from flask import request
from flask_restful import Resource, reqparse
from managers import run_state_cache
from managers.auth_manager import api_key_required
from managers.log_manager import logger
from managers.sse_manager import sse_manager
from model.attribute_extraction_rule import AttributeExtractionRule
from model.news_item import NewsItemAggregate
from model.osint_source import OSINTSource


def validate_collector_id(collectors_node: CollectorsNode, collector_id: str) -> tuple[dict, HTTPStatus] | None:
    """Validate that the collector node ID matches the configured collector ID."""
    if collectors_node.id == collector_id:
        return None

    msg = "Forbidden: Collector ID does not match"
    logger.warning(msg)
    return {"error": msg}, HTTPStatus.FORBIDDEN


class AttributeExtractionRulesForCollectors(Resource):
    """Attribute extraction rules for collectors API endpoint."""

    @api_key_required("collectors")
    def get(self, collector_id: str, collectors_node: CollectorsNode = None) -> tuple[dict, HTTPStatus]:
        """Get the enabled attribute extraction rules.

        Collectors apply these to the text of every item they collect, before publishing it.
        Disabled rules are left out here, so an empty list simply means nothing is extracted.
        Each scoped rule carries the ids of the sources it covers, since a collector does not
        know which groups its sources belong to.

        Args:
            collector_id (str): The collector ID
            collectors_node (CollectorsNode): The collectors node
        Returns:
            (dict): Whether any rule is enabled, and the rules to apply
        """
        error = validate_collector_id(collectors_node, collector_id)
        if error:
            return error

        collectors_node.update_last_seen()

        # No user here: this is an api-key call from a collector.
        rules = AttributeExtractionRule.get_enabled_for_collectors_json()

        return {
            "enabled": bool(rules),
            "items": rules,
        }, HTTPStatus.OK


class OSINTSourcesForCollectors(Resource):
    """OSINT sources for collectors API endpoint."""

    @api_key_required("collectors")
    def get(self, collector_id: str, collectors_node: CollectorsNode = None) -> tuple[dict, HTTPStatus]:
        """Get all OSINT sources for a collector.

        Args:
            collector_id (str): The collector ID
            collectors_node (CollectorsNode): The collectors node
        Returns:
            (dict): All OSINT sources for a collector
        """
        parser = reqparse.RequestParser()
        parser.add_argument("collector_type", location="args")
        parameters = parser.parse_args()
        error = validate_collector_id(collectors_node, collector_id)
        if error:
            return error

        collectors_node.update_last_seen()

        return OSINTSource.get_all_for_collector_json(collectors_node, parameters.collector_type)


def _node_source_ids(collectors_node: CollectorsNode) -> set[str]:
    """The ids of the OSINT sources a collectors node collects.

    A node's API key may report on, and add news items to, these sources only. Any collectors
    key used to be good for every source: to mark it collecting, set its error, or put items
    into it - items every analyst who may read that source then saw as its own.
    """
    return {str(source.id) for collector in collectors_node.collectors for source in collector.sources}


def _foreign_source(collectors_node: CollectorsNode, osint_source_id: str) -> tuple[dict, HTTPStatus] | None:
    """The 404 for a source that is not the node's, or None when it is."""
    if str(osint_source_id) in _node_source_ids(collectors_node):
        return None
    logger.warning(f"Collectors node '{collectors_node.name}' asked about OSINT source {osint_source_id}, which it does not collect")
    return {"error": "OSINT source with this ID does not exists"}, HTTPStatus.NOT_FOUND


class OSINTSourceLastAttempt(Resource):
    """OSINT source last attempt API endpoint."""

    @api_key_required("collectors")
    def get(
        self,
        collector_id: str,
        osint_source_id: str,
        collectors_node: CollectorsNode = None,
    ) -> tuple[dict, HTTPStatus]:
        """Get the last attempt for an OSINT source.

        Args:
            collector_id (str): The collector ID
            osint_source_id (str): The OSINT source ID
            collectors_node (CollectorsNode): The collectors node
        Returns:
            (dict): Empty dictionary
            (int): The response code
        """
        error = validate_collector_id(collectors_node, collector_id)
        if error:
            return error

        refused = _foreign_source(collectors_node, osint_source_id)
        if refused:
            return refused
        source = OSINTSource.find(osint_source_id)
        if not source:
            msg = "OSINT source with this ID does not exists"
            logger.warning(msg)
            return {"error": msg}, 404
        # The collector calls this as a run begins, so it doubles as the "collecting" signal.
        OSINTSource.mark_collection_started(osint_source_id)
        return {}, HTTPStatus.OK


class CollectorSourcesSchedule(Resource):
    """When the node plans to collect each of its sources."""

    @api_key_required("collectors")
    def post(
        self,
        collector_id: str,  # noqa: ARG002
        collectors_node: CollectorsNode = None,
    ) -> tuple[dict, HTTPStatus]:
        """Record the next run time of every source the node reports.

        Only the node knows this: an interval can be minutes, a daily time or a weekday and time,
        and the node is also the only thing that knows how far behind its scheduler is running.

        Args:
            collector_id (str): The collectors node ID, from the path
            collectors_node (CollectorsNode): The collectors node
        Returns:
            (dict): Empty dictionary
            (int): The response code
        """
        own = _node_source_ids(collectors_node)
        for source_id, next_run in (request.json or {}).items():
            if next_run and str(source_id) in own:
                run_state_cache.set_next_run(source_id, next_run)
        return {}, HTTPStatus.OK


class OSINTSourceLastErrorMessage(Resource):
    """OSINT source last error message API endpoint."""

    @api_key_required("collectors")
    def get(
        self,
        collector_id: str,
        osint_source_id: str,
        collectors_node: CollectorsNode = None,
    ) -> tuple[dict, HTTPStatus]:
        """Get the last error message for an OSINT source.

        Args:
            collector_id (str): The collector ID
            osint_source_id (str): The OSINT source ID
            collectors_node (CollectorsNode): The collectors node
        Returns:
            (dict): Empty dictionary
            (int): The response code
        """
        error = validate_collector_id(collectors_node, collector_id)
        if error:
            return error

        refused = _foreign_source(collectors_node, osint_source_id)
        if refused:
            return refused
        source = OSINTSource.find(osint_source_id)
        if not source:
            msg = "OSINT source with this ID does not exists"
            logger.error(msg)
            return {"error": msg}, HTTPStatus.NOT_FOUND

        error_message = request.args.get("message", None)

        # The collector calls this as a run ends, whether or not anything went wrong, so it is
        # also what clears the "collecting" signal.
        OSINTSource.mark_collection_finished(osint_source_id, error_message)
        return {}, HTTPStatus.OK


class AddNewsItems(Resource):
    """Add news items API endpoint."""

    @api_key_required("collectors")
    def post(
        self,
        collector_id: str,
        collectors_node: CollectorsNode = None,
    ) -> tuple[dict, HTTPStatus] | None:
        """Add news items to the database.

        Every item must belong to one of the node's own sources; a batch naming any other is
        refused whole (403), and nothing of it is stored.

        Args:
            collector_id (str): The collector ID
            collectors_node (CollectorsNode): The collectors node
        """
        error = validate_collector_id(collectors_node, collector_id)
        if error:
            return error

        own = _node_source_ids(collectors_node)
        items = request.json if isinstance(request.json, list) else []
        foreign = sorted(
            {str(item.get("osint_source_id")) for item in items if isinstance(item, dict) and str(item.get("osint_source_id")) not in own},
        )
        if foreign:
            logger.warning(
                f"Collectors node '{collectors_node.name}' sent news items for OSINT sources it does not collect: {', '.join(foreign)}",
            )
            return {"error": "News items for OSINT sources this node does not collect"}, HTTPStatus.FORBIDDEN
        osint_source_ids = NewsItemAggregate.add_news_items(request.json, source_ids=own)
        if osint_source_ids:  # we create some news items
            sse_manager.news_items_updated()
            sse_manager.remote_access_news_items_updated(osint_source_ids)
        return None


class CollectorStatusUpdate(Resource):
    """Collector status update API endpoint."""

    @api_key_required("collectors")
    def get(self, collector_id: str, collectors_node: CollectorsNode = None) -> tuple[dict, HTTPStatus]:
        """Update the status of a collector.

        Args:
            collector_id (str): The collector ID
            collectors_node (CollectorsNode): The collectors node
        Returns:
            (dict): Empty dictionary
            (int): The response code
        """
        error = validate_collector_id(collectors_node, collector_id)
        if error:
            return error

        try:
            collectors_node.update_last_seen()
        except Exception as ex:
            msg = "Get CollectorStatusUpdate failed"
            logger.exception(f"{msg}: {ex}")
            return {"error": msg}, HTTPStatus.BAD_REQUEST

        return {}, HTTPStatus.OK


def initialize(api: Api) -> None:
    """Initialize the API with the collectors endpoints."""
    api.add_resource(OSINTSourcesForCollectors, "/api/v1/collectors/<string:collector_id>/osint-sources")
    api.add_resource(
        AttributeExtractionRulesForCollectors,
        "/api/v1/collectors/<string:collector_id>/attribute-extraction-rules",
    )
    api.add_resource(OSINTSourceLastAttempt, "/api/v1/collectors/<string:collector_id>/osint-sources/<string:osint_source_id>/attempt")
    api.add_resource(
        OSINTSourceLastErrorMessage,
        "/api/v1/collectors/<string:collector_id>/osint-sources/<string:osint_source_id>/error_message",
    )
    api.add_resource(CollectorSourcesSchedule, "/api/v1/collectors/<string:collector_id>/schedule")
    api.add_resource(CollectorStatusUpdate, "/api/v1/collectors/<string:collector_id>")
    api.add_resource(AddNewsItems, "/api/v1/collectors/<string:collector_id>/news-items")
