"""Analyze API endpoints."""

import io
from http import HTTPStatus

from api import tag
from flask import Response, jsonify, request, send_file
from flask_restful import Api, Resource
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate, HumanMessagePromptTemplate
from managers import asset_manager, auth_manager, cve_import, cve_publication, llm_manager, public_web_manager, tlp, translation_manager
from managers.auth_manager import ACLCheck, auth_required
from managers.cve_services import CveServicesError
from managers.db_manager import db
from managers.log_manager import logger
from managers.sse_manager import sse_manager
from model.attribute import AttributeEnum
from model.news_item import NewsItemAggregate
from model.organization_gna import cvd_organizations
from model.permission import Permission
from model.report_item import ReportItem
from model.report_item_type import AttributeGroupItem, ReportItemType


class ReportItemTypes(Resource):
    """Report item types API endpoint."""

    @auth_required("ANALYZE_ACCESS")
    def get(self) -> dict:
        """Get all report item types.

        Returns:
            (dict): all report item types
        """
        return ReportItemType.get_all_json(None, auth_manager.get_user_from_jwt(), acl_check=True)


class ReportItemGroups(Resource):
    """Report item groups API endpoint."""

    @auth_required("ANALYZE_ACCESS")
    def get(self) -> list:
        """Get all report item groups.

        Returns:
            (list): all report item groups
        """
        return ReportItem.get_groups(auth_manager.get_user_from_jwt())


class ReportItems(Resource):
    """Report items API endpoint."""

    @auth_required("ANALYZE_ACCESS")
    def get(self) -> dict | tuple[dict, HTTPStatus]:
        """Get all report items.

        Returns:
            (dict): all report items
        """
        try:
            report_filter = {}
            if request.args.get("search"):
                report_filter["search"] = request.args["search"]
            if request.args.get("completed"):
                report_filter["completed"] = request.args["completed"]
            if request.args.get("range"):
                report_filter["range"] = request.args["range"]
            if request.args.get("sort"):
                report_filter["sort"] = request.args["sort"]
            if request.args.get("type"):
                # Only reports of a shipped type (its system_key): the GCVE and CVE products take CVD Reports alone.
                report_filter["type"] = request.args["type"]
            if request.args.get("report_item_type_id"):
                # Only reports of one report type: the one picked in the Analyze sidebar.
                report_filter["report_item_type_id"] = int(request.args["report_item_type_id"])
            report_filter.update(tag.list_filter(request.args))

            group = request.args.get("group")
            offset = max(int(request.args.get("offset", 0)), 0)
            limit = min(max(int(request.args.get("limit", 50)), 1), 200)
        except ValueError:
            msg = "Invalid list parameters: offset, limit, ids and report_item_type_id must be whole numbers"
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Get ReportItems failed"
            logger.exception(f"{msg}: {ex}")
            return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR

        return ReportItem.get_json(group, report_filter, offset, limit, auth_manager.get_user_from_jwt())

    @auth_required("ANALYZE_CREATE")
    def post(self) -> tuple[int | dict, HTTPStatus]:
        """Add a new report item.

        Returns:
            new_report_item.id (int): new report item ID
            status (int): status code
        """
        try:
            new_report_item, status = ReportItem.add_report_item(request.json, auth_manager.get_user_from_jwt())
        except ValueError as ex:
            # A language that is not a language code; nothing was stored.
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        if status != HTTPStatus.OK:
            # The reason, e.g. no access to the report type.
            return {"error": new_report_item}, status
        asset_manager.report_item_changed(new_report_item)
        sse_manager.remote_access_report_items_updated(new_report_item.report_item_type_id)
        sse_manager.report_items_updated()

        return new_report_item.id, status


def _notify_public_web_nodes() -> None:
    """Best-effort: tell the public-web nodes to drop their cached data (see public_web_manager)."""
    try:
        from managers import public_web_manager  # noqa: PLC0415 (avoid an import cycle at load)
        from model.public_web_node import PublicWebNode  # noqa: PLC0415

        if public_web_manager.public_web_enabled():
            public_web_manager.notify_nodes(PublicWebNode.get_all())
    except Exception as ex:
        logger.debug(f"Could not notify public-web nodes about a GCVE record: {ex}")


class ReportItemResource(Resource):
    """Report item API endpoint."""

    @auth_required("ANALYZE_ACCESS", ACLCheck.REPORT_ITEM_ACCESS)
    def get(self, report_item_id: int) -> dict:
        """Get a report item.

        Args:
            report_item_id (int): report item ID
        Returns:
            (dict): report item details
        """
        return ReportItem.get_detail_json(report_item_id)

    @auth_required("ANALYZE_UPDATE", ACLCheck.REPORT_ITEM_MODIFY)
    def put(self, report_item_id: int) -> dict | tuple[dict, HTTPStatus]:
        """Update a report item.

        Args:
            report_item_id (int): report item ID
        Returns:
            data (dict): updated report item details
        """
        modified, data = ReportItem.update_report_item(report_item_id, request.json, auth_manager.get_user_from_jwt())
        if data.get("conflict") is not None:
            # The value changed since the client read it; nothing was written. The client
            # decides whether to keep its version or take the stored one.
            return data, HTTPStatus.CONFLICT
        if data.get("error") is not None:
            # A translation or language change that is not allowed; nothing was written.
            return data, HTTPStatus.BAD_REQUEST

        if data.pop("gcve_record_updated", False):
            # A published GCVE record changed: the public webs serving it drop their copy.
            _notify_public_web_nodes()

        if modified is True:
            updated_report_item = ReportItem.find(report_item_id)
            asset_manager.report_item_changed(updated_report_item)
            public_web_manager.report_item_changed(report_item_id)
            sse_manager.report_item_updated(data)
            sse_manager.remote_access_report_items_updated(updated_report_item.report_item_type_id)

        return data

    @auth_required("ANALYZE_DELETE", ACLCheck.REPORT_ITEM_MODIFY)
    def delete(self, report_item_id: int) -> tuple[str, int]:
        """Delete a report item.

        Args:
            report_item_id (int): report item ID
        Returns:
            result (str): what happened to the report item
            code (int): status code
        """
        # Asked while a product still carries it; the gathered reset goes out after the deletion.
        public_web_manager.report_item_changed(report_item_id)
        result, code = ReportItem.delete_report_item(report_item_id)
        if code == HTTPStatus.OK:
            sse_manager.report_items_updated()

        return result, code


def _cve_error(error: Exception) -> tuple[dict, HTTPStatus]:
    """A CVE ID action that failed: refused here (400), or by CVE Services (502, its message)."""
    status = HTTPStatus.BAD_REQUEST if isinstance(error, cve_publication.CvePublicationError) else HTTPStatus.BAD_GATEWAY
    return {"error": str(error)}, status


def _cve_changed(report_item: ReportItem) -> dict:
    """Tell the clients and the public webs that a CVE ID action changed the report; its CVE status."""
    sse_manager.report_items_updated()
    gcve_assignment = getattr(report_item, "gcve_assignment", None)
    if gcve_assignment is not None and gcve_assignment.published:
        # The GCVE record names the CVE ID: the webs serving it drop their copy.
        _notify_public_web_nodes()
    # The CVE field changed with it, as by any edit: a web showing the report in a published product loads it again.
    public_web_manager.report_item_changed(report_item.id)
    return {"cve_status": report_item.cve_status}


class ReportItemCveId(Resource):
    """Reserve a CVE ID for a CVD Report through CVE Services (this organisation as a CNA)."""

    @auth_required("ANALYZE_UPDATE", ACLCheck.REPORT_ITEM_MODIFY)
    def post(self, report_item_id: int) -> tuple[dict, HTTPStatus] | dict:
        """Reserve a CVE ID and write it into the report's CVE field.

        Args:
            report_item_id (int): The CVD Report.

        Returns:
            dict: ``{"cve_status": ...}``, or ``{"error"}`` with 400 (not possible here) or 502 (CVE Services refused).
        """
        report_item = ReportItem.find(report_item_id)
        if report_item is None:
            return {"error": "Report item not found"}, HTTPStatus.NOT_FOUND
        try:
            cve_publication.reserve(report_item, cve_publication.credentials_for(report_item))
        except (cve_publication.CvePublicationError, CveServicesError) as error:
            return _cve_error(error)
        return _cve_changed(report_item)


class ReportItemCveIdReject(Resource):
    """Reject a CVD Report's CVE ID at CVE Services."""

    @auth_required("ANALYZE_UPDATE", ACLCheck.REPORT_ITEM_MODIFY)
    def post(self, report_item_id: int) -> tuple[dict, HTTPStatus] | dict:
        """Reject the CVE ID with the reason given (``{"reason"}``), and free the CVE field.

        Args:
            report_item_id (int): The CVD Report.

        Returns:
            dict: ``{"cve_status": ...}``, or ``{"error"}`` with 400 or 502.
        """
        report_item = ReportItem.find(report_item_id)
        if report_item is None:
            return {"error": "Report item not found"}, HTTPStatus.NOT_FOUND
        reason = (request.json or {}).get("reason") if request.is_json else None
        try:
            cve_publication.reject(report_item, str(reason or ""), cve_publication.credentials_for(report_item))
        except (cve_publication.CvePublicationError, CveServicesError) as error:
            return _cve_error(error)
        return _cve_changed(report_item)


def _import_error(error: Exception) -> tuple[dict, HTTPStatus]:
    """A CVE that cannot fill a report: not one, or rejected (400); no published record (404); CVE Services away (502)."""
    if isinstance(error, CveServicesError):
        status = HTTPStatus.NOT_FOUND if error.status == HTTPStatus.NOT_FOUND else HTTPStatus.BAD_GATEWAY
    else:
        status = HTTPStatus.BAD_REQUEST
    return {"error": str(error)}, status


class CveRecordCvd(Resource):
    """What a CVE's published record fills a CVD Report with, for one being written."""

    @auth_required(["ANALYZE_CREATE", "ANALYZE_UPDATE"])
    def get(self, cve_id: str) -> tuple[dict, HTTPStatus]:
        """The record's values by CVD field key (see managers.cve_import).

        Args:
            cve_id (str): The CVE ID.

        Returns:
            dict: ``{"cve_id", "title", "fields": {key: [{"value", "value_description"}]}, "skipped"}``,
                or ``{"error"}`` with 400, 404 or 502.
        """
        try:
            return cve_import.fetch(cve_id).to_json(), HTTPStatus.OK
        except (cve_import.CveImportError, CveServicesError) as error:
            return _import_error(error)


def _held_cve(report_item: ReportItem) -> str:
    """The CVE a report's CVE field holds, as CVE Services writes it; empty when it holds none."""
    return (cve_publication.cve_field_value(report_item) or "").strip().upper()


def _cvd_report_to_fill(report_item_id: int, cve_id: str) -> ReportItem | tuple[dict, HTTPStatus]:
    """The saved CVD Report to fill from ``cve_id``, as it is stored now.

    Args:
        report_item_id (int): The report.
        cve_id (str): The CVE asked for; empty to take the one the report's CVE field holds.

    Returns:
        ReportItem | tuple: The report, or the answer that says why it cannot be filled: gone
            (404), not a CVD Report or holding another CVE (400).
    """
    report_item = ReportItem.find(report_item_id)
    if report_item is None:
        return {"error": "Report item not found"}, HTTPStatus.NOT_FOUND
    if not getattr(report_item, "is_cvd", False):
        return {"error": "Only a CVD Report is filled from a CVE"}, HTTPStatus.BAD_REQUEST
    held = _held_cve(report_item)
    if held and cve_id and cve_id != held:
        return {"error": f"The report's CVE field holds {held}: it is filled from that CVE"}, HTTPStatus.BAD_REQUEST
    return report_item


class ReportItemCvdFill(Resource):
    """Fill the empty fields of a saved CVD Report from a CVE's published record."""

    @auth_required("ANALYZE_UPDATE", ACLCheck.REPORT_ITEM_MODIFY)
    def post(self, report_item_id: int) -> tuple[dict, HTTPStatus]:
        """Fill the report from ``{"cve_id"}``, or from the CVE its CVE field holds.

        Args:
            report_item_id (int): The CVD Report.

        Returns:
            dict: ``{"filled", "kept", "skipped"}`` (field titles; values no field took), or
                ``{"error"}`` with 400, 404 or 502.
        """
        wanted = str(((request.json or {}) if request.is_json else {}).get("cve_id") or "").strip().upper()
        report_item = _cvd_report_to_fill(report_item_id, wanted)
        if isinstance(report_item, tuple):
            return report_item
        try:
            imported = cve_import.fetch(wanted or _held_cve(report_item))
        except (cve_import.CveImportError, CveServicesError) as error:
            return _import_error(error)
        # CVE Services took its time, and the report may have been edited or deleted meanwhile:
        # it is filled as it is stored now, not as it was read before the call. The locks first,
        # as an editor saves before letting go of one.
        locks = sse_manager.get_report_item_locks(report_item_id)
        db.session.expire_all()
        report_item = _cvd_report_to_fill(report_item_id, imported.cve_id)
        if isinstance(report_item, tuple):
            return report_item
        result = ReportItem.fill_cvd_fields(report_item, imported, auth_manager.get_user_from_jwt(), locks)
        if result.get("error"):
            return {"error": result["error"]}, HTTPStatus.BAD_REQUEST
        events = result.pop("events")
        if result.pop("gcve_record_updated"):
            # A published GCVE record changed: the public webs serving it drop their copy.
            _notify_public_web_nodes()
        if events:
            asset_manager.report_item_changed(report_item)
            public_web_manager.report_item_changed(report_item_id)
            for event in events:
                sse_manager.report_item_updated(event)
            sse_manager.report_items_updated()
            sse_manager.remote_access_report_items_updated(report_item.report_item_type_id)
        return result, HTTPStatus.OK


class CvdStatus(Resource):
    """Where the user's CVD Reports can be published: their organizations with a GNA number or a CVE Services account."""

    @auth_required("ANALYZE_ACCESS")
    def get(self) -> dict:
        """The organizations a CVD Report of the user can belong to, and what each publishes it as.

        Returns:
            dict: ``{"organizations": [{id, name, gna_id, short_name, gna_configured, cna_configured}],
                "gna_configured", "cna_configured"}`` (the last two: whether any of them has it).
        """
        organizations = cvd_organizations(auth_manager.get_user_from_jwt())
        return {
            "organizations": organizations,
            "gna_configured": any(target["gna_configured"] for target in organizations),
            "cna_configured": any(target["cna_configured"] for target in organizations),
        }


class ReportItemData(Resource):
    """Report item data API endpoint."""

    @auth_required("ANALYZE_ACCESS")
    def get(self, report_item_id: int) -> dict | tuple[dict, HTTPStatus]:
        """Get updated report item data.

        Args:
            report_item_id (int): report item ID
        Returns:
            (dict): updated report item data
        """
        try:
            data = {}
            for key in [
                "update",
                "add",
                "title",
                "title_prefix",
                "state_id",
                "attribute_id",
                "aggregate_ids",
                "remote_report_item_ids",
                "language",
                "source_language",
            ]:
                value = request.args.get(key)
                # empty value '' also means: this field changed, refetch
                if value is not None:
                    if key in ["aggregate_ids", "remote_report_item_ids"]:
                        data[key] = value.split("--")
                    else:
                        data[key] = value
        except Exception as ex:
            msg = "Get ReportItemData failed"
            logger.exception(f"{msg}: {ex}")
            return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR

        user = auth_manager.get_user_from_jwt()
        if not auth_manager.check_acl(report_item_id, ACLCheck.REPORT_ITEM_ACCESS, user):
            msg = "ACL check failed"
            logger.warning(msg)
            return {"error": msg}, HTTPStatus.UNAUTHORIZED

        return ReportItem.get_updated_data(report_item_id, data)


class ReportItemLocks(Resource):
    """Report item locks API endpoint."""

    @auth_required("ANALYZE_UPDATE", ACLCheck.REPORT_ITEM_MODIFY)
    def get(self, report_item_id: int) -> Response:
        """Get report item locks.

        Args:
            report_item_id (int): report item ID
        Returns:
            (Response): report item locks, as JSON
        """
        return jsonify(sse_manager.get_report_item_locks(report_item_id))


class ReportItemLock(Resource):
    """Report item lock API endpoint."""

    @auth_required("ANALYZE_UPDATE", ACLCheck.REPORT_ITEM_MODIFY)
    def put(self, report_item_id: int, field_id: int) -> None:
        """Lock a report item field.

        Args:
            report_item_id (int): report item ID
            field_id (int): field ID
        """
        sse_manager.report_item_lock(report_item_id, field_id, auth_manager.get_user_from_jwt().id)


class ReportItemUnlock(Resource):
    """Report item unlock API endpoint."""

    @auth_required("ANALYZE_UPDATE", ACLCheck.REPORT_ITEM_MODIFY)
    def put(self, report_item_id: int, field_id: int) -> None:
        """Unlock a report item field.

        Args:
            report_item_id (int): report item ID
            field_id (int): field ID
        """
        sse_manager.report_item_unlock(report_item_id, field_id, auth_manager.get_user_from_jwt().id)


class ReportItemHoldLock(Resource):
    """Report item hold lock API endpoint."""

    @auth_required("ANALYZE_UPDATE", ACLCheck.REPORT_ITEM_MODIFY)
    def put(self, report_item_id: int, field_id: int) -> None:
        """Hold a report item lock.

        Args:
            report_item_id (int): report item ID
            field_id (int): field ID
        """
        sse_manager.report_item_hold_lock(report_item_id, field_id, auth_manager.get_user_from_jwt().id)


class ReportItemAttributeEnums(Resource):
    """Report item attribute enums API endpoint."""

    @auth_required("ANALYZE_ACCESS")
    def get(self, attribute_id: int) -> dict:
        """Get report item attribute enums.

        Args:
            attribute_id (int): attribute ID
        Returns:
            (dict): report item attribute enums
        """
        search = request.args.get("search")
        offset = request.args.get("offset", 0)
        limit = request.args.get("limit", 10)
        return AttributeEnum.get_for_attribute_json(attribute_id, search, offset, limit)


class ReportItemAddAttachment(Resource):
    """Add a report item attachment."""

    @auth_required(["ANALYZE_CREATE", "ANALYZE_UPDATE"], ACLCheck.REPORT_ITEM_MODIFY)
    def post(self, report_item_id: int) -> dict | tuple[dict, HTTPStatus]:
        """Add a report item attachment.

        Args:
            report_item_id (int): report item ID
        Returns:
            data (dict): updated report item details
        """
        file = request.files.get("file")
        if file:
            user = auth_manager.get_user_from_jwt()
            attribute_group_item_id = request.form["attribute_group_item_id"]
            description = request.form["description"]
            data = ReportItem.add_attachment(report_item_id, attribute_group_item_id, user, file, description)
            if data.get("error") is not None:
                # Not an attachment field of the report's type, or refused for a published record; nothing was stored.
                return data, HTTPStatus.BAD_REQUEST
            if data.pop("gcve_record_updated", False):
                # A published GCVE record changed: the public webs serving it drop their copy.
                _notify_public_web_nodes()
            updated_report_item = ReportItem.find(report_item_id)
            asset_manager.report_item_changed(updated_report_item)
            public_web_manager.report_item_changed(report_item_id)
            sse_manager.report_item_updated(data)
            sse_manager.remote_access_report_items_updated(updated_report_item.report_item_type_id)

            return data
        return {"error": "No file provided"}, HTTPStatus.INTERNAL_SERVER_ERROR


class ReportItemRemoveAttachment(Resource):
    """Remove a report item attachment."""

    @auth_required("ANALYZE_UPDATE", ACLCheck.REPORT_ITEM_MODIFY)
    def delete(self, report_item_id: int, attribute_id: int) -> tuple[dict, HTTPStatus] | None:
        """Remove a report item attachment.

        Args:
            report_item_id (int): report item ID
            attribute_id (int): attribute ID
        Returns:
            (dict): updated report item details
        """
        user = auth_manager.get_user_from_jwt()
        data = ReportItem.remove_attachment(report_item_id, attribute_id, user)
        if data.get("error") is not None:
            # Not an attachment, the reserved CVE ID, or refused for a published record; nothing was removed.
            return data, HTTPStatus.BAD_REQUEST
        if data.pop("gcve_record_updated", False):
            # A published GCVE record changed: the public webs serving it drop their copy.
            _notify_public_web_nodes()
        updated_report_item = ReportItem.find(report_item_id)
        asset_manager.report_item_changed(updated_report_item)
        public_web_manager.report_item_changed(report_item_id)
        sse_manager.report_item_updated(data)
        sse_manager.remote_access_report_items_updated(updated_report_item.report_item_type_id)
        return None

    @auth_required("ANALYZE_UPDATE", ACLCheck.REPORT_ITEM_MODIFY)
    def put(self, report_item_id: int, attribute_id: int) -> tuple[dict, int] | dict:
        """Update the description of an existing attachment."""
        payload = request.get_json(silent=True) or {}
        description = payload.get("description", "")
        if not isinstance(description, str):
            return {"error": "Attachment description must be a string"}, HTTPStatus.BAD_REQUEST

        user = auth_manager.get_user_from_jwt()
        data = ReportItem.update_attachment_description(report_item_id, attribute_id, user, description)
        if data is None:
            return {"error": "Attachment not found"}, HTTPStatus.NOT_FOUND

        updated_report_item = ReportItem.find(report_item_id)
        asset_manager.report_item_changed(updated_report_item)
        public_web_manager.report_item_changed(report_item_id)
        sse_manager.report_item_updated(data)
        sse_manager.remote_access_report_items_updated(updated_report_item.report_item_type_id)
        return data


class ReportItemDownloadAttachment(Resource):
    """Download a report item attachment."""

    @auth_required("ANALYZE_ACCESS", ACLCheck.REPORT_ITEM_ACCESS)
    def post(
        self,
        report_item_id: int,
        attribute_id: int,
    ) -> object | tuple[dict, HTTPStatus] | None:
        """Download a report item attachment.

        Args:
            report_item_id (int): report item ID
            attribute_id (int): attribute ID
        Returns:
            (file): report item attachment
        """
        report_item_attribute = ReportItem.find_attachment(report_item_id, attribute_id)
        if report_item_attribute is None:
            return {"error": "Attachment not found"}, HTTPStatus.NOT_FOUND
        response = send_file(
            io.BytesIO(report_item_attribute.binary_data),
            download_name=report_item_attribute.value,
            mimetype=report_item_attribute.binary_mime_type,
            as_attachment=True,
        )
        response.headers["Access-Control-Expose-Headers"] = "Content-Disposition"
        return response


def _generate_tlp_refusal(ai_provider: object, body: dict) -> str | None:
    """Explain why generating for this report may not use the provider, or return None.

    A saved report is checked by its stored TLP; a report still being written sends the TLP
    values of its form, as there is nothing stored yet.

    Args:
        ai_provider (AiProvider): The attribute's provider.
        body (dict): The request: ``report_item_id``, or ``tlp`` (list of values, absent when
            the report type has no TLP field).

    Returns:
        str | None: The refusal.
    """
    report_item_id = body.get("report_item_id")
    if report_item_id:
        report_item = ReportItem.find(report_item_id)
        if report_item is not None:
            return llm_manager.tlp_refusal(ai_provider, llm_manager.report_tlp_levels(report_item), "The report")
    levels = body.get("tlp")
    if isinstance(levels, list):
        return llm_manager.tlp_refusal(ai_provider, [tlp.normalize(value) for value in levels], "The report")
    return None


class ReportItemTags(Resource):
    """The tags people put on a report item."""

    @auth_required("ANALYZE_UPDATE", ACLCheck.REPORT_ITEM_MODIFY)
    def put(self, report_item_id: int) -> tuple[dict, HTTPStatus]:
        """Make ``tag_ids`` the report's tags.

        Args:
            report_item_id (int): The report item ID.

        Returns:
            (dict, int): ``{"tags"}``, or why they were refused.
        """
        if ReportItem.find(report_item_id) is None:
            return {"error": "Report item not found"}, HTTPStatus.NOT_FOUND
        user = auth_manager.get_user_from_jwt()
        try:
            tag_ids = ReportItem.set_tags(report_item_id, (request.json or {}).get("tag_ids"), user)
        except ValueError as ex:
            db.session.rollback()
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        sse_manager.report_item_updated({"report_item_id": report_item_id, "user_id": user.id, "tags": tag_ids})
        public_web_manager.report_item_changed(report_item_id)
        sse_manager.report_items_updated()
        return {"tags": tag_ids}, HTTPStatus.OK


class ReportItemTranslationReview(Resource):
    """Mark AI translations of a report item as reviewed, without changing them."""

    @auth_required("ANALYZE_UPDATE", ACLCheck.REPORT_ITEM_MODIFY)
    def post(self, report_item_id: int) -> tuple[dict, HTTPStatus]:
        """Review the AI translations of one ``language``: the ``fields`` named, or all of them.

        Args:
            report_item_id (int): report item ID
        Returns:
            (dict, HTTPStatus): The keys reviewed and skipped for a lock, and the report's translations.
        """
        body = request.json or {}
        report_item = ReportItem.find(report_item_id)
        if report_item is None:
            return {"error": "Report item not found"}, HTTPStatus.NOT_FOUND
        language = body.get("language")
        fields = body.get("fields")
        if fields is not None and not isinstance(fields, list):
            return {"error": "fields must be a list"}, HTTPStatus.BAD_REQUEST
        if not report_item.language or language not in report_item.variant_languages():
            return {"error": "The report is not translated into this language"}, HTTPStatus.BAD_REQUEST

        user = auth_manager.get_user_from_jwt()
        reviewed, skipped_locked = translation_manager.review_language(report_item, language, user, fields)
        if reviewed:
            # Other open dialogs reload the translations, and lists their status.
            sse_manager.report_item_updated(
                {"report_item_id": report_item_id, "translated": True, "languages": [language], "user_id": user.id},
            )
            sse_manager.report_items_updated()
            public_web_manager.report_item_changed(report_item_id)
        translations = ReportItem.find(report_item_id).translations_json()
        return {"reviewed": reviewed, "skipped_locked": skipped_locked, "translations": translations}, HTTPStatus.OK


class ReportItemTranslate(Resource):
    """Translate a report item into its report type's languages with AI."""

    @auth_required("ANALYZE_UPDATE", ACLCheck.REPORT_ITEM_MODIFY)
    def post(self, report_item_id: int) -> tuple[dict, HTTPStatus]:
        """Translate fields, a language, or the whole report.

        The body may name ``languages`` (default: all the report type's), ``fields`` (default:
        every empty or outdated one) and ``overwrite_manual``. Fields of one language are
        translated in the request; anything bigger runs in the background and reports progress
        over SSE.

        Args:
            report_item_id (int): report item ID
        Returns:
            (dict, HTTPStatus): The result, or that the job started.
        """
        body = request.json or {}
        user = auth_manager.get_user_from_jwt()
        report_item = ReportItem.find(report_item_id)
        if report_item is None:
            return {"error": "Report item not found"}, HTTPStatus.NOT_FOUND

        languages = body.get("languages") or report_item.variant_languages()
        fields = body.get("fields")
        overwrite_manual = bool(body.get("overwrite_manual"))
        if not isinstance(languages, list) or (fields is not None and not isinstance(fields, list)):
            return {"error": "languages and fields must be lists"}, HTTPStatus.BAD_REQUEST

        error = translation_manager.check_translatable(report_item, languages)
        if error is not None:
            return {"error": error}, HTTPStatus.BAD_REQUEST
        if translation_manager.job_running(report_item_id):
            return {"error": "The report is already being translated"}, HTTPStatus.CONFLICT

        if fields and len(languages) == 1:
            try:
                result = translation_manager.translate_language(report_item, languages[0], user, fields, overwrite_manual)
            except llm_manager.LlmError as llm_error:
                return {"error": str(llm_error)}, HTTPStatus.BAD_REQUEST
            sse_manager.report_item_updated(
                {"report_item_id": report_item_id, "translated": True, "languages": languages, "user_id": user.id},
            )
            public_web_manager.report_item_changed(report_item_id)
            return {"results": [result.to_dict()], "translations": ReportItem.find(report_item_id).translations_json()}, HTTPStatus.OK

        if not translation_manager.start_job(report_item_id, languages, user, overwrite_manual):
            return {"error": "The report is already being translated"}, HTTPStatus.CONFLICT
        return {"started": True, "languages": languages}, HTTPStatus.ACCEPTED


class ReportItemLlmGenerate(Resource):
    """Report item types API endpoint."""

    @auth_required(["ANALYZE_CREATE", "ANALYZE_UPDATE"])
    def post(self, attribute_id: int) -> dict | tuple[dict, int]:
        """Generate an AI overview."""
        try:
            if not isinstance(request.json, dict):
                return {"error": "Send the news item ids as an object"}, HTTPStatus.BAD_REQUEST
            news_item_agreggate_ids = request.json.get("news_item_agreggate_ids")
            attr = AttributeGroupItem.find(attribute_id)
            if attr is None:
                return {"error": f"Unknown attribute (Attribute ID: {attribute_id})"}, HTTPStatus.NOT_FOUND
            ai_prompt = attr.ai_prompt
            ai_provider = attr.ai_provider
            if not ai_provider or not ai_prompt:
                return {"message": f"Unknown AI model or empty AI prompt! (Attribute ID: {attribute_id})"}

            refusal = _generate_tlp_refusal(ai_provider, request.json)
            if refusal is not None:
                return {"error": refusal}, HTTPStatus.FORBIDDEN

            documents_for_llm = []
            document_nr = 0

            for agreggate_id in news_item_agreggate_ids:
                aggregate = NewsItemAggregate.find(agreggate_id)
                for news_item in aggregate.news_items:
                    document_nr += 1
                    text = f"--- START PAGE {document_nr} ---\n"
                    text += f"Title: {news_item.news_item_data.title}\n"
                    text += f"Source: {news_item.news_item_data.source}\n"
                    text += f"Link: {news_item.news_item_data.link}\n"
                    text += f"Author: {news_item.news_item_data.author}\n"
                    text += f"Language: {news_item.news_item_data.language}\n"
                    text += f"Collected: {news_item.news_item_data.collected}\n"
                    text += f"Body:\n{news_item.news_item_data.content_plaintext}\n"
                    text += f"--- END PAGE {document_nr} ---\n\n"
                    documents_for_llm.append(Document(page_content=text, metadata={"page": document_nr}))

            if not documents_for_llm:
                msg = f"LLM generate: No news items to process (Report ID: {news_item_agreggate_ids})"
                logger.debug(msg)

            context_text = "\n\n".join(doc.page_content for doc in documents_for_llm)

            try:
                llm = llm_manager.build_chat_model(ai_provider)
            except llm_manager.LlmError:
                msg = f"LLM generate: unsupported local model type '{ai_provider.api_type}'"
                logger.warning(msg)
                return {"message": msg}, 400

            # tweaking prompt doesn't matter that much as using good model (good model -> better understanding what you want from him)
            text = (
                "You are a data analyst AI assistant. Your task is to carefully analyze the provided User data and answer the User question "
                "based on that data. Follow these steps strictly:\n"
                "1. Read and understand the User question.\n"
                "2. Carefully review the attached User data.\n"
                "3. Identify relevant patterns, structures, anomalies, or relationships within the User data.\n"
                "4. Provide a clear, concise, and data-supported answer to the User question.\n"
                "5. Do not add any introduction or summary unless explicitly asked in User question.\n"
                "6. Only rely on the given User data for your answer. Do not invent or assume anything outside the scope of the User data.\n"
                "---\n"
                "User question:\n"
                "{question}\n"
                "---\n"
                "User data:\n"
                "{context}\n"
            )

            prompt_template = [HumanMessagePromptTemplate.from_template(text)]
            logger.debug(
                f"_____ LLM prompt ({ai_provider.model}): _____\n"
                + text.replace("{question}", ai_prompt).replace("{context}", "".join(doc.page_content for doc in documents_for_llm))
                + "_______________________",
            )

            prompt = ChatPromptTemplate.from_messages(prompt_template)
            messages = prompt.format_messages(
                question=ai_prompt,
                context=context_text,
            )

            try:
                result = llm.invoke(messages)
            except Exception as ex:
                msg = f"Connect to LLM failed: {ex}"
                logger.error(msg)
                return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR
            else:
                logger.debug(f"_____ LLM output: _____\n{result.content}\n_______________________")
                return {"message": result.content}

        except Exception as ex:
            msg = "LLM prompt construction failed (see logs)"
            logger.exception(f"{msg}: {ex}")
            return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR


class ReportItemsByAggregate(Resource):
    """Report items by aggregate API endpoint."""

    @auth_required("ANALYZE_ACCESS")
    def get(self, aggregate_id: int) -> tuple[dict, int]:
        """Get all report items for a specific news item aggregate.

        Args:
            aggregate_id (int): News item aggregate ID

        Returns:
            (dict): list of report items containing this aggregate
            (int): status code
        """
        try:
            report_items = ReportItem.get_by_aggregate(aggregate_id, auth_manager.get_user_from_jwt())
        except Exception as ex:
            msg = "Get ReportItems by aggregate failed"
            logger.exception(f"{msg}: {ex}")
            return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR
        else:
            return {"data": report_items}, HTTPStatus.OK


def initialize(api: Api) -> None:
    """Initialize API endpoints.

    Args:
        api (Api): an instance of flask_restful.Api
    """
    api.add_resource(ReportItemTypes, "/api/v1/analyze/report-item-types")
    api.add_resource(ReportItemGroups, "/api/v1/analyze/report-item-groups")
    api.add_resource(ReportItems, "/api/v1/analyze/report-items")
    api.add_resource(ReportItemsByAggregate, "/api/v1/analyze/report-items-by-aggregate/<int:aggregate_id>")
    api.add_resource(ReportItemResource, "/api/v1/analyze/report-items/<int:report_item_id>")
    api.add_resource(ReportItemData, "/api/v1/analyze/report-items/<int:report_item_id>/data")
    api.add_resource(ReportItemLocks, "/api/v1/analyze/report-items/<int:report_item_id>/field-locks")
    api.add_resource(ReportItemLock, "/api/v1/analyze/report-items/<int:report_item_id>/field-locks/<field_id>/lock")
    api.add_resource(ReportItemUnlock, "/api/v1/analyze/report-items/<int:report_item_id>/field-locks/<field_id>/unlock")
    api.add_resource(ReportItemHoldLock, "/api/v1/analyze/report-items/<int:report_item_id>/field-locks/<field_id>/hold")
    api.add_resource(ReportItemAttributeEnums, "/api/v1/analyze/report-item-attributes/<int:attribute_id>/enums")
    api.add_resource(ReportItemAddAttachment, "/api/v1/analyze/report-items/<int:report_item_id>/file-attributes")
    api.add_resource(ReportItemRemoveAttachment, "/api/v1/analyze/report-items/<int:report_item_id>/file-attributes/<int:attribute_id>")
    api.add_resource(
        ReportItemDownloadAttachment,
        "/api/v1/analyze/report-items/<int:report_item_id>/file-attributes/<int:attribute_id>/file",
    )
    api.add_resource(ReportItemLlmGenerate, "/api/v1/analyze/report-item-attributes/<int:attribute_id>/llm-generate")
    api.add_resource(ReportItemTranslate, "/api/v1/analyze/report-items/<int:report_item_id>/translate")
    api.add_resource(ReportItemTranslationReview, "/api/v1/analyze/report-items/<int:report_item_id>/translations/review")
    api.add_resource(ReportItemTags, "/api/v1/analyze/report-items/<int:report_item_id>/tags")
    api.add_resource(ReportItemCveId, "/api/v1/analyze/report-items/<int:report_item_id>/cve-id")
    api.add_resource(ReportItemCveIdReject, "/api/v1/analyze/report-items/<int:report_item_id>/cve-id/reject")
    api.add_resource(CvdStatus, "/api/v1/analyze/cvd-status")
    api.add_resource(ReportItemCvdFill, "/api/v1/analyze/report-items/<int:report_item_id>/cvd-fill")
    api.add_resource(CveRecordCvd, "/api/v1/analyze/cve-records/<string:cve_id>/cvd")

    Permission.add("ANALYZE_ACCESS", "Analyze access", "Access to Analyze module")
    Permission.add("ANALYZE_CREATE", "Analyze create", "Create report item")
    Permission.add("ANALYZE_UPDATE", "Analyze update", "Update report item")
    Permission.add("ANALYZE_DELETE", "Analyze delete", "Delete report item")
