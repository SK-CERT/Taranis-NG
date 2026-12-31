"""API endpoints of the GCVE vulnerabilities tab of Assess, and of its data provider."""

from __future__ import annotations

from http import HTTPStatus
from typing import TYPE_CHECKING

from flask import request
from flask_restful import Resource
from managers import auth_manager, gcve_manager
from managers.auth_manager import auth_required
from managers.db_manager import db
from managers.gcve import detail as gcve_detail
from managers.gcve import gna, resolve
from managers.gcve.client import GcveError, GcveNotFoundError, client_for
from managers.log_manager import logger
from managers.sse_manager import sse_manager
from model.gcve import GcveVulnerability

if TYPE_CHECKING:
    from managers.gcve.settings import GcveSettings

UNAVAILABLE = "The GCVE data provider is not configured"
NOT_AN_OBJECT = "The request body must be a JSON object"


def _settings() -> GcveSettings | None:
    return gcve_manager.current_settings()


def _item_or_404(vulnerability_id: int) -> tuple[GcveVulnerability | None, tuple[dict, int] | None]:
    item = GcveVulnerability.find(vulnerability_id)
    if item is None:
        return None, ({"error": "Vulnerability not found"}, HTTPStatus.NOT_FOUND)
    return item, None


def _int_arg(name: str, default: int) -> int:
    try:
        return int(request.args.get(name, default))
    except (TypeError, ValueError):
        return default


class GcveStatus(Resource):
    """Whether the tab is shown, and its unread count."""

    @auth_required("ASSESS_ACCESS")
    def get(self) -> dict:
        """The status of the feed."""
        settings = _settings()
        enabled = bool(settings and settings.enabled)
        has_items = GcveVulnerability.query.limit(1).count() > 0
        return {"enabled": enabled or has_items, "syncing": enabled, "unread": GcveVulnerability.unread_count() if has_items else 0}


class GcveVulnerabilities(Resource):
    """The list of vulnerabilities."""

    @auth_required("ASSESS_ACCESS")
    def get(self) -> dict:
        """A page of vulnerabilities matching the filters."""
        settings = _settings()
        filters = GcveVulnerability.parse_filters(request.args)
        page = (_int_arg("offset", 0), _int_arg("limit", 50), auth_manager.get_user_from_jwt(), settings.web_url if settings else None)
        result = GcveVulnerability.get_list_json(filters, *page)
        if not result["total_count"]:
            # Nothing here under that text. It may be an identifier of another database: then,
            # and only then, it is resolved elsewhere to the records it names (resolve.search_keys).
            keys = resolve.search_keys(filters["search"], settings)
            if keys:
                filters["search_keys"] = keys
                result = GcveVulnerability.get_list_json(filters, *page)
        return result


class GcveVulnerabilityResource(Resource):
    """One vulnerability: its detail, and the team's marks on it."""

    @auth_required("ASSESS_ACCESS")
    def get(self, vulnerability_id: int) -> tuple[dict, int] | dict:
        """The detail of a vulnerability, downloaded again when it was slimmed."""
        item, error = _item_or_404(vulnerability_id)
        if error:
            return error
        settings = _settings()
        card = GcveVulnerability.cards([item], auth_manager.get_user_from_jwt(), settings.web_url if settings else None)[0]
        if settings is None:
            return {"item": card, "detail": None, "error": UNAVAILABLE}
        try:
            detail = gcve_detail.vulnerability_detail(item, settings, client_for(settings, interactive=True))
        except GcveError as ex:
            logger.warning(f"GCVE: could not download {item.canonical_id}: {ex}")
            return {"item": card, "detail": None, "error": "download_failed"}
        return {"item": card, "detail": detail}

    @auth_required("ASSESS_UPDATE")
    def put(self, vulnerability_id: int) -> tuple[dict, int]:
        """Set read/important, vote, or save the comments."""
        item, error = _item_or_404(vulnerability_id)
        if error:
            return error
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return {"error": NOT_AN_OBJECT}, HTTPStatus.BAD_REQUEST
        try:
            user = auth_manager.get_user_from_jwt()
            item.apply(data, user.id)
            db.session.commit()
        except (TypeError, ValueError, OverflowError) as ex:  # OverflowError: a vote of 1e999
            db.session.rollback()
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        sse_manager.gcve_items_updated()
        settings = _settings()
        return GcveVulnerability.cards([item], user, settings.web_url if settings else None)[0], HTTPStatus.OK


class GcveVulnerabilityPart(Resource):
    """A part of the detail that is loaded when its tab opens: timeline, VEX, VLAI."""

    PARTS = ("timeline", "vex", "vlai", "related")

    @auth_required("ASSESS_ACCESS")
    def get(self, vulnerability_id: int, part: str) -> tuple[dict, int] | dict:  # noqa: PLR0911 - one answer per part
        """Load (or read from the cache) one part of a vulnerability's detail."""
        if part not in self.PARTS:
            return {"error": "Unknown part"}, HTTPStatus.NOT_FOUND
        item, error = _item_or_404(vulnerability_id)
        if error:
            return error
        settings = _settings()
        if settings is None:
            return {"error": UNAVAILABLE}, HTTPStatus.SERVICE_UNAVAILABLE
        client = client_for(settings, interactive=True)
        try:
            if part == "timeline":
                return gcve_detail.timeline(item, settings, client)
            if part == "vex":
                return {"statements": gcve_detail.vex(item, settings, client)}
            if part == "related":
                return gcve_detail.related(item, settings, client)
            if not settings.api_key:
                return {"available": False}
            description = item.description or item.title or ""
            if item.is_slim or not description:
                description = (gcve_detail.vulnerability_detail(item, settings, client).get("description")) or description
            if not description.strip():
                return {"available": False}
            return {"available": True, **gcve_detail.vlai(item, description, settings, client)}
        except GcveNotFoundError:
            return {"statements": []} if part == "vex" else {"events": [], "total": 0}
        except GcveError as ex:
            logger.warning(f"GCVE: could not load the {part} of {item.canonical_id}: {ex}")
            return {"error": "download_failed"}, HTTPStatus.BAD_GATEWAY


class GcveGroupAction(Resource):
    """An action on several selected vulnerabilities."""

    @auth_required("ASSESS_UPDATE")
    def put(self) -> tuple[dict, int]:
        """Apply READ, IMPORTANT, LIKE or DISLIKE to the selected vulnerabilities."""
        data = request.get_json(silent=True) or {}
        if not isinstance(data, dict):
            return {"error": NOT_AN_OBJECT}, HTTPStatus.BAD_REQUEST
        try:
            ids = [int(value) for value in data.get("ids") or []][:1000]
            changed = GcveVulnerability.group_action(str(data.get("action") or ""), ids, auth_manager.get_user_from_jwt().id)
        except (TypeError, ValueError, OverflowError) as ex:  # OverflowError: an id of 1e999
            db.session.rollback()
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        sse_manager.gcve_items_updated()
        return {"changed": changed}, HTTPStatus.OK


class GcveFacets(Resource):
    """The vendors and products the filters offer."""

    @auth_required("ASSESS_ACCESS")
    def get(self) -> dict:
        """The most frequent vendors or products matching a search."""
        field = "product" if request.args.get("field") == "product" else "vendor"
        vendors = [value for value in request.args.getlist("vendor") if value]
        return {"items": GcveVulnerability.facets(field, str(request.args.get("search") or "").strip(), vendors, _int_arg("limit", 50))}


class GcveSync(Resource):
    """Pull the feed now (Configuration > Data Providers)."""

    @auth_required("CONFIG_DATA_PROVIDER_UPDATE")
    def post(self) -> tuple[dict, int]:
        """Ask the scheduler to pull within a minute."""
        settings = _settings()
        if settings is None or not settings.enabled:
            return {"error": "The GCVE data provider is not enabled"}, HTTPStatus.CONFLICT
        gcve_manager.request_sync()
        return {"requested": True, "running": gcve_manager.is_running()}, HTTPStatus.OK


class GcveSources(Resource):
    """The sources the configured instance holds, for the provider's source picker."""

    @auth_required("CONFIG_DATA_PROVIDER_ACCESS")
    def get(self) -> tuple[dict, int] | dict:
        """The instance's sources with their record counts."""
        settings = _settings()
        if settings is None:
            return {"error": UNAVAILABLE}, HTTPStatus.NOT_FOUND
        try:
            items = [{**entry, "gna": gna.describe(entry.get("source"))} for entry in gcve_manager.available_sources(settings)]
            return {"items": items, "running": gcve_manager.is_running()}
        except GcveError as ex:
            logger.warning(f"GCVE: could not list the sources: {ex}")
            return {"items": [], "error": "download_failed"}, HTTPStatus.BAD_GATEWAY


def initialize(api: object) -> None:
    """Register the GCVE endpoints."""
    api.add_resource(GcveStatus, "/api/v1/gcve/status")
    api.add_resource(GcveVulnerabilities, "/api/v1/gcve/vulnerabilities")
    api.add_resource(GcveVulnerabilityResource, "/api/v1/gcve/vulnerabilities/<int:vulnerability_id>")
    api.add_resource(GcveVulnerabilityPart, "/api/v1/gcve/vulnerabilities/<int:vulnerability_id>/<string:part>")
    api.add_resource(GcveGroupAction, "/api/v1/gcve/group-action")
    api.add_resource(GcveFacets, "/api/v1/gcve/facets")
    api.add_resource(GcveSync, "/api/v1/config/data-providers/gcve/sync")
    api.add_resource(GcveSources, "/api/v1/config/data-providers/gcve/sources")
