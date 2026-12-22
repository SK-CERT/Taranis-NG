"""API endpoints for the Assess module."""

import io
from http import HTTPStatus
from urllib.parse import urlparse

from flask import Response, g, request, send_file
from flask_restful import Resource
from managers import auth_manager, log_manager
from managers.auth_manager import ACLCheck, auth_required
from managers.log_manager import logger
from managers.sse_manager import sse_manager
from marshmallow import ValidationError
from model.news_item import NewsItem, NewsItemAggregate, NewsItemData
from model.osint_source import OSINTSourceGroup
from model.permission import Permission


def is_web_link(link: object) -> bool:
    """Whether ``link`` is a web address a news item can point to: http(s), a host, no spaces.

    Args:
        link: The link as submitted.

    Returns:
        bool: True for a usable link.
    """
    if not isinstance(link, str) or not link.strip() or any(character.isspace() for character in link.strip()):
        return False
    parsed = urlparse(link.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.hostname)


# The largest page of aggregates one request returns, and the most ids one re-read may name.
MAX_PAGE = 200
MAX_IDS = 500


# What the GUI reads of a group (the Assess sidebar, its keyboard shortcuts, the news item
# selector of a report), and of the sources it holds what an Assess news item shows anyway.
ASSESS_GROUP_FIELDS = ("id", "name", "default")
ASSESS_SOURCE_FIELDS = ("id", "name")


def _assess_groups(groups: dict) -> dict:
    """A group listing cut down to ``ASSESS_GROUP_FIELDS`` and, per source, ``ASSESS_SOURCE_FIELDS``.

    Assess needs the groups and which sources they hold, never how a source is collected. A
    nested source carries its parameters (host names, user names, feed URLs with tokens in the
    query at times, proxy URLs with credentials), its word lists, its collector and the text of
    its last collection error, which can quote any of those. An allow-list, so that a field
    added to the source schema later is not handed to every analyst unseen.
    """
    items = [
        {
            **{field: group[field] for field in ASSESS_GROUP_FIELDS if field in group},
            "osint_sources": [
                {field: source[field] for field in ASSESS_SOURCE_FIELDS if field in source}
                for source in group.get("osint_sources") or []
                if isinstance(source, dict)
            ],
        }
        for group in groups.get("items") or []
        if isinstance(group, dict)
    ]
    return {"total_count": groups.get("total_count", len(items)), "items": items}


class OSINTSourceGroupsAssess(Resource):
    """OSINT source groups for Assess API endpoint."""

    @auth_required("ASSESS_ACCESS")
    def get(self) -> dict:
        """Get all OSINT source groups for Assess."""
        # Every analyst (and every user API key) reads this: the groups, not how sources are collected.
        return _assess_groups(OSINTSourceGroup.get_all_json(None, auth_manager.get_user_from_jwt(), acl_check=True))


class UnreadCountsByGroup(Resource):
    """Unread news item counts per OSINT source group API endpoint."""

    @auth_required("ASSESS_ACCESS")
    def get(self) -> dict:
        """Get the number of unread news items in each OSINT source group, and in all of them under "all"."""
        return NewsItemAggregate.count_unread_by_group(auth_manager.get_user_from_jwt())


class NewsItemEntryGroups(Resource):
    """The OSINT source groups a user may enter news items into by hand."""

    # ASSESS_CREATE, not ASSESS_ACCESS: a user who may only enter items has no Assess otherwise.
    @auth_required("ASSESS_CREATE")
    def get(self) -> list[dict]:
        """Get the groups the user may add a news item to."""
        return OSINTSourceGroup.get_for_entry_json(auth_manager.get_user_from_jwt())


class AddNewsItem(Resource):
    """Add news item API endpoint."""

    @auth_required("ASSESS_CREATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Add a news item, entered by hand, to the OSINT source group given as ``osint_source_group_id``."""
        user = auth_manager.get_user_from_jwt()
        data = request.json if isinstance(request.json, dict) else {}
        group_id = data.get("osint_source_group_id")
        if not isinstance(group_id, str) or not group_id:
            return {"error": "Choose the group to add the news item to"}, HTTPStatus.BAD_REQUEST
        group = OSINTSourceGroup.find(group_id)
        if group is None:
            return {"error": "Group not found"}, HTTPStatus.NOT_FOUND
        if not OSINTSourceGroup.allowed_with_acl(group.id, user, see=False, access=True, modify=False):
            log_manager.store_user_auth_error_activity(user, f"Unauthorized news item entry into group: {group.id}")
            return {"error": "Access denied"}, HTTPStatus.FORBIDDEN
        link = data.get("link")
        if link not in (None, "") and not is_web_link(link):
            return {"error": "The link must be a web address (http:// or https://)", "field": "link"}, HTTPStatus.BAD_REQUEST
        try:
            aggregate = NewsItemAggregate.add_news_item(data, group.id, user)
            sse_manager.news_items_updated()
        except ValidationError:
            # A 400 naming the fields, logged (SafeErrorApi), rather than a 500.
            raise
        except Exception as ex:
            msg = "Post AddNewsItem failed"
            logger.exception(f"{msg}: {ex}")
            return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR
        return {"id": aggregate.id, "osint_source_group_id": group.id}, HTTPStatus.CREATED


class NewsItemsByGroup(Resource):
    """News items by group API endpoint."""

    @auth_required("ASSESS_ACCESS")
    def get(self, group_id: str) -> dict | tuple[dict, HTTPStatus]:
        """Get news items by group.

        Args:
            group_id (str): The group ID (or 'all' for all groups)

        Returns:
            (dict): The news items by group
        """
        user = auth_manager.get_user_from_jwt()

        # Apply ACL check only for specific groups, not for 'all'
        # Check if user has access to this specific group
        if group_id != "all" and not auth_manager.check_acl(group_id, ACLCheck.OSINT_SOURCE_GROUP_ACCESS, user):
            return {"error": "Access denied"}, HTTPStatus.FORBIDDEN

        try:
            filters = {}
            if request.args.get("search"):
                filters["search"] = request.args["search"]
            if request.args.get("read"):
                filters["read"] = request.args["read"]
            if request.args.get("important"):
                filters["important"] = request.args["important"]
            if request.args.get("relevant"):
                filters["relevant"] = request.args["relevant"]
            if request.args.get("range"):
                filters["range"] = request.args["range"]
            if request.args.get("sort"):
                filters["sort"] = request.args["sort"]
            # Keyset paging (cursors as each item carries them) and re-reading a shown window by id.
            for direction in ("after", "before"):
                if request.args.get(direction):
                    filters[direction] = request.args[direction]

            offset = max(int(request.args.get("offset", 0)), 0)
            limit = min(max(int(request.args.get("limit", 50)), 1), MAX_PAGE)
            if request.args.get("ids"):
                ids = [int(aggregate_id) for aggregate_id in request.args["ids"].split(",")]
                if len(ids) > MAX_IDS:
                    return {"error": f"At most {MAX_IDS} ids"}, HTTPStatus.BAD_REQUEST
                filters["ids"] = ids
                limit = len(ids)
        except ValueError:
            return {"error": "offset, limit and ids must be whole numbers"}, HTTPStatus.BAD_REQUEST

        return NewsItemAggregate.get_by_group_json(group_id, filters, offset, limit, user)


class NewsItemResource(Resource):
    """News item API endpoint."""

    @auth_required("ASSESS_ACCESS", ACLCheck.NEWS_ITEM_ACCESS)
    def get(self, item_id: str) -> dict:
        """Get a news item.

        Args:
            item_id (str): The news item ID
        Returns:
            (dict): The news item
        """
        return NewsItem.get_detail_json(item_id)

    @auth_required("ASSESS_UPDATE", ACLCheck.NEWS_ITEM_MODIFY)
    def put(self, item_id: str) -> tuple[str, int]:
        """Update a news item.

        Args:
            item_id (str): The news item ID
        Returns:
            (str): The response
            (int): The response code
        """
        user = auth_manager.get_user_from_jwt()
        response, osint_source_ids, code = NewsItem.update(item_id, request.json, user.id)
        sse_manager.news_items_updated()
        if osint_source_ids:
            sse_manager.remote_access_news_items_updated(osint_source_ids)
        return response, code

    @auth_required("ASSESS_DELETE", ACLCheck.NEWS_ITEM_MODIFY)
    def delete(self, item_id: str) -> tuple[str, int]:
        """Delete a news item.

        Args:
            item_id (str): The news item ID
        Returns:
            (str): The response
            (int): The response code
        """
        response, code = NewsItem.delete(item_id)
        sse_manager.news_items_updated()
        return response, code


class NewsItemVersions(Resource):
    """News item versions API endpoint."""

    @auth_required("ASSESS_ACCESS", ACLCheck.NEWS_ITEM_ACCESS)
    def get(self, item_id: str) -> dict:
        """Get every revision of a news item, newest first.

        Args:
            item_id (str): The news item ID
        Returns:
            (dict): The revisions, the current one first
        """
        return NewsItem.get_versions_json(item_id)


class NewsItemAggregateResource(Resource):
    """News item aggregate API endpoint."""

    @auth_required("ASSESS_UPDATE")
    def put(self, aggregate_id: str) -> tuple[str, int]:
        """Update a news item aggregate.

        Args:
            aggregate_id (str): The aggregate ID
        Returns:
            (str): The response
            (int): The response code
        """
        user = auth_manager.get_user_from_jwt()
        response, osint_source_ids, code = NewsItemAggregate.update(aggregate_id, request.json, user)
        sse_manager.news_items_updated()
        if osint_source_ids:
            sse_manager.remote_access_news_items_updated(osint_source_ids)
        return response, code

    @auth_required("ASSESS_DELETE")
    def delete(self, aggregate_id: str) -> tuple[str, int]:
        """Delete a news item aggregate.

        Args:
            aggregate_id (str): The aggregate ID
        Returns:
            (str): The response
            (int): The response code
        """
        user = auth_manager.get_user_from_jwt()
        response, code = NewsItemAggregate.delete(aggregate_id, user)
        sse_manager.news_items_updated()
        return response, code


class GroupAction(Resource):
    """Group action API endpoint."""

    @auth_required(["ASSESS_UPDATE", "ASSESS_DELETE"])
    def put(self) -> tuple[str | dict, int]:
        """Group action.

        Deleting needs ASSESS_DELETE, as the two delete endpoints do; every other action needs
        ASSESS_UPDATE.

        Returns:
            (dict): The response
            (int): The response code
        """
        user = auth_manager.get_user_from_jwt()
        if not isinstance(request.json, dict):
            return {"error": "Send the action and the items it applies to"}, HTTPStatus.BAD_REQUEST
        action = request.json.get("action")
        # The decorator lets in a request that holds either permission; the action decides which
        # one it takes. Asked of what auth_required left for this request, so that an API key
        # counts with the permissions it may use, not with all of its owner's.
        needed = "ASSESS_DELETE" if action == "DELETE" else "ASSESS_UPDATE"
        if needed not in (g.get("active_permissions") or ()):
            log_manager.store_user_auth_error_activity(user, f"Insufficient permissions for user: {user.username}")
            return {"error": "not authorized"}, HTTPStatus.UNAUTHORIZED
        osint_source_ids = set()

        if action == "DELETE":
            response, code = NewsItemAggregate.group_action_delete(request.json, user)
        else:
            response, osint_source_ids, code = NewsItemAggregate.group_action(request.json, user)

        sse_manager.news_items_updated()
        if osint_source_ids:
            sse_manager.remote_access_news_items_updated(osint_source_ids)
        return response, code


class DownloadAttachment(Resource):
    """Download attachment API endpoint."""

    @auth_required("ASSESS_ACCESS")
    def post(
        self,
        item_data_id: str,
        attribute_id: str,
    ) -> tuple[dict, HTTPStatus] | Response:
        """Download attachment.

        The attribute is resolved only within its owning news item data, and the
        news item data must pass the caller's ACL - a bare attribute ID from
        another user's group must not yield the file.

        Args:
            item_data_id (str): The item data ID
            attribute_id (str): The attribute ID

        Returns:
            (file): The file, or an error response
        """
        user = auth_manager.get_user_from_jwt()
        if not NewsItemData.allowed_with_acl(item_data_id, user, see=False, access=True, modify=False):
            log_manager.store_user_auth_error_activity(user, f"Unauthorized attachment download for news item data: {item_data_id}")
            return {"error": "not authorized"}, HTTPStatus.UNAUTHORIZED

        attribute = NewsItemData.find_data_attribute(item_data_id, attribute_id)
        if attribute is None or attribute.binary_data is None or attribute.binary_mime_type is None:
            return {"error": "Attachment not found"}, HTTPStatus.NOT_FOUND
        response = send_file(
            io.BytesIO(attribute.binary_data),
            download_name=attribute.value,
            mimetype=attribute.binary_mime_type,
            as_attachment=True,
        )
        response.headers["Access-Control-Expose-Headers"] = "Content-Disposition"
        return response


def initialize(api: object) -> None:
    """Initialize Assess API endpoints."""
    api.add_resource(OSINTSourceGroupsAssess, "/api/v1/assess/osint-source-groups")
    api.add_resource(UnreadCountsByGroup, "/api/v1/assess/osint-source-groups/unread-counts")
    api.add_resource(NewsItemEntryGroups, "/api/v1/assess/news-item-entry-groups")
    api.add_resource(AddNewsItem, "/api/v1/assess/news-items")
    api.add_resource(NewsItemsByGroup, "/api/v1/assess/news-item-aggregates-by-group/<string:group_id>")
    api.add_resource(NewsItemResource, "/api/v1/assess/news-items/<int:item_id>")
    api.add_resource(NewsItemVersions, "/api/v1/assess/news-items/<int:item_id>/versions")
    api.add_resource(NewsItemAggregateResource, "/api/v1/assess/news-item-aggregates/<int:aggregate_id>")
    api.add_resource(GroupAction, "/api/v1/assess/news-item-aggregates-group-action")
    api.add_resource(DownloadAttachment, "/api/v1/assess/news-item-data/<string:item_data_id>/attributes/<int:attribute_id>/file")

    Permission.add("ASSESS_ACCESS", "Assess access", "Access to Assess module")
    Permission.add("ASSESS_CREATE", "Assess create", "Create news item")
    Permission.add("ASSESS_UPDATE", "Assess update", "Update news item")
    Permission.add("ASSESS_DELETE", "Assess delete", "Delete news item")
