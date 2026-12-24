"""Configuration module API."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flask_restful import Api

import io
import os
from http import HTTPStatus

import requests
from auth import oauth2_authenticator, saml_authenticator, saml_federation, saml_metadata, session_cookie
from auth import url_guard as saml_url_guard
from auth.base_authenticator import AUTH_TIME_CLAIM, SESSION_ID_CLAIM, BaseAuthenticator, session_credential
from flask import Response, request, send_file
from flask_jwt_extended import get_jwt
from flask_restful import Resource
from managers import (
    api_key_manager,
    auth_manager,
    bots_manager,
    certificate_manager,
    collectors_manager,
    content_language,
    llm_manager,
    log_manager,
    notification_manager,
    permission_ceiling,
    presenters_manager,
    publishers_manager,
    remote_manager,
    report_types_manager,
    template_preview,
)
from managers.auth_manager import auth_required, get_user_from_jwt, jwt_token_required
from managers.db_manager import db
from managers.sse_manager import sse_manager
from managers.stored_secrets import StoredSecretError, changed_destination, hide_secret_parameters, keep_stored_api_key, refuse_moved_secret
from model import (
    acl_entry,
    ai_provider,
    apikey,
    attribute,
    attribute_extraction_rule,
    auth_provider,
    bot_preset,
    bots_node,
    collectors_node,
    data_provider,
    organization,
    organization_gna,
    osint_source,
    presenters_node,
    product_format,
    product_preset,
    public_web,
    public_web_node,
    public_web_template,
    publishers_node,
    publishing_channel,
    remote,
    report_item_type,
    role,
    security_settings,
    setting,
    traefik_settings,
    user,
    word_list,
)
from model.glossary import GlossaryEntry
from model.news_item import NewsItemAggregate
from model.permission import Permission
from model.state import StateDefinition, StateEntityType
from model.tag import Tag, TagEntityType
from shared.schema.ai_provider import AiProviderPresentationSchema
from shared.schema.attribute_extraction_rule import AttributeExtractionRuleSchema
from shared.schema.auth_provider import AuthProviderSchema
from shared.schema.data_provider import DataProviderPresentationSchema
from shared.schema.role import PermissionSchema
from shared.schema.security_settings import SecuritySettingsSchema
from shared.schema.state import StateDefinitionSchema, StateEntityTypeSchema
from shared.schema.traefik_settings import TraefikSettingsSchema
from shared.url_guard import allowed_targets_problem
from sqlalchemy.exc import IntegrityError

# Fetching an admin-supplied metadata URL is a server-side request: keep it tight.
SAML_METADATA_TIMEOUT = 10
SAML_METADATA_MAX_BYTES = 2 * 1024 * 1024


def _switch_state() -> bool | None:
    """What a switch request asks for: its ``enabled``, when that is a real true or false.

    A switch is a PUT of ``{"enabled": true}`` or ``{"enabled": false}``. Anything else answers
    None here and is refused by the endpoint (:func:`_not_a_switch`): an empty body, or the text
    "false", used to switch the thing on.
    """
    body = request.get_json(silent=True)
    enabled = body.get("enabled") if isinstance(body, dict) else None
    return enabled if isinstance(enabled, bool) else None


def _not_a_switch() -> tuple[dict, HTTPStatus]:
    """The answer to a switch request that says neither on nor off."""
    return {"error": 'Send {"enabled": true} or {"enabled": false}'}, HTTPStatus.BAD_REQUEST


def _whole_number(value: object) -> int | None:
    """The whole number a request names in digits, None for anything else.

    ``str.isdigit`` alone does not make ``int`` safe: it is also true for characters such as
    "²", which ``int`` refuses, and the request then answered 500.

    Args:
        value (object): A query argument or a JSON value.

    Returns:
        int | None: The number, or None.
    """
    text = str(value or "")
    if not text.isdigit():
        return None
    try:
        return int(text)
    except ValueError:
        return None


def _delete_failed(msg: str, ex: Exception) -> tuple[dict, HTTPStatus]:
    """Log a failed delete and answer with a status the GUI can tell apart.

    A row that other records still reference fails at commit with an IntegrityError. That
    is a conflict with the current data - the admin has to detach those records first - not
    a malformed request, so it answers 409 and the GUI can say "in use" only when it is.

    Args:
        msg (str): What could not be deleted, e.g. "Could not delete role".
        ex (Exception): The exception the delete raised.

    Returns:
        (dict, HTTPStatus): The error body and 409 or 400.
    """
    status = HTTPStatus.BAD_REQUEST
    if isinstance(ex, IntegrityError):
        msg = f"{msg}: it is still in use"
        status = HTTPStatus.CONFLICT
    log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
    return {"error": msg}, status


def _node_refused(status: int) -> tuple[dict, int] | None:
    """The answer to an update of a node that was not saved; None when it was.

    Before a node is stored it is asked what it offers (its collectors, presenters, publishers
    or bots). Any answer but 200 - a wrong key, an error behind its proxy - leaves the stored
    node as it was. The update endpoints answered 200 all the same, and the dialog closed as if
    the change had been saved. The node's status is passed on, as the create endpoints do,
    unless it is no error status at all.

    Args:
        status (int): What the node answered, as its manager returns it.

    Returns:
        (dict, int) | None: The error with its status, or None for a node that was saved.
    """
    if status == HTTPStatus.OK:
        return None
    answer = status if status >= HTTPStatus.BAD_REQUEST else HTTPStatus.BAD_GATEWAY
    return {"error": f"The node answered HTTP {int(status)}, the change was not saved"}, answer


class DictionariesReloadResource(Resource):
    """Dictionaries reload API endpoint."""

    @auth_required("CONFIG_ATTRIBUTE_UPDATE")
    def get(self, dictionary_type: str) -> tuple[str | dict, HTTPStatus]:
        """Reload dictionaries.

        Args:
            dictionary_type (str): The dictionary type
        Returns:
            (dict, HTTPStatus): The result of the reload
        """
        try:
            attribute.Attribute.load_dictionaries(dictionary_type)
        except attribute.AttributeNotFoundError as ex:
            return {"error": str(ex)}, HTTPStatus.NOT_FOUND
        return "success", HTTPStatus.OK


def _attribute_locked(attribute_id: int) -> tuple[dict, HTTPStatus] | None:
    """Refuse changing an attribute (or its constants) a shipped report type relies on."""
    title = attribute.Attribute.shipped_type_using(attribute_id)
    if title is None:
        return None
    return {"error": f"The attribute is part of '{title}', which ships with Taranis, and cannot be changed"}, HTTPStatus.CONFLICT


class AttributesResource(Resource):
    """Attributes API endpoint."""

    @auth_required("CONFIG_ATTRIBUTE_ACCESS")
    def get(self) -> dict:
        """Get all attributes.

        Returns:
            (dict): The attributes
        """
        search = request.args.get("search")
        return attribute.Attribute.get_all_json(search)

    @auth_required("CONFIG_ATTRIBUTE_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create an attribute.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            attribute.Attribute.add_attribute(request.json)
        except Exception as ex:
            msg = "Could not create attribute"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class AttributeResource(Resource):
    """Attribute API endpoint."""

    @auth_required("CONFIG_ATTRIBUTE_UPDATE")
    def put(self, attribute_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update an attribute.

        Args:
            attribute_id (int): The attribute ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        locked = _attribute_locked(attribute_id)
        if locked:
            return locked
        try:
            attribute.Attribute.update(attribute_id, request.json)
        except attribute.AttributeNotFoundError as ex:
            return {"error": str(ex)}, HTTPStatus.NOT_FOUND
        except Exception as ex:
            msg = "Could not update attribute"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_ATTRIBUTE_DELETE")
    def delete(self, attribute_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete an attribute.

        Args:
            attribute_id (int): The attribute ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        locked = _attribute_locked(attribute_id)
        if locked:
            return locked
        try:
            return attribute.Attribute.delete_attribute(attribute_id)
        except attribute.AttributeInUseError as ex:
            # Not an error on the server's part: the admin has to detach the attribute from
            # those report types first, so say which ones rather than a generic failure.
            msg = f"Attribute is used by report types: {', '.join(ex.report_types)}"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg)
            return {"error": msg, "report_types": ex.report_types}, HTTPStatus.CONFLICT
        except attribute.AttributeNotFoundError as ex:
            return {"error": str(ex)}, HTTPStatus.NOT_FOUND
        except Exception as ex:
            return _delete_failed("Could not delete attribute", ex)


class AttributeEnumsResource(Resource):
    """Attribute enums API endpoint."""

    @auth_required("CONFIG_ATTRIBUTE_ACCESS")
    def get(self, attribute_id: int) -> dict:
        """Get all attribute enums.

        Args:
            attribute_id (int): The attribute ID
        Returns:
            (dict): The attribute enums
        """
        search = request.args.get("search")
        offset = request.args.get("offset", 0)
        limit = request.args.get("limit", 10)
        return attribute.AttributeEnum.get_for_attribute_json(attribute_id, search, offset, limit)

    @auth_required("CONFIG_ATTRIBUTE_CREATE")
    def post(self, attribute_id: int) -> tuple[dict, HTTPStatus] | None:
        """Create an attribute enum.

        Args:
            attribute_id (int): The attribute ID
        Returns:
            (dict, HTTPStatus): The result of the create
        """
        locked = _attribute_locked(attribute_id)
        if locked:
            return locked
        try:
            attribute.AttributeEnum.add(attribute_id, request.json)
        except Exception as ex:
            msg = "Could not create attribute enum"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class AttributeEnumResource(Resource):
    """Attribute enum API endpoint."""

    @auth_required("CONFIG_ATTRIBUTE_UPDATE")
    def put(self, attribute_id: int, enum_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update an attribute enum.

        Args:
            attribute_id (int): The attribute ID
            enum_id (int): The enum ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        locked = _attribute_locked(attribute_id)
        if locked:
            return locked
        try:
            # With the attribute: the lock above was judged on it, so the constant has to be its own.
            attribute.AttributeEnum.update(attribute_id, enum_id, request.json)
        except attribute.AttributeNotFoundError as ex:
            return {"error": str(ex)}, HTTPStatus.NOT_FOUND
        except Exception as ex:
            msg = "Could not update attribute enum"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_ATTRIBUTE_DELETE")
    def delete(self, attribute_id: int, enum_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete an attribute enum.

        Args:
            attribute_id (int): The attribute ID
            enum_id (int): The enum ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        locked = _attribute_locked(attribute_id)
        if locked:
            return locked
        try:
            # With the attribute: the lock above was judged on it, so the constant has to be its own.
            return attribute.AttributeEnum.delete(attribute_id, enum_id)
        except attribute.AttributeNotFoundError as ex:
            return {"error": str(ex)}, HTTPStatus.NOT_FOUND
        except Exception as ex:
            return _delete_failed("Could not delete attribute enum", ex)


class AttributeLanguagesResource(Resource):
    """The languages an attribute's constants are translated into."""

    @auth_required("CONFIG_ATTRIBUTE_ACCESS")
    def get(self, attribute_id: int) -> tuple[dict, HTTPStatus]:
        """Get the languages of the report types using the attribute, and their AI providers.

        Args:
            attribute_id (int): The attribute ID
        Returns:
            (dict, HTTPStatus): languages, source_language and ai_providers
        """
        return attribute.Attribute.content_languages(attribute_id), HTTPStatus.OK


# One request translates at most this many constants; the GUI asks again for the rest.
CONSTANTS_PER_TRANSLATION = 100


class AttributeEnumsTranslateResource(Resource):
    """Translate an attribute's constants into a language with AI."""

    @auth_required("CONFIG_ATTRIBUTE_UPDATE")
    def post(self, attribute_id: int) -> tuple[dict, HTTPStatus]:
        """Translate the constants that have no translation into ``language`` yet.

        The body holds ``language``, ``ai_provider_id`` and optionally ``source_language``.
        Constants are configuration, not report content, so no TLP limit applies.

        Args:
            attribute_id (int): The attribute ID
        Returns:
            (dict, HTTPStatus): translated, failed and remaining counts
        """
        body = request.json or {}
        record = db.session.get(attribute.Attribute, attribute_id)
        if record is None:
            return {"error": "Attribute not found"}, HTTPStatus.NOT_FOUND
        if record.type is None or record.type.name not in content_language.CONSTANT_TYPES:
            return {"error": "Only radio, enumeration and multiple choice constants are translated"}, HTTPStatus.BAD_REQUEST
        try:
            target = content_language.clean_language(body.get("language"))
            source = content_language.clean_language(body.get("source_language"))
        except ValueError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        if target is None:
            return {"error": "language is required"}, HTTPStatus.BAD_REQUEST
        provider = ai_provider.AiProvider.find(body.get("ai_provider_id")) if body.get("ai_provider_id") else None
        if provider is None:
            return {"error": "Choose an AI provider for translation"}, HTTPStatus.BAD_REQUEST

        missing = [
            enum for enum in attribute.AttributeEnum.for_attribute(attribute_id) if not (enum.translations or {}).get(target, {}).get("value")
        ]
        batch = missing[:CONSTANTS_PER_TRANSLATION]
        texts = {f"{enum.id}.value": enum.value for enum in batch if enum.value}
        texts.update({f"{enum.id}.description": enum.description for enum in batch if enum.description})
        # The constants are shared by the report types using the attribute: their glossaries apply.
        glossary = GlossaryEntry.for_report_types(attribute.Attribute.content_languages(attribute_id)["report_item_type_ids"])
        try:
            translations, failed = llm_manager.translate_texts(provider, texts, source, target, glossary=glossary)
        except llm_manager.LlmError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST

        translated = 0
        for enum in batch:
            value = translations.get(f"{enum.id}.value")
            if not value:
                continue
            variants = dict(enum.translations or {})
            variants[target] = {"value": value, "description": translations.get(f"{enum.id}.description", "")}
            enum.translations = content_language.clean_enum_translations(variants)
            translated += 1
        db.session.commit()
        failed_constants = {key.split(".")[0] for key in failed}
        return {
            "translated": translated,
            "failed": len(failed_constants),
            "remaining": len(missing) - len(batch),
        }, HTTPStatus.OK


class AiProvidersResource(Resource):
    """AI models API endpoint."""

    @auth_required("CONFIG_AI_ACCESS")
    def get(self) -> dict:
        """Get all local AI models.

        Returns:
            (dict): The AI models
        """
        search = request.args.get("search")
        return ai_provider.AiProvider.get_all_json(search)

    @auth_required("CONFIG_AI_CREATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Create an local AI model.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            user = auth_manager.get_user_from_jwt()
            record = ai_provider.AiProvider.add_new(request.json, user.name)
            # The key is write-only here as in the list: never sent back, even to who saved it.
            schema = AiProviderPresentationSchema()
            return schema.dump(record), HTTPStatus.OK
        except ValueError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not create AI model"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


def _attribute_extraction_rule_rejection(data: dict | None, rule_id: int | None = None) -> tuple[dict, HTTPStatus] | None:
    """Explain why a rule cannot be saved, or return None when it can.

    Checked before touching the database, so the GUI gets a message it can show instead of the
    generic failure a schema or constraint error would turn into - and so a typo in a pattern
    surfaces here rather than silently inside a collector.

    Args:
        data (dict | None): The rule as posted.
        rule_id (int | None): The rule being updated, which may keep its own name.

    Returns:
        tuple[dict, HTTPStatus] | None: The error response, or None.
    """
    data = data or {}
    if errors := AttributeExtractionRuleSchema().validate(data):
        details = "; ".join(
            f"{field}: {' '.join(map(str, messages)) if isinstance(messages, list) else messages}" for field, messages in errors.items()
        )
        return {"error": f"Invalid attribute extraction rule: {details}"}, HTTPStatus.BAD_REQUEST
    rule_model = attribute_extraction_rule.AttributeExtractionRule
    if error := rule_model.validate_pattern(data.get("pattern"), int(data.get("capture_group") or 0)):
        # `pattern_error` is the bare engine message, so the GUI can place it in a translated sentence.
        return {"error": f"Invalid regular expression: {error}", "pattern_error": error}, HTTPStatus.BAD_REQUEST
    if rule_model.name_taken(data.get("name"), exclude_id=rule_id):
        return {"error": f"An attribute extraction rule named '{data.get('name')}' already exists"}, HTTPStatus.CONFLICT
    return None


class AttributeExtractionRulesResource(Resource):
    """Attribute extraction rules API endpoint."""

    @auth_required("CONFIG_ATTRIBUTE_EXTRACTION_ACCESS")
    def get(self) -> dict:
        """Get all attribute extraction rules.

        Returns:
            (dict): The rules
        """
        search = request.args.get("search")
        return attribute_extraction_rule.AttributeExtractionRule.get_all_json(search)

    @auth_required("CONFIG_ATTRIBUTE_EXTRACTION_CREATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Create an attribute extraction rule.

        Returns:
            (dict, HTTPStatus): The created rule, or the reason it was rejected
        """
        if rejection := _attribute_extraction_rule_rejection(request.json):
            return rejection
        try:
            user = auth_manager.get_user_from_jwt()
            record = attribute_extraction_rule.AttributeExtractionRule.add_new(request.json, user.name)
            return AttributeExtractionRuleSchema().dump(record), HTTPStatus.OK
        except Exception as ex:
            msg = "Could not create attribute extraction rule"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class AttributeExtractionRuleResource(Resource):
    """Attribute extraction rule API endpoint."""

    @auth_required("CONFIG_ATTRIBUTE_EXTRACTION_UPDATE")
    def put(self, rule_id: int) -> tuple[dict, HTTPStatus]:
        """Update an attribute extraction rule.

        Args:
            rule_id (int): The rule ID
        Returns:
            (dict, HTTPStatus): The updated rule, or the reason it was rejected
        """
        if attribute_extraction_rule.AttributeExtractionRule.find(rule_id) is None:
            return {"error": "Attribute extraction rule not found"}, HTTPStatus.NOT_FOUND
        if rejection := _attribute_extraction_rule_rejection(request.json, rule_id):
            return rejection
        try:
            user = auth_manager.get_user_from_jwt()
            record = attribute_extraction_rule.AttributeExtractionRule.update(rule_id, request.json, user.name)
            return AttributeExtractionRuleSchema().dump(record), HTTPStatus.OK
        except Exception as ex:
            msg = "Could not update attribute extraction rule"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_ATTRIBUTE_EXTRACTION_DELETE")
    def delete(self, rule_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete an attribute extraction rule.

        Args:
            rule_id (int): The rule ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        if attribute_extraction_rule.AttributeExtractionRule.find(rule_id) is None:
            return {"error": "Attribute extraction rule not found"}, HTTPStatus.NOT_FOUND
        try:
            attribute_extraction_rule.AttributeExtractionRule.delete(rule_id)
        except Exception as ex:
            return _delete_failed("Could not delete attribute extraction rule", ex)
        return None


class AiProviderResource(Resource):
    """AI model API endpoint."""

    @auth_required("CONFIG_AI_UPDATE")
    def put(self, ai_provider_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update an local AI model.

        Args:
            ai_provider_id (int): The AI model ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            user = auth_manager.get_user_from_jwt()
            record = ai_provider.AiProvider.update(ai_provider_id, request.json, user.name)
            # The key is write-only here as in the list: never sent back, even to who saved it.
            schema = AiProviderPresentationSchema()
            return schema.dump(record), HTTPStatus.OK
        except ValueError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update AI model"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_AI_DELETE")
    def delete(self, ai_provider_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete an local AI model.

        Args:
            ai_provider_id (int): The AI model ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return ai_provider.AiProvider.delete(ai_provider_id)
        except Exception as ex:
            return _delete_failed("Could not delete AI model", ex)


def _default_role_ids(data: object) -> list:
    """The ids of the default roles a login method record in a request names."""
    roles = data.get("default_roles") if isinstance(data, dict) else None
    return [role.get("id") if isinstance(role, dict) else role for role in roles] if isinstance(roles, list) else []


class AuthProvidersResource(Resource):
    """Authentication providers API endpoint."""

    @auth_required("CONFIG_AUTH_PROVIDER_ACCESS")
    def get(self) -> dict:
        """Get all authentication providers (secrets are never returned).

        Returns:
            (dict): The authentication providers
        """
        search = request.args.get("search")
        return auth_provider.AuthProvider.get_all_json(search)

    @auth_required("CONFIG_AUTH_PROVIDER_CREATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Create an authentication provider.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            user_object = auth_manager.get_user_from_jwt()
            # Every account it provisions gets its default roles.
            permission_ceiling.refuse_beyond(
                user_object,
                permission_ceiling.role_permissions(_default_role_ids(request.json)),
                "give new accounts these default roles",
            )
            record = auth_provider.AuthProvider.add_new(request.json, user_object.name)
            schema = AuthProviderSchema()
            return schema.dump(record), HTTPStatus.OK
        except Exception as ex:
            msg = f"Could not create authentication provider: {ex}"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class AuthProviderResource(Resource):
    """Authentication provider API endpoint."""

    @auth_required("CONFIG_AUTH_PROVIDER_UPDATE")
    def put(self, auth_provider_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update an authentication provider (an empty secret keeps the stored one).

        Args:
            auth_provider_id (int): The authentication provider ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            user_object = auth_manager.get_user_from_jwt()
            # Whoever controls how a login method trusts its users can sign in as any of them.
            permission_ceiling.refuse_beyond(
                user_object,
                permission_ceiling.linked_users_permissions(auth_provider.AuthProvider.find(auth_provider_id)),
                "change a login method that users with more permissions sign in with",
            )
            permission_ceiling.refuse_beyond(
                user_object,
                permission_ceiling.role_permissions(_default_role_ids(request.json)),
                "give new accounts these default roles",
            )
            record = auth_provider.AuthProvider.update(auth_provider_id, request.json, user_object.name)
            schema = AuthProviderSchema()
            return schema.dump(record), HTTPStatus.OK
        except Exception as ex:
            msg = f"Could not update authentication provider: {ex}"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_AUTH_PROVIDER_DELETE")
    def delete(self, auth_provider_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete an authentication provider (identity links are removed with it).

        Args:
            auth_provider_id (int): The authentication provider ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            permission_ceiling.refuse_beyond(
                auth_manager.get_user_from_jwt(),
                permission_ceiling.linked_users_permissions(auth_provider.AuthProvider.find(auth_provider_id)),
                "delete a login method that users with more permissions sign in with",
            )
            return auth_provider.AuthProvider.delete(auth_provider_id)
        except ValueError as ex:
            # A refusal with its reason (who signs in with it holds more than the actor): say it.
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            return _delete_failed("Could not delete authentication provider", ex)


def _read_idp_metadata_xml(data: dict) -> str:
    """Return the IdP metadata XML from the request payload, fetching it when a URL is given.

    Args:
        data (dict): The request payload with either "xml" or "url".

    Returns:
        str: The metadata XML document.

    Raises:
        ValueError: If neither is provided, the URL is not http(s), points at a
            non-public host, or the document is too large.
    """
    xml = data.get("xml")
    url = (data.get("url") or "").strip()
    if url:
        # Rejects http(s)-only and, crucially, non-public hosts: this endpoint
        # reflects the fetched document back, so an unguarded fetch is an SSRF.
        saml_url_guard.assert_public_url(url)
        # allow_redirects=False: assert_public_url only vets the typed URL, so a
        # followed redirect would reach an unchecked host (see assert_no_redirect).
        response = requests.get(url, timeout=SAML_METADATA_TIMEOUT, stream=True, allow_redirects=False)
        saml_url_guard.assert_no_redirect(response, "The metadata")
        response.raise_for_status()
        xml = response.raw.read(SAML_METADATA_MAX_BYTES + 1, decode_content=True).decode("utf-8", errors="replace")
        if len(xml.encode()) > SAML_METADATA_MAX_BYTES:
            msg = "The metadata document is too large"
            raise ValueError(msg)
    if not xml:
        msg = "Provide the metadata URL or the metadata XML"
        raise ValueError(msg)
    return xml


class SamlMetadataImportResource(Resource):
    """Read the SAML provider settings out of an identity provider's metadata."""

    @auth_required("CONFIG_AUTH_PROVIDER_CREATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Extract entityID, SSO URL and signing certificate(s) from IdP metadata.

        Accepts the metadata document itself ("xml") or a URL to fetch it from
        ("url"). Nothing is stored - the values are handed back for the admin to
        review and save.

        Returns:
            (dict, HTTPStatus): The extracted provider settings, or an error.
        """
        try:
            xml = _read_idp_metadata_xml(request.json or {})
            settings = saml_metadata.parse_idp_metadata(xml)
            # fail here rather than at the first login if the certificates are unusable
            settings["certificate_count"] = len(saml_authenticator.load_idp_certificates(settings["idp_certificate"]))
        except ValueError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = f"The metadata could not be read: {ex}"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        else:
            return settings, HTTPStatus.OK


class SamlKeypairResource(Resource):
    """Generate the service provider keypair an identity provider encrypts assertions to."""

    @auth_required("CONFIG_AUTH_PROVIDER_CREATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Generate an SP keypair.

        Nothing is stored: the private key and certificate are handed back for the
        admin to review and save with the provider. The certificate is the value a
        federation's "encryption certificate" field wants.

        Returns:
            (dict, HTTPStatus): The generated private_key and certificate (PEM).
        """
        entity_id = (request.json or {}).get("sp_entity_id") or "taranis-ng"
        return saml_authenticator.generate_sp_keypair(entity_id), HTTPStatus.OK


class SamlFederationVerifyResource(Resource):
    """Fetch and signature-verify a SAML federation's metadata for the admin preview."""

    @auth_required("CONFIG_AUTH_PROVIDER_CREATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Verify federation metadata and report the resolvable identity providers.

        Accepts ``federation_metadata_url`` and ``federation_metadata_cert``.
        Nothing is stored: the metadata is fetched, its signature verified against
        the given trust anchor, and the number of usable identity providers (plus
        the document's validUntil) handed back so the admin can confirm the URL and
        anchor before saving.

        Returns:
            (dict, HTTPStatus): ``entity_count`` and ``valid_until``, or an error.
        """
        data = request.json or {}
        try:
            result = saml_federation.verify_metadata(
                data.get("federation_metadata_url", ""),
                data.get("federation_metadata_cert", ""),
            )
        except ValueError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = f"The federation metadata could not be verified: {ex}"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        else:
            return result, HTTPStatus.OK


class OAuthVerifyResource(Resource):
    """Test an OIDC / OAuth 2.0 configuration against the identity provider."""

    @auth_required("CONFIG_AUTH_PROVIDER_CREATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Resolve the provider's endpoints and check whether it accepts our client credentials.

        Accepts ``kind``, ``config``, an optional plaintext ``secret`` and the
        ``redirect_uri`` to be registered. Nothing is stored and no state is
        created at the identity provider: the discovery document and signing keys
        are fetched, and the token endpoint is asked to reject a throwaway
        authorization code, which answers whether the client ID and secret are
        accepted. When the secret is blank and ``id`` names a saved provider, the
        stored secret is tested - the same "an empty secret keeps the stored one"
        rule the update endpoint follows.

        Returns:
            (dict, HTTPStatus): The resolved endpoints and the client credential verdict,
                or an error.
        """
        data = request.json or {}
        try:
            secret = data.get("secret") or None
            if not secret and data.get("id"):
                stored = auth_provider.AuthProvider.find(data["id"])
                if stored and stored.secret:
                    # Only for the identity provider it was saved for: the test sends it to the
                    # token endpoint of the configuration it is given.
                    if stored.kind != data.get("kind"):
                        refuse_moved_secret(["kind"], "client secret")
                    submitted = auth_provider.secret_destination(stored.kind, data.get("config"))
                    refuse_moved_secret(
                        changed_destination(
                            submitted,
                            auth_provider.secret_destination(stored.kind, stored.config),
                            auth_provider.SECRET_DESTINATION_KEYS,
                        ),
                        "client secret",
                    )
                secret = stored.get_secret_plaintext() if stored else None
                if stored and stored.secret and secret is None:
                    msg = (
                        "The stored client secret could not be decrypted - was the secrets encryption key changed? "
                        "Enter the client secret again to test it."
                    )
                    raise ValueError(msg)  # noqa: TRY301 - reported to the admin like every other configuration problem
            result = oauth2_authenticator.verify_configuration(
                data.get("kind", ""),
                data.get("config") or {},
                secret,
                data.get("redirect_uri"),
                data.get("name") or "this login method",
            )
        except ValueError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = f"The login method could not be tested: {ex}"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        else:
            return result, HTTPStatus.OK


class SecuritySettingsResource(Resource):
    """Site-wide security settings API endpoint (WebAuthn relying party)."""

    @auth_required("CONFIG_AUTH_PROVIDER_ACCESS")
    def get(self) -> tuple[dict, HTTPStatus]:
        """Get the security settings.

        Returns:
            (dict): The security settings
        """
        return security_settings.SecuritySettings.get_json(), HTTPStatus.OK

    @auth_required("CONFIG_AUTH_PROVIDER_UPDATE")
    def put(self) -> tuple[dict, HTTPStatus]:
        """Update the security settings.

        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            user_object = auth_manager.get_user_from_jwt()
            record = security_settings.SecuritySettings.update(request.json, user_object.name)
            return SecuritySettingsSchema().dump(record), HTTPStatus.OK
        except Exception as ex:
            msg = f"Could not update security settings: {ex}"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class DataProviderResource(Resource):
    """Data provider API endpoint."""

    @auth_required("CONFIG_DATA_PROVIDER_UPDATE")
    def put(self, data_provider_id: int) -> tuple[dict, HTTPStatus]:
        """Update a data provider.

        Args:
            data_provider_id (int): The data provider ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            user = auth_manager.get_user_from_jwt()
            record = data_provider.DataProvider.update(data_provider_id, request.json, user.name)
            # The key is write-only here as in the list: never sent back, even to who saved it.
            schema = DataProviderPresentationSchema()
            return schema.dump(record), HTTPStatus.OK
        except StoredSecretError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update data provider"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_DATA_PROVIDER_DELETE")
    def delete(self, data_provider_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a data provider.

        Args:
            data_provider_id (int): The data provider ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return data_provider.DataProvider.delete(data_provider_id)
        except Exception as ex:
            return _delete_failed("Could not delete data provider", ex)


class DataProvidersResource(Resource):
    """Data provider API endpoint."""

    @auth_required("CONFIG_DATA_PROVIDER_ACCESS")
    def get(self) -> dict:
        """Get all data providers.

        Returns:
            (dict): The data providers
        """
        search = request.args.get("search")
        return data_provider.DataProvider.get_all_json(search)

    @auth_required("CONFIG_DATA_PROVIDER_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create a data provider.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            user = auth_manager.get_user_from_jwt()
            record = data_provider.DataProvider.add_new(request.json, user.name)
            # The key is write-only here as in the list: never sent back, even to who saved it.
            schema = DataProviderPresentationSchema()
            return schema.dump(record), HTTPStatus.OK
        except Exception as ex:
            msg = "Could not create data provider"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class ReportItemTypesConfigResource(Resource):
    """Report item types API endpoint."""

    @auth_required("CONFIG_REPORT_TYPE_ACCESS")
    def get(self) -> dict:
        """Get all report item types.

        Returns:
            (dict): The report item types
        """
        search = request.args.get("search")
        return report_item_type.ReportItemType.get_all_json(search, auth_manager.get_user_from_jwt(), acl_check=False)

    @auth_required("CONFIG_REPORT_TYPE_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create a report item type.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            report_item_type.ReportItemType.add_report_item_type(request.json)
        except ValueError as ex:
            # A language code or label translation that is not valid.
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not create report type"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class ReportTypesExportResource(Resource):
    """Report types export API endpoint."""

    @auth_required("CONFIG_REPORT_TYPE_ACCESS")
    def post(self) -> Response | tuple[dict, HTTPStatus]:
        """Export report type definitions.

        Returns:
            The export document as an attachment, or the error of the export.
        """
        try:
            payload = request.json or {}
            selection = payload.get("selection")
            data = report_types_manager.export_report_types(get_user_from_jwt(), selection)
            return send_file(io.BytesIO(data), download_name="report_types_export.json", mimetype="application/json", as_attachment=True)
        except Exception as ex:
            msg = "Could not export report types"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class ReportTypesImportResource(Resource):
    """Report types import API endpoint."""

    @auth_required("CONFIG_REPORT_TYPE_CREATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Import report type definitions from an export document.

        Returns:
            (dict, HTTPStatus): What was created and what was skipped, or the error of the import.
        """
        file = request.files.get("file")
        if file is None:
            return {"error": "No import file was uploaded"}, HTTPStatus.BAD_REQUEST
        try:
            result = report_types_manager.import_report_types(file, get_user_from_jwt())
            return result.to_dict(), HTTPStatus.OK
        except ValueError as ex:
            # The file itself is the problem - not JSON, an unknown format version, or malformed.
            # The admin can still act on that, so say what is wrong rather than a generic failure.
            msg = str(ex)
            log_manager.store_data_error_activity(get_user_from_jwt(), msg)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not import report types"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class ReportItemTypeResource(Resource):
    """Report item type API endpoint."""

    @auth_required("CONFIG_REPORT_TYPE_UPDATE")
    def put(self, type_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update a report item type.

        Args:
            type_id (int): The report item type ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            report_item_type.ReportItemType.update(type_id, request.json)
        except report_item_type.ReportTypeLockedError as ex:
            return {"error": str(ex)}, HTTPStatus.CONFLICT
        except report_item_type.ReportTypeFieldInUseError as ex:
            # Removing these fields would destroy report content, so name them rather than
            # failing the whole edit with a generic message.
            detail = ", ".join(f"{title} ({count})" for title, count in sorted(ex.fields_in_use.items()))
            msg = f"Fields still used by report items: {detail}"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg)
            return {"error": msg, "fields_in_use": ex.fields_in_use}, HTTPStatus.CONFLICT
        except ValueError as ex:
            # A language code or label translation that is not valid.
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update report type"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_REPORT_TYPE_DELETE")
    def delete(self, type_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a report item type.

        Args:
            type_id (int): The report item type ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return report_item_type.ReportItemType.delete_report_item_type(type_id)
        except report_item_type.ReportTypeLockedError as ex:
            return {"error": str(ex)}, HTTPStatus.CONFLICT
        except report_item_type.ReportTypeInUseError as ex:
            plural = "" if ex.report_item_count == 1 else "s"
            msg = f"Report type is used by {ex.report_item_count} report item{plural}"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg)
            return {"error": msg, "report_item_count": ex.report_item_count}, HTTPStatus.CONFLICT
        except Exception as ex:
            return _delete_failed("Could not delete report type", ex)


class ReportItemTypeEnabledResource(Resource):
    """Switching one report type on or off, from the list."""

    @auth_required("CONFIG_REPORT_TYPE_UPDATE")
    def put(self, type_id: int) -> tuple[dict, HTTPStatus]:
        """Switch a report type on or off; a shipped one (the CVD Report) too.

        A dedicated endpoint rather than the full update: that one rewrites the fields from its
        payload and refuses a shipped type, while a switch must change nothing else.

        Args:
            type_id (int): The report item type ID
        Returns:
            (dict, HTTPStatus): Empty on success, NOT_FOUND, or BAD_REQUEST for a body that says neither.
        """
        enabled = _switch_state()
        if enabled is None:
            return _not_a_switch()
        try:
            if not report_item_type.ReportItemType.set_enabled(type_id, enabled=enabled):
                return {"error": "Report type not found"}, HTTPStatus.NOT_FOUND
        except Exception as ex:
            msg = "Could not switch the report type on or off"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        return {}, HTTPStatus.OK


class ReportItemTypeLabelsTranslateResource(Resource):
    """Translate the labels of a report type being edited, with AI."""

    @auth_required(["CONFIG_REPORT_TYPE_CREATE", "CONFIG_REPORT_TYPE_UPDATE"])
    def post(self) -> tuple[dict, HTTPStatus]:
        """Translate label texts and return them; nothing is stored until the type is saved.

        The body holds ``texts`` (key -> label), ``target_language``, ``source_language`` (may be
        empty), ``ai_provider_id`` and, for a saved type, ``report_item_type_id``, whose glossary
        applies on top of the instance's. Labels are configuration, not report content, so no TLP
        limit applies.

        Returns:
            (dict, HTTPStatus): ``translations`` (key -> text) and ``failed`` (key -> reason).
        """
        body = request.json or {}
        texts = body.get("texts")
        if not isinstance(texts, dict) or not all(isinstance(key, str) and isinstance(text, str) for key, text in texts.items()):
            return {"error": "texts must map keys to labels"}, HTTPStatus.BAD_REQUEST
        try:
            target = content_language.clean_language(body.get("target_language"))
            source = content_language.clean_language(body.get("source_language"))
        except ValueError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        if target is None:
            return {"error": "target_language is required"}, HTTPStatus.BAD_REQUEST
        provider = ai_provider.AiProvider.find(body.get("ai_provider_id")) if body.get("ai_provider_id") else None
        if provider is None:
            return {"error": "Choose an AI provider for translation"}, HTTPStatus.BAD_REQUEST

        type_id = body.get("report_item_type_id")
        glossary = GlossaryEntry.for_report_types([type_id] if isinstance(type_id, int) else [])
        try:
            labels = {key: text for key, text in texts.items() if text.strip()}
            translations, failed = llm_manager.translate_texts(provider, labels, source, target, glossary=glossary)
        except llm_manager.LlmError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        return {"translations": translations, "failed": failed}, HTTPStatus.OK


class ProductFormatsResource(Resource):
    """Product formats API endpoint."""

    @auth_required("CONFIG_PRODUCT_FORMAT_ACCESS")
    def get(self) -> dict:
        """Get all product formats.

        Returns:
            (dict): The product formats
        """
        search = request.args.get("search")
        return hide_secret_parameters(product_format.ProductFormat.get_all_json(search))

    @auth_required("CONFIG_PRODUCT_FORMAT_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create a product format.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            product_format.ProductFormat.add_new(request.json)
        except ValueError as ex:
            # A language code or template override that is not valid.
            db.session.rollback()
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not create product format"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class ProductFormatResource(Resource):
    """Product format API endpoint."""

    @auth_required("CONFIG_PRODUCT_FORMAT_UPDATE")
    def put(self, format_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update a product format.

        Args:
            format_id (int): The product format ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            product_format.ProductFormat.update(format_id, request.json)
        except ValueError as ex:
            # A language code or template override that is not valid; nothing is stored.
            db.session.rollback()
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update product format"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_PRODUCT_FORMAT_DELETE")
    def delete(self, format_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a product format.

        Args:
            format_id (int): The product format ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return product_format.ProductFormat.delete(format_id)
        except Exception as ex:
            return _delete_failed("Could not delete product format", ex)


def _notify_public_web_nodes() -> None:
    """Best-effort: push a cache reset to every public-web node (see _notify_public_web_node)."""
    try:
        from managers import public_web_manager  # noqa: PLC0415 (avoid import cycle at load)

        if public_web_manager.public_web_enabled():
            public_web_manager.notify_nodes(public_web_node.PublicWebNode.get_all())
    except Exception as ex:
        log_manager.store_data_error_activity(get_user_from_jwt(), "Could not notify public-web nodes", ex)


class ProductPresetsResource(Resource):
    """Product presets API endpoint: what products are published as."""

    @auth_required("CONFIG_PRODUCT_PRESET_ACCESS")
    def get(self) -> dict:
        """Get all product presets.

        Returns:
            (dict): The product presets
        """
        search = request.args.get("search")
        return product_preset.ProductPreset.get_all_json(search, get_user_from_jwt(), acl_check=False)

    @auth_required("CONFIG_PRODUCT_PRESET_CREATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Create a product preset.

        Returns:
            (dict, HTTPStatus): The id of the created product preset
        """
        try:
            created = product_preset.ProductPreset.add(request.json or {}, get_user_from_jwt().name)
        except product_preset.ProductPresetValidationError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not create product preset"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        _notify_public_web_nodes()
        return {"id": created.id}, HTTPStatus.OK


class ProductPresetResource(Resource):
    """Product preset API endpoint."""

    @auth_required("CONFIG_PRODUCT_PRESET_UPDATE")
    def put(self, product_preset_id: int) -> tuple[dict, HTTPStatus]:
        """Update a product preset.

        Args:
            product_preset_id (int): The product preset ID
        Returns:
            (dict, HTTPStatus): The id of the updated product preset
        """
        try:
            updated = product_preset.ProductPreset.update(product_preset_id, request.json or {}, get_user_from_jwt().name)
        except product_preset.ProductPresetLockedError as ex:
            return {"error": str(ex)}, HTTPStatus.CONFLICT
        except product_preset.ProductPresetValidationError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update product preset"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        if updated is None:
            return {"error": "Product preset not found"}, HTTPStatus.NOT_FOUND
        _notify_public_web_nodes()
        return {"id": updated.id}, HTTPStatus.OK

    @auth_required("CONFIG_PRODUCT_PRESET_DELETE")
    def delete(self, product_preset_id: int) -> tuple[dict, int]:
        """Delete a product preset; one that products use answers 409.

        Args:
            product_preset_id (int): The product preset ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            result = product_preset.ProductPreset.delete(product_preset_id)
        except product_preset.ProductPresetLockedError as ex:
            return {"error": str(ex)}, HTTPStatus.CONFLICT
        except Exception as ex:
            db.session.rollback()
            return _delete_failed("Could not delete product preset", ex)
        _notify_public_web_nodes()
        return result


class ProductPresetEnabledResource(Resource):
    """Switching one product preset on or off, from the list."""

    @auth_required("CONFIG_PRODUCT_PRESET_UPDATE")
    def put(self, product_preset_id: int) -> tuple[dict, HTTPStatus]:
        """Switch a product preset on or off; a shipped one (GCVE Advisory, CVE Record) too.

        A dedicated endpoint rather than the full update: that one rewrites the deliveries and
        webs from its payload and refuses a shipped preset, while a switch must change nothing else.

        Args:
            product_preset_id (int): The product preset ID
        Returns:
            (dict, HTTPStatus): Empty on success, NOT_FOUND, or BAD_REQUEST for a body that says neither.
        """
        enabled = _switch_state()
        if enabled is None:
            return _not_a_switch()
        try:
            if product_preset.ProductPreset.set_enabled(product_preset_id, get_user_from_jwt().name, enabled=enabled) is None:
                return {"error": "Product preset not found"}, HTTPStatus.NOT_FOUND
        except Exception as ex:
            msg = "Could not switch the product preset on or off"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        return {}, HTTPStatus.OK


class ProductPresetOptionsResource(Resource):
    """What a product preset can be made of, for the product preset dialog.

    Behind the product preset permission rather than the product format, publishing channel and
    public-web ones, so an admin of product presets needs nothing more to fill the form.
    """

    @auth_required("CONFIG_PRODUCT_PRESET_ACCESS")
    def get(self) -> dict:
        """Get the formats, channels and public webs.

        Returns:
            (dict): ``{"formats": [...], "channels": [...], "public_webs": [...]}``
        """
        formats = [{"id": item.id, "title": item.title} for item in product_format.ProductFormat.get_all()]
        channels = [
            {"id": item.id, "name": item.name, "publisher_type": item.publisher.type if item.publisher else None}
            for item in publishing_channel.PublishingChannel.get_all()
        ]
        webs = public_web.PublicWeb.query.order_by(db.asc(public_web.PublicWeb.name)).all()
        public_webs = [{"id": web.id, "name": web.name or str(web.id)} for web in webs]
        return {"formats": formats, "channels": channels, "public_webs": public_webs}


class PermissionsResource(Resource):
    """Permissions API endpoint."""

    @auth_required("CONFIG_ACCESS")
    def get(self) -> dict:
        """Get all permissions.

        Returns:
            (dict): The permissions
        """
        search = request.args.get("search")
        return Permission.get_all_json(search)


class ExternalPermissionsResource(Resource):
    """External permissions API endpoint."""

    @auth_required("MY_ASSETS_CONFIG")
    def get(self) -> dict:
        """Get all external permissions.

        Returns:
            (dict): The external permissions
        """
        permissions = auth_manager.get_external_permissions()
        permissions_schema = PermissionSchema(many=True)
        return {"total_count": len(permissions), "items": permissions_schema.dump(permissions)}


class RolesResource(Resource):
    """Roles API endpoint."""

    @auth_required("CONFIG_ROLE_ACCESS")
    def get(self) -> dict:
        """Get all roles.

        Returns:
            (dict): The roles
        """
        search = request.args.get("search")
        return role.Role.get_all_json(search)

    @auth_required("CONFIG_ROLE_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create a role.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            permission_ceiling.refuse_beyond(
                get_user_from_jwt(),
                permission_ceiling.requested_role_permissions(request.json),
                "create a role with these permissions",
            )
            role.Role.add_new(request.json)
        except ValueError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not create role"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class RoleResource(Resource):
    """Role API endpoint."""

    @auth_required("CONFIG_ROLE_UPDATE")
    def put(self, role_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update a role.

        Args:
            role_id (int): The role ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            actor = get_user_from_jwt()
            stored = role.Role.find(role_id)
            after = permission_ceiling.requested_role_permissions(request.json)
            permission_ceiling.refuse_beyond(actor, stored.get_permissions() if stored else set(), "change this role")
            permission_ceiling.refuse_beyond(actor, after, "give this role these permissions")
            permission_ceiling.refuse_losing_the_last_user_administrator(role_id=stored.id if stored else None, role_permissions_after=after)
            role.Role.update(role_id, request.json)
        except ValueError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update role"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_ROLE_DELETE")
    def delete(self, role_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a role.

        Args:
            role_id (int): The role ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            stored = role.Role.find(role_id)
            if stored is not None:
                permission_ceiling.refuse_beyond(get_user_from_jwt(), stored.get_permissions(), "delete this role")
                permission_ceiling.refuse_losing_the_last_user_administrator(role_id=stored.id)
            return role.Role.delete(role_id)
        except ValueError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            return _delete_failed("Could not delete role", ex)


class ACLEntriesResource(Resource):
    """ACL entries API endpoint."""

    @auth_required("CONFIG_ACL_ACCESS")
    def get(self) -> dict:
        """Get all ACL entries.

        Returns:
            (dict): The ACL entries
        """
        search = request.args.get("search")
        return acl_entry.ACLEntry.get_all_json(search)

    @auth_required("CONFIG_ACL_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create an ACL entry.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            acl_entry.ACLEntry.add_new(request.json)
        except Exception as ex:
            msg = "Could not create acl entry"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class ACLEntryResource(Resource):
    """ACL entry API endpoint."""

    @auth_required("CONFIG_ACL_UPDATE")
    def put(self, acl_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update an ACL entry.

        Args:
            acl_id (int): The ACL entry ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            acl_entry.ACLEntry.update(acl_id, request.json)
        except Exception as ex:
            msg = "Could not update acl entry"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_ACL_DELETE")
    def delete(self, acl_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete an ACL entry.

        Args:
            acl_id (int): The ACL entry ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return acl_entry.ACLEntry.delete(acl_id)
        except Exception as ex:
            return _delete_failed("Could not delete acl entry", ex)


class OrganizationsResource(Resource):
    """Organizations API endpoint."""

    @auth_required("CONFIG_ORGANIZATION_ACCESS")
    def get(self) -> dict:
        """Get all organizations.

        Returns:
            (dict): The organizations
        """
        search = request.args.get("search")
        return organization.Organization.get_all_json(search)

    @auth_required("CONFIG_ORGANIZATION_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create an organization.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            organization.Organization.add_new(request.json)
        except Exception as ex:
            msg = "Could not create organization"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class OrganizationResource(Resource):
    """Organization API endpoint."""

    @auth_required("CONFIG_ORGANIZATION_UPDATE")
    def put(self, organization_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update an organization.

        Args:
            organization_id (int): The organization ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            organization.Organization.update(organization_id, request.json)
        except Exception as ex:
            msg = "Could not update organization"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_ORGANIZATION_DELETE")
    def delete(self, organization_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete an organization.

        Args:
            organization_id (int): The organization ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        # Its GCVE and CVE publications need it: CVD Reports, allocated identifiers, a web.
        refused = organization_gna.organization_delete_refused(organization_id)
        if refused is not None:
            return {"error": f"The organization cannot be deleted: {refused}"}, HTTPStatus.CONFLICT
        try:
            return organization.Organization.delete(organization_id)
        except Exception as ex:
            return _delete_failed("Could not delete organization", ex)


class UsersResource(Resource):
    """Users API endpoint."""

    @auth_required("CONFIG_USER_ACCESS")
    def get(self) -> dict:
        """Get all users.

        Returns:
            (dict): The users
        """
        search = request.args.get("search")
        return user.User.get_all_json(search)

    @auth_required("CONFIG_USER_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create a user.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            permission_ceiling.refuse_beyond(
                get_user_from_jwt(),
                permission_ceiling.requested_user_permissions(request.json),
                "create a user with these permissions",
            )
            user.User.add_new(request.json)
        except ValueError as ex:
            # a rejected identity link, status change or permission: the message names what to fix
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        return None


def _own_session_renewed(target: user.User | None, credential_before: str | None) -> Response | tuple[dict, HTTPStatus] | None:
    """A fresh token when someone changed their own password or username.

    Such a change ends every session of the account (the token's credential no longer matches),
    the one making it included: it gets a new token back instead of being signed out.

    Args:
        target (User | None): The account that was edited.
        credential_before (str | None): Its session credential before the edit.

    Returns:
        Response | (dict, HTTPStatus) | None: The new token for the editor's own changed account,
            in the session cookie when the request came with it; None otherwise.
    """
    # An API key has no session to renew; it keeps working (it is not tied to the password).
    if auth_manager.uses_api_key():
        return None
    actor = get_user_from_jwt()
    if target is None or actor is None or actor.id != target.id or session_credential(target) == credential_before:
        return None
    # The same session goes on: it keeps its sign-in time, and so its maximum length, and its id,
    # so that logging out of it ends the new token too.
    claims = get_jwt()
    renewed = BaseAuthenticator.generate_jwt(
        target,
        record_login=False,
        auth_time=claims.get(AUTH_TIME_CLAIM),
        session_id=claims.get(SESSION_ID_CLAIM),
    )
    # The change is saved either way. A session too close to its maximum length gets no new
    # token: the save still answers as a success, and the next request signs the person out.
    return session_cookie.hand_over(renewed, as_cookie=session_cookie.in_use()) if renewed[1] == HTTPStatus.OK else None


def _notify_password_change(target: user.User | None, password_before: str | None) -> None:
    """Tell a user that an edit of their account changed or removed their password."""
    if target is None:
        return
    event = notification_manager.password_event(password_before, target.password)
    if event:
        notification_manager.notify_user(target, event, actor=get_user_from_jwt())


class UserResource(Resource):
    """User API endpoint."""

    @auth_required("CONFIG_USER_UPDATE")
    def put(self, user_id: int) -> Response | tuple[dict, HTTPStatus] | None:
        """Update a user.

        Args:
            user_id (int): The user ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        target = user.User.find_by_id(user_id)
        if target is None:
            return {"error": "User not found"}, HTTPStatus.NOT_FOUND
        password_before = target.password
        credential_before = session_credential(target)
        try:
            # Before and after: no taking over an account that holds more, and no handing out more.
            actor = get_user_from_jwt()
            after = permission_ceiling.requested_user_permissions(request.json)
            permission_ceiling.refuse_beyond(actor, permission_ceiling.permissions_of(target), "change this user")
            permission_ceiling.refuse_beyond(actor, after, "give this user these permissions")
            if target.status == "active":
                permission_ceiling.refuse_losing_the_last_user_administrator(user_id=target.id, user_permissions_after=after)
            user.User.update(user_id, request.json)
        except ValueError as ex:
            # a rejected identity link, status change or permission: the message names what to fix
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        _notify_password_change(target, password_before)
        return _own_session_renewed(target, credential_before)

    @auth_required("CONFIG_USER_DELETE")
    def delete(self, user_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a user.

        Args:
            user_id (int): The user ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        target = user.User.find_by_id(user_id)
        if target is None:
            return {"error": "User not found"}, HTTPStatus.NOT_FOUND
        try:
            permission_ceiling.refuse_beyond(get_user_from_jwt(), permission_ceiling.permissions_of(target), "delete this user")
            if target.status == "active":
                permission_ceiling.refuse_losing_the_last_user_administrator(user_id=target.id)
        except ValueError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        user.User.delete(user_id)
        return None


class UserStatusResource(Resource):
    """User account status API endpoint (approve / disable / re-enable)."""

    @auth_required("CONFIG_USER_UPDATE")
    def put(self, user_id: int) -> tuple[dict, HTTPStatus]:
        """Set a user's account status.

        Args:
            user_id (int): The user ID
        Returns:
            (dict, HTTPStatus): The result of the status change
        """
        try:
            permission_ceiling.refuse_beyond(
                get_user_from_jwt(),
                permission_ceiling.permissions_of(user.User.find_by_id(user_id)),
                "change the status of this user",
            )
            updated_user = user.User.set_status(user_id, (request.json or {}).get("status", ""))
            log_manager.store_user_activity(get_user_from_jwt(), "USER_STATUS", f"User {updated_user.username} set to {updated_user.status}")
            # Read before leaving the try: the activity log committed, so this may load the user again.
            body = {"status": updated_user.status}
        except Exception as ex:
            msg = f"Could not change user status: {ex}"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        else:
            return body, HTTPStatus.OK


class UserMfaResetResource(Resource):
    """Admin MFA reset API endpoint (recovery when a user loses their second factor)."""

    @auth_required("CONFIG_USER_UPDATE")
    def post(self, user_id: int) -> tuple[dict, HTTPStatus]:
        """Reset a user's MFA enrollments (TOTP and/or passkeys).

        Args:
            user_id (int): The user ID
        Returns:
            (dict, HTTPStatus): The result of the reset
        """
        try:
            data = request.json or {}
            reset_totp, reset_passkeys = data.get("reset_totp", True), data.get("reset_passkeys", True)
            # What the user actually loses, read before the reset; nothing lost, nothing to tell.
            target = user.User.find_by_id(user_id)
            # Resetting someone's second factor is the first step of taking their account over.
            permission_ceiling.refuse_beyond(get_user_from_jwt(), permission_ceiling.permissions_of(target), "reset the MFA of this user")
            factors = []
            if target and reset_totp and target.totp_secret:
                factors.append("totp")
            if target and reset_passkeys and target.webauthn_credentials:
                factors.append("passkeys")
            user.User.reset_mfa(user_id, reset_totp=reset_totp, reset_passkeys=reset_passkeys)
            admin = get_user_from_jwt()
            log_manager.store_user_activity(admin, "USER_MFA_RESET", f"MFA reset for user id {user_id}")
            if target and factors:
                notification_manager.notify_user(target, notification_manager.MFA_RESET, actor=admin, factors=factors)
        except Exception as ex:
            msg = "Could not reset user MFA"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        else:
            return {}, HTTPStatus.OK


def _api_key_error(ex: Exception, what: str) -> tuple[dict, HTTPStatus]:
    """Answer a rejected API key change: a broken rule says what to fix, anything else is logged."""
    db.session.rollback()
    if isinstance(ex, ValueError):
        return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
    if isinstance(ex, IntegrityError):
        return {"error": "The user already has an API key with this name"}, HTTPStatus.BAD_REQUEST
    msg = f"Could not {what} the API key"
    log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
    return {"error": msg}, HTTPStatus.BAD_REQUEST


def _refuse_key_of_a_stronger_owner(owner: user.User | None) -> None:
    """Refuse managing an API key of a user who holds permissions the caller does not.

    Raises:
        ValueError: When the owner holds a permission the caller lacks.
    """
    actor = get_user_from_jwt()
    if owner is not None and actor is not None and owner.id != actor.id:
        permission_ceiling.refuse_beyond(actor, permission_ceiling.permissions_of(owner), "manage API keys of this user")


class ApiKeysResource(Resource):
    """API keys of every user (Access Management).

    Key management never accepts an API key: a key cannot mint, widen or keep alive other keys.
    """

    @auth_required("CONFIG_API_KEY_ACCESS", allow_api_key=False)
    def get(self) -> tuple[dict, HTTPStatus]:
        """List API keys, optionally of one owner (``user_id``) and matching ``search``.

        Returns:
            (dict, HTTPStatus): The keys, the policy, the caller's address and the users (with their status).
        """
        user_id = request.args.get("user_id", type=int)
        keys = apikey.ApiKey.get_filtered(request.args.get("search"), user_id)
        # Every user, for the owner filter; the dialog offers only active ones as new owners.
        owners = user.User.query.order_by(user.User.username).all()
        return api_key_manager.list_payload(keys, owners=owners), HTTPStatus.OK

    @auth_required("CONFIG_API_KEY_CREATE", allow_api_key=False)
    def post(self) -> tuple[dict, HTTPStatus]:
        """Create an API key for a user.

        Returns:
            (dict, HTTPStatus): The new key and, this once, its plaintext under ``key``.
        """
        data = request.json or {}
        owner = user.User.find_by_id(data.get("user_id")) if isinstance(data.get("user_id"), int) else None
        if owner is None:
            return {"error": "Choose the user the API key acts as"}, HTTPStatus.BAD_REQUEST
        try:
            # The plaintext is shown to whoever creates it: a key for someone is acting as them.
            _refuse_key_of_a_stronger_owner(owner)
            item, plaintext = api_key_manager.create(owner, data, get_user_from_jwt())
        except Exception as ex:
            return _api_key_error(ex, "create")
        return {"item": item, "key": plaintext}, HTTPStatus.CREATED


class ApiKeyResource(Resource):
    """One API key of any user (Access Management)."""

    @auth_required("CONFIG_API_KEY_UPDATE", allow_api_key=False)
    def put(self, api_key_id: int) -> tuple[dict, HTTPStatus]:
        """Change an API key's name, description, enabled state, scope or allowed IPs.

        Args:
            api_key_id (int): The API key ID
        Returns:
            (dict, HTTPStatus): The changed key
        """
        record = apikey.ApiKey.find(api_key_id)
        if record is None:
            return {"error": "API key not found"}, HTTPStatus.NOT_FOUND
        try:
            _refuse_key_of_a_stronger_owner(record.user)
            return {"item": api_key_manager.update(record, request.json or {}, get_user_from_jwt())}, HTTPStatus.OK
        except Exception as ex:
            return _api_key_error(ex, "update")

    @auth_required("CONFIG_API_KEY_DELETE", allow_api_key=False)
    def delete(self, api_key_id: int) -> tuple[dict, HTTPStatus]:
        """Delete an API key.

        Args:
            api_key_id (int): The API key ID
        Returns:
            (dict, HTTPStatus): Empty on success
        """
        record = apikey.ApiKey.find(api_key_id)
        if record is None:
            return {"error": "API key not found"}, HTTPStatus.NOT_FOUND
        try:
            _refuse_key_of_a_stronger_owner(record.user)
        except ValueError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        try:
            api_key_manager.delete(record, get_user_from_jwt())
        except Exception as ex:
            db.session.rollback()
            return _delete_failed("Could not delete the API key", ex)
        return {}, HTTPStatus.OK


class ApiKeyPermissionsResource(Resource):
    """The permissions a key of one user can be limited to."""

    @auth_required("CONFIG_API_KEY_ACCESS", allow_api_key=False)
    def get(self) -> tuple[dict, HTTPStatus]:
        """List the permissions of the user given by ``user_id``.

        Returns:
            (dict, HTTPStatus): The permissions, by id
        """
        user_id = request.args.get("user_id", type=int)
        owner = user.User.find_by_id(user_id) if user_id is not None else None
        if owner is None:
            return {"error": "User not found"}, HTTPStatus.NOT_FOUND
        items = api_key_manager.permission_options(owner)
        return {"total_count": len(items), "items": items}, HTTPStatus.OK


class ExternalUsersResource(Resource):
    """External users API endpoint."""

    @auth_required("MY_ASSETS_CONFIG")
    def get(self) -> dict:
        """Get all external users.

        Returns:
            (dict): The external users
        """
        search = request.args.get("search")
        # ?members=1: everyone of the asker's organizations, for an asset group's allowed users
        members = request.args.get("members") in ("1", "true")
        return user.User.get_all_external_json(
            auth_manager.get_user_from_jwt(),
            search,
            auth_manager.get_external_permissions_ids(),
            members=members,
        )

    @auth_required("MY_ASSETS_CONFIG")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create an external user.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            permissions = auth_manager.get_external_permissions_ids()
            user.User.add_new_external(auth_manager.get_user_from_jwt(), permissions, request.json)
        except Exception as ex:
            msg = "Could not create external user"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class ExternalUserResource(Resource):
    """External user API endpoint."""

    @auth_required("MY_ASSETS_CONFIG")
    def put(self, user_id: int) -> Response | tuple[dict, HTTPStatus] | None:
        """Update an external user.

        Args:
            user_id (int): The user ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        target = user.User.find_by_id(user_id)
        password_before = target.password if target else None
        credential_before = session_credential(target) if target else None
        try:
            permissions = auth_manager.get_external_permissions_ids()
            user.User.update_external(auth_manager.get_user_from_jwt(), permissions, user_id, request.json)
        except ValueError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update external user"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        _notify_password_change(target, password_before)
        return _own_session_renewed(target, credential_before)

    @auth_required("MY_ASSETS_CONFIG")
    def delete(self, user_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete an external user.

        Args:
            user_id (int): The user ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return user.User.delete_external(auth_manager.get_user_from_jwt(), user_id, auth_manager.get_external_permissions_ids())
        except ValueError as ex:
            # A refusal with its reason (not an external user of the actor's organization): say it.
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            return _delete_failed("Could not delete external user", ex)


class SettingsResource(Resource):
    """Settings API endpoint."""

    @jwt_token_required
    def get(self) -> dict:
        """Get all global settings.

        Returns:
            (dict): The Settings
        """
        search = request.args.get("search")
        user = auth_manager.get_user_from_jwt()
        return setting.Setting.get_all_json(user, search)


class SettingResource(Resource):
    """Settings API endpoint."""

    @auth_required("CONFIG_SETTINGS_UPDATE")
    def put(self, setting_id: int) -> tuple[dict, HTTPStatus]:
        """Update a global setting.

        Parameters:
            setting_id (int): The setting ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            user = auth_manager.get_user_from_jwt()
            if not setting.Setting.update_value(setting_id, user.name, request.json):
                return {"error": "Setting not found"}, HTTPStatus.NOT_FOUND
            json = setting.Setting.get_all_json(user, "")
        except Exception as ex:
            msg = "Could not update global setting"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        else:
            return json, HTTPStatus.OK


class UserSettingResource(Resource):
    """Settings API endpoint."""

    @jwt_token_required
    def put(self, setting_id: int) -> tuple[dict, HTTPStatus]:
        """Update a user setting.

        Parameters:
            user_setting_id (int): The user setting ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        msg = "Could not update user setting"
        try:
            user = auth_manager.get_user_from_jwt()
            if not setting.SettingUser.update_value(setting_id, user.id, request.json):
                return {"error": msg}, HTTPStatus.BAD_REQUEST
            json = setting.Setting.get_all_json(user, "")
        except Exception as ex:
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        else:
            return json, HTTPStatus.OK


class WordListsResource(Resource):
    """Word lists API endpoint."""

    @auth_required("CONFIG_WORD_LIST_ACCESS")
    def get(self) -> dict:
        """Get all word lists.

        Returns:
            (dict): The word lists
        """
        search = request.args.get("search")
        return word_list.WordList.get_all_json(search, auth_manager.get_user_from_jwt(), acl_check=False)

    @auth_required("CONFIG_WORD_LIST_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create a word list.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            word_list.WordList.add_new(request.json)
        except Exception as ex:
            msg = "Could not create word list"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class WordListResource(Resource):
    """Word list API endpoint."""

    @auth_required("CONFIG_WORD_LIST_DELETE")
    def delete(self, word_list_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a word list.

        Args:
            word_list_id (int): The word list ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return word_list.WordList.delete(word_list_id)
        except Exception as ex:
            return _delete_failed("Could not delete word list", ex)

    @auth_required("CONFIG_WORD_LIST_UPDATE")
    def put(self, word_list_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update a word list.

        Args:
            word_list_id (int): The word list ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            word_list.WordList.update(word_list_id, request.json)
        except Exception as ex:
            msg = "Could not update word list"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class CollectorsNodesResource(Resource):
    """Collectors nodes API endpoint."""

    @auth_required("CONFIG_COLLECTORS_NODE_ACCESS")
    def get(self) -> dict:
        """Get all collectors nodes.

        Returns:
            (dict): The collectors nodes
        """
        search = request.args.get("search")
        return collectors_node.CollectorsNode.get_all_json(search)

    @auth_required("CONFIG_COLLECTORS_NODE_CREATE")
    def post(self) -> tuple[dict | str, int] | None:
        """Create a collectors node.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        reason = allowed_targets_problem((request.json or {}).get("allowed_private_targets"))
        if reason is not None:
            return {"error": f"Allowed internal targets: {reason}"}, HTTPStatus.BAD_REQUEST
        try:
            return "", collectors_manager.add_collectors_node(request.json)
        except Exception as ex:
            msg = "Could not create collectors node"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class CollectorsNodeResource(Resource):
    """Collectors node API endpoint."""

    @auth_required("CONFIG_COLLECTORS_NODE_UPDATE")
    def put(self, node_id: int) -> tuple[dict, int] | None:
        """Update a collectors node.

        Args:
            node_id (int): The collectors node ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        reason = allowed_targets_problem((request.json or {}).get("allowed_private_targets"))
        if reason is not None:
            return {"error": f"Allowed internal targets: {reason}"}, HTTPStatus.BAD_REQUEST
        try:
            status = collectors_manager.update_collectors_node(node_id, request.json)
        except StoredSecretError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update collectors node"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        return _node_refused(status)

    @auth_required("CONFIG_COLLECTORS_NODE_DELETE")
    def delete(self, node_id: int) -> tuple[dict, HTTPStatus]:
        """Delete a collectors node.

        Args:
            node_id (int): The collectors node ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return collectors_node.CollectorsNode.delete(node_id)
        except Exception as ex:
            return _delete_failed("Could not delete collectors node", ex)


class OSINTSourcesResource(Resource):
    """OSINT sources API endpoint."""

    @auth_required("CONFIG_OSINT_SOURCE_ACCESS")
    def get(self) -> dict:
        """Get all OSINT sources.

        Returns:
            (dict): The OSINT sources
        """
        search = request.args.get("search")
        return hide_secret_parameters(osint_source.OSINTSource.get_all_json(search))

    @auth_required("CONFIG_OSINT_SOURCE_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create an OSINT source.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            collectors_manager.add_osint_source(request.json)
        except Exception as ex:
            msg = "Could not create OSINT source"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class OSINTSourceResource(Resource):
    """OSINT source API endpoint."""

    @auth_required("CONFIG_OSINT_SOURCE_UPDATE")
    def put(self, source_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update an OSINT source.

        Args:
            source_id (int): The OSINT source ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            updated_osint_source, default_group = collectors_manager.update_osint_source(source_id, request.json)
            if default_group is not None:
                NewsItemAggregate.reassign_to_new_groups(updated_osint_source.id, default_group.id)
        except Exception as ex:
            msg = "Could not update OSINT source"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_OSINT_SOURCE_DELETE")
    def delete(self, source_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete an OSINT source.

        Args:
            source_id (int): The OSINT source ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            collectors_manager.delete_osint_source(source_id)
        except Exception as ex:
            return _delete_failed("Could not delete OSINT source", ex)


class OSINTSourceCollectResource(Resource):
    """Collecting one OSINT source on demand."""

    @auth_required("CONFIG_OSINT_SOURCE_UPDATE")
    def post(self, source_id: str) -> tuple[dict, int]:
        """Collect an OSINT source now.

        Returns as soon as the collector has taken the work, because a run can take minutes.

        Args:
            source_id (str): The OSINT source ID
        Returns:
            (dict, HTTPStatus): 202 when a run started, 409 when one was already in progress.
        """
        try:
            return collectors_manager.collect_osint_source(source_id)
        except Exception as ex:
            msg = "Could not collect OSINT source"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class OSINTSourceEnabledResource(Resource):
    """Switching one OSINT source on or off."""

    @auth_required("CONFIG_OSINT_SOURCE_UPDATE")
    def put(self, source_id: str) -> tuple[dict, HTTPStatus]:
        """Enable or disable an OSINT source.

        A dedicated endpoint rather than the full source update: that one reassigns groups and
        rewrites parameter values from its payload, which a switch must never do.

        Args:
            source_id (str): The OSINT source ID
        Returns:
            (dict, HTTPStatus): Empty on success, or BAD_REQUEST for a body that says neither on nor off.
        """
        enabled = _switch_state()
        if enabled is None:
            return _not_a_switch()
        try:
            return collectors_manager.set_osint_source_enabled(source_id, enabled=enabled)
        except Exception as ex:
            msg = "Could not change the OSINT source state"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class OSINTSourcesExportResource(Resource):
    """OSINT sources export API endpoint."""

    @auth_required("CONFIG_OSINT_SOURCE_ACCESS")
    def post(self) -> Response | tuple[dict, HTTPStatus]:
        """Export OSINT sources.

        Returns:
            (dict, HTTPStatus): The result of the export
        """
        try:
            data = collectors_manager.export_osint_sources(request.json)
            return send_file(io.BytesIO(data), download_name="osint_sources_export.json", mimetype="application/json", as_attachment=True)
        except Exception as ex:
            msg = "Could not export OSINT source"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class OSINTSourcesImportResource(Resource):
    """OSINT sources import API endpoint."""

    @auth_required("CONFIG_OSINT_SOURCE_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Import OSINT sources.

        Returns:
            (dict, HTTPStatus): The result of the import
        """
        try:
            file = request.files.get("file")
            if file:
                collectors_node_id = request.form["collectors_node_id"]
                collectors_manager.import_osint_sources(collectors_node_id, file)
        except Exception as ex:
            msg = "Could not import OSINT source"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class OSINTSourceGroupsResource(Resource):
    """OSINT source groups API endpoint."""

    @auth_required("CONFIG_OSINT_SOURCE_GROUP_ACCESS")
    def get(self) -> dict:
        """Get all OSINT source groups.

        Returns:
            (dict): The OSINT source groups
        """
        search = request.args.get("search")
        return hide_secret_parameters(osint_source.OSINTSourceGroup.get_all_json(search, auth_manager.get_user_from_jwt(), acl_check=False))

    @auth_required("CONFIG_OSINT_SOURCE_GROUP_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create an OSINT source group.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            osint_source.OSINTSourceGroup.add(request.json)
        except Exception as ex:
            msg = "Could not create OSINT source group"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class OSINTSourceGroupResource(Resource):
    """OSINT source group API endpoint."""

    @auth_required("CONFIG_OSINT_SOURCE_GROUP_UPDATE")
    def put(self, group_id: int) -> tuple[dict, HTTPStatus]:
        """Update an OSINT source group.

        Args:
            group_id (int): The OSINT source group ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            sources_in_default_group, message, code = osint_source.OSINTSourceGroup.update(group_id, request.json)
            if sources_in_default_group is not None:
                default_group = osint_source.OSINTSourceGroup.get_default()
                for source in sources_in_default_group:
                    NewsItemAggregate.reassign_to_new_groups(source.id, default_group.id)
        except Exception as ex:
            msg = "Could not update OSINT source group"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        else:
            return message, code

    @auth_required("CONFIG_OSINT_SOURCE_GROUP_DELETE")
    def delete(self, group_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete an OSINT source group.

        Args:
            group_id (int): The OSINT source group ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return osint_source.OSINTSourceGroup.delete(group_id)
        except Exception as ex:
            return _delete_failed("Could not delete OSINT source group", ex)


class RemoteAccessesResource(Resource):
    """Remote accesses API endpoint."""

    @auth_required("CONFIG_REMOTE_ACCESS_ACCESS")
    def get(self) -> dict:
        """Get all remote accesses.

        Returns:
            (dict): The remote accesses
        """
        search = request.args.get("search")
        return hide_secret_parameters(remote.RemoteAccess.get_all_json(search))

    @auth_required("CONFIG_REMOTE_ACCESS_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create a remote access.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            remote.RemoteAccess.add(request.json)
        except Exception as ex:
            msg = "Could not create remote access"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class RemoteAccessResource(Resource):
    """Remote access API endpoint."""

    @auth_required("CONFIG_REMOTE_ACCESS_UPDATE")
    def put(self, remote_access_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update a remote access.

        Args:
            remote_access_id (int): The remote access ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            # The GUI never receives the key: saved empty, it stays as stored.
            data = keep_stored_api_key(request.json, remote.RemoteAccess, remote_access_id)
            event_id, disconnect = remote.RemoteAccess.update(remote_access_id, data)
            if disconnect:
                sse_manager.remote_access_disconnect([event_id])
        except Exception as ex:
            msg = "Could not update remote access"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_REMOTE_ACCESS_DELETE")
    def delete(self, remote_access_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a remote access.

        Args:
            remote_access_id (int): The remote access ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return remote.RemoteAccess.delete(remote_access_id)
        except Exception as ex:
            return _delete_failed("Could not delete remote access", ex)


class PublicWebNodesResource(Resource):
    """Public-web nodes API endpoint."""

    @auth_required("CONFIG_PUBLIC_WEB_NODE_ACCESS")
    def get(self) -> dict:
        """Get all public-web nodes.

        Returns:
            (dict): The public-web nodes
        """
        search = request.args.get("search")
        return public_web_node.PublicWebNode.get_all_json(search)

    @auth_required("CONFIG_PUBLIC_WEB_NODE_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create a public-web node.

        The node is contacted before it is stored (as for the collector/publisher
        nodes), so a mistyped URL or API key is reported instead of being saved
        as a node that can never work.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            from managers import public_web_manager  # noqa: PLC0415 (avoid import cycle at load)

            data = request.json or {}
            api_url = (data.get("api_url") or "").strip()
            if api_url:
                problem = public_web_manager.verify_node(api_url, data.get("api_key") or "")
                if problem:
                    return {"error": problem}, HTTPStatus.BAD_REQUEST
            node = public_web_node.PublicWebNode.add(data)
            if node and api_url:
                # It just answered, so start it off green rather than leaving it
                # red until the next health ping.
                node.update_last_seen()
        except Exception as ex:
            msg = "Could not create public-web node"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class PublicWebNodeResource(Resource):
    """Public-web node API endpoint."""

    @auth_required("CONFIG_PUBLIC_WEB_NODE_UPDATE")
    def put(self, node_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update a public-web node.

        The node is re-contacted only when the connection details actually
        change: renaming a node whose container happens to be down must not be
        blocked, but pointing it at a new URL or key is verified like a create.

        Args:
            node_id (int): The public-web node ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            from managers import public_web_manager  # noqa: PLC0415 (avoid import cycle at load)

            data = request.json or {}
            node = db.session.get(public_web_node.PublicWebNode, node_id)
            if node is None:
                return {"error": "Public-web node not found"}, HTTPStatus.NOT_FOUND

            api_url = (data.get("api_url") or "").strip()
            # An empty api_key means "keep the stored one" (see PublicWebNode.update) - but only
            # for the URL it was stored for: verify_node sends it to whatever api_url says.
            if not data.get("api_key") and node.api_key:
                refuse_moved_secret(changed_destination({"api_url": api_url}, node, ("api_url",)))
            api_key = data.get("api_key") or node.api_key
            connection_changed = api_url != (node.api_url or "") or api_key != node.api_key
            if api_url and connection_changed:
                problem = public_web_manager.verify_node(api_url, api_key)
                if problem:
                    return {"error": problem}, HTTPStatus.BAD_REQUEST

            was_enabled = bool(node.enabled)
            public_web_node.PublicWebNode.update(node_id, data)
            if api_url and connection_changed:
                node.update_last_seen()
            if bool(node.enabled) != was_enabled:
                # Switched off, the node stops serving its webs now rather than when its
                # cache expires; switched on, it reads them again.
                public_web_manager.reset_node(node)
        except StoredSecretError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update public-web node"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_PUBLIC_WEB_NODE_DELETE")
    def delete(self, node_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a public-web node.

        Args:
            node_id (int): The public-web node ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return public_web_node.PublicWebNode.delete(node_id)
        except Exception as ex:
            return _delete_failed("Could not delete public-web node", ex)


def _notify_public_web_node(node_id: int) -> None:
    """Best-effort: push a cache reset to the node so a config change shows now.

    Never raises and never blocks the request — a down or unreachable node is
    skipped entirely, which just means the change appears after the node's cache
    TTL instead of immediately.
    """
    try:
        from managers import public_web_manager  # noqa: PLC0415 (avoid import cycle at load)

        node = db.session.get(public_web_node.PublicWebNode, node_id)
        if node:
            public_web_manager.notify_nodes([node])
    except Exception as ex:
        log_manager.store_data_error_activity(get_user_from_jwt(), "Could not notify public-web node", ex)


def _invalid_web_routing(data: dict) -> str | None:
    """Reject routing values Traefik could not serve.

    A web's hostname is what Traefik routes on (it becomes a ``Host()`` rule via
    the provider endpoint in :mod:`api.traefik`), so a malformed one would leave
    the web quietly unreachable. Empty stays allowed: a web without a hostname is
    simply not published yet. The per-web overrides are checked the same way the
    instance-wide settings are - a bad value interpolated into the provider
    payload would cost more than this web.

    Args:
        data (dict): The submitted web.

    Returns:
        (str | None): A message describing what is wrong, or None if it is fine.
    """
    from api.traefik import is_valid_hostname  # noqa: PLC0415 (avoid import cycle at load)
    from model.traefik_settings import _validated_resolver  # noqa: PLC0415 (avoid import cycle at load)

    hostname = (data.get("hostname") or "").strip()
    if hostname and not is_valid_hostname(hostname):
        return f"'{hostname}' is not a valid hostname"
    try:
        _validated_resolver(data.get("cert_resolver"))
    except ValueError as ex:
        return str(ex)
    hsts = (data.get("hsts") or "").strip()
    if hsts not in ("", "on", "off"):
        return f"'{hsts}' is not an HSTS setting; expected 'on', 'off' or empty to inherit"
    return None


class PublicWebsResource(Resource):
    """The webs (branded feeds) hosted by a public-web node."""

    @auth_required("CONFIG_PUBLIC_WEB_NODE_ACCESS")
    def get(self, node_id: int) -> dict:
        """Get all webs of a public-web node.

        Args:
            node_id (int): The public-web node ID
        Returns:
            (dict): The webs
        """
        search = request.args.get("search")
        return public_web.PublicWeb.get_all_json_for_node(node_id, search)

    @auth_required("CONFIG_PUBLIC_WEB_NODE_CREATE")
    def post(self, node_id: int) -> tuple[dict, HTTPStatus] | None:
        """Create a web under a public-web node.

        Args:
            node_id (int): The public-web node ID
        Returns:
            (dict, HTTPStatus): The id of the created web
        """
        try:
            data = request.json or {}
            problem = _invalid_web_routing(data)
            if problem:
                return {"error": problem}, HTTPStatus.BAD_REQUEST
            web = public_web.PublicWeb.add(node_id, data)
            _notify_public_web_node(node_id)
            body = {"id": web.id}
        except ValueError as ex:
            # Raised by the certificate check - the message names what is wrong,
            # so it belongs on the form rather than in the log alone.
            log_manager.store_data_error_activity(get_user_from_jwt(), str(ex), ex)
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not create public web"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        else:
            return body, HTTPStatus.OK


class PublicWebResource(Resource):
    """A single web of a public-web node."""

    @auth_required("CONFIG_PUBLIC_WEB_NODE_UPDATE")
    def put(self, node_id: int, web_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update a web.

        Args:
            node_id (int): The public-web node ID
            web_id (int): The web ID
        """
        try:
            data = request.json or {}
            problem = _invalid_web_routing(data)
            if problem:
                return {"error": problem}, HTTPStatus.BAD_REQUEST
            public_web.PublicWeb.update(web_id, data)
            _notify_public_web_node(node_id)
        except ValueError as ex:
            log_manager.store_data_error_activity(get_user_from_jwt(), str(ex), ex)
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update public web"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_PUBLIC_WEB_NODE_DELETE")
    def delete(self, node_id: int, web_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a web.

        Args:
            node_id (int): The public-web node ID
            web_id (int): The web ID
        """
        try:
            result = public_web.PublicWeb.delete(web_id)
            _notify_public_web_node(node_id)
        except Exception as ex:
            return _delete_failed("Could not delete public web", ex)
        else:
            return result


class PublicWebImageResource(Resource):
    """Upload / preview / remove one image (logo, favicon, preview) of a web."""

    @auth_required("CONFIG_PUBLIC_WEB_NODE_ACCESS")
    def get(self, node_id: int, web_id: int, kind: str):  # noqa: ANN201, ARG002
        """Serve the image binary for previewing in the configuration UI."""
        web = public_web.PublicWeb.find(web_id)
        image = web.get_image(kind) if web else None
        if image is None or image.data is None:
            return {"error": "Image not found"}, HTTPStatus.NOT_FOUND
        return send_file(io.BytesIO(image.data), mimetype=image.mime_type, download_name=image.filename or kind)

    @auth_required("CONFIG_PUBLIC_WEB_NODE_UPDATE")
    def post(self, node_id: int, web_id: int, kind: str) -> tuple[dict, HTTPStatus] | None:
        """Upload (create/replace) an image of the given kind."""
        try:
            if kind not in public_web.IMAGE_KINDS:
                return {"error": "Invalid image kind"}, HTTPStatus.BAD_REQUEST
            web = public_web.PublicWeb.find(web_id)
            if web is None:
                return {"error": "Web not found"}, HTTPStatus.NOT_FOUND
            file = request.files.get("file")
            if not file:
                return {"error": "No file provided"}, HTTPStatus.BAD_REQUEST
            web.set_image(kind, file.mimetype, file.filename, file.read())
            _notify_public_web_node(node_id)
        except Exception as ex:
            msg = "Could not upload public web image"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_PUBLIC_WEB_NODE_UPDATE")
    def delete(self, node_id: int, web_id: int, kind: str) -> tuple[dict, HTTPStatus] | None:
        """Remove an image of the given kind."""
        try:
            web = public_web.PublicWeb.find(web_id)
            if web is not None:
                web.remove_image(kind)
            _notify_public_web_node(node_id)
        except Exception as ex:
            return _delete_failed("Could not delete public web image", ex)


def _notify_all_public_web_nodes() -> None:
    """Best-effort: push a cache reset to every node, so a template change shows now.

    See :func:`_notify_public_web_node`; a template is not tied to one node.
    """
    try:
        from managers import public_web_manager  # noqa: PLC0415 (avoid import cycle at load)

        public_web_manager.notify_nodes(public_web_node.PublicWebNode.get_all())
    except Exception as ex:
        log_manager.store_data_error_activity(get_user_from_jwt(), "Could not notify public-web nodes", ex)


class PublicWebTemplatesResource(Resource):
    """The report templates of the public webs."""

    @auth_required("CONFIG_PUBLIC_WEB_NODE_ACCESS")
    def get(self) -> dict:
        """Get all report templates.

        Returns:
            (dict): The templates
        """
        search = request.args.get("search")
        return public_web_template.PublicWebTemplate.get_all_json(search)

    @auth_required("CONFIG_PUBLIC_WEB_NODE_UPDATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Create a report template.

        Returns:
            (dict, HTTPStatus): The id of the created template, or the reason it was refused
        """
        try:
            template = public_web_template.PublicWebTemplate.add(request.json or {}, get_user_from_jwt().name)
        except public_web_template.TemplateValidationError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not create report template"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        _notify_all_public_web_nodes()
        return {"id": template.id}, HTTPStatus.OK


class PublicWebTemplateResource(Resource):
    """A single report template."""

    @auth_required("CONFIG_PUBLIC_WEB_NODE_UPDATE")
    def put(self, template_id: int) -> tuple[dict, HTTPStatus]:
        """Update a report template.

        Args:
            template_id (int): The template ID
        Returns:
            (dict, HTTPStatus): The result, or the reason it was refused
        """
        try:
            template = public_web_template.PublicWebTemplate.update(template_id, request.json or {}, get_user_from_jwt().name)
        except public_web_template.TemplateValidationError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update report template"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        if template is None:
            return {"error": "Template not found"}, HTTPStatus.NOT_FOUND
        _notify_all_public_web_nodes()
        return {"id": template.id}, HTTPStatus.OK

    @auth_required("CONFIG_PUBLIC_WEB_NODE_UPDATE")
    def delete(self, template_id: int) -> tuple[dict, HTTPStatus]:
        """Delete a report template.

        Args:
            template_id (int): The template ID
        """
        try:
            result = public_web_template.PublicWebTemplate.delete(template_id)
        except Exception as ex:
            return _delete_failed("Could not delete report template", ex)
        _notify_all_public_web_nodes()
        return result


class PublicWebTemplatePreviewResource(Resource):
    """Preview a report template before it is saved, rendered by a public-web node."""

    @auth_required("CONFIG_PUBLIC_WEB_NODE_ACCESS")
    def get(self) -> dict:
        """What the preview can show: the webs, and the products for the chosen web.

        Query params: ``product_preset_id`` or ``report_item_type_id`` (the template's target), or
        ``builtin`` (a built-in template's name), ``web_id`` (optional), ``public_web_ids`` (the
        template's webs, comma separated: one of them is chosen first).

        Returns:
            (dict): See managers/template_preview.options.
        """

        def number(name: str) -> int | None:
            return _whole_number(request.args.get(name, ""))

        parts = [_whole_number(part.strip()) for part in (request.args.get("public_web_ids") or "").split(",")]
        preferred = [part for part in parts if part is not None]
        return template_preview.options(
            number("product_preset_id"),
            number("report_item_type_id"),
            number("web_id"),
            preferred,
            builtin=request.args.get("builtin") or None,
        )

    @auth_required("CONFIG_PUBLIC_WEB_NODE_ACCESS")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Render the template of the dialog, or a built-in one (``{"template" | "builtin", "web_id", "language", "product_id", "view"}``).

        Returns:
            (dict, HTTPStatus): The page (``html``) or the feed item (``rss``, ``xml``) with ``errors`` and
                ``warnings``; or why there is none (invalid source 400, no node 409, node down 502).
        """
        return template_preview.preview(request.json if isinstance(request.json, dict) else {})


class PublicWebTemplatePreviewPage(Resource):
    """A rendered template preview, by its ticket, with a policy of its own (see managers/template_preview).

    Not behind auth_required: a frame (or a new tab) sends no bearer token. The ticket was handed
    to a user allowed to preview, is random, short-lived and good for a few views.
    """

    def get(self, token: str) -> Response:
        """Serve the page of a preview ticket.

        Args:
            token (str): The ticket.

        Returns:
            Response: The page, or 404 once the ticket is gone.
        """
        page = template_preview.take_page(token)
        if page is None:
            return Response("Preview expired, render it again.", HTTPStatus.NOT_FOUND, mimetype="text/plain")
        response = Response(page, HTTPStatus.OK, mimetype="text/html")
        response.headers.update(template_preview.PAGE_HEADERS)
        return response


class PublicWebTemplateBuiltinResource(Resource):
    """The built-in report templates: read-only, never deleted, but those public-web falls back on can be switched off."""

    @auth_required("CONFIG_PUBLIC_WEB_NODE_ACCESS")
    def get(self) -> dict:
        """Get the built-in templates.

        Returns:
            (dict): ``{"items": [{"name", "source", "can_disable", "enabled", "updated_at", "updated_by"}]}``,
            name being what ``extends``/``import`` refer to
        """
        return public_web_template.PublicWebBuiltinTemplate.get_all_json()

    @auth_required("CONFIG_PUBLIC_WEB_NODE_UPDATE")
    def put(self) -> tuple[dict, HTTPStatus]:
        """Switch a built-in template on or off: ``{"name": "builtin/<file>", "enabled": bool}``.

        Returns:
            (dict, HTTPStatus): The built-in's name and state, or the reason it was refused
        """
        data = request.json or {}
        name, enabled = data.get("name"), data.get("enabled")
        if not isinstance(name, str) or not isinstance(enabled, bool):
            return {"error": "Send the built-in template's name and whether it is enabled."}, HTTPStatus.BAD_REQUEST
        try:
            row = public_web_template.PublicWebBuiltinTemplate.set_enabled(name, enabled, get_user_from_jwt().name)
        except public_web_template.TemplateValidationError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not switch the built-in report template"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        _notify_all_public_web_nodes()
        return {"name": row.name, "enabled": row.enabled}, HTTPStatus.OK


class PublicWebEmailTestResource(Resource):
    """Send a test e-mail via a public-web node using provided SMTP settings."""

    @auth_required("CONFIG_PUBLIC_WEB_NODE_UPDATE")
    def post(self, node_id: int) -> tuple[dict, HTTPStatus]:
        """Send a test e-mail through the given public-web node.

        The payload is forwarded to the node management API without persistence,
        so admins can validate SMTP credentials/settings before saving a web.
        """
        try:
            node = db.session.get(public_web_node.PublicWebNode, node_id)
            if node is None:
                return {"error": "Public-web node not found"}, HTTPStatus.NOT_FOUND
            if not node.api_url:
                return {"error": "Public-web node API URL is not configured"}, HTTPStatus.BAD_REQUEST

            from remote.public_web_api import PublicWebApi  # noqa: PLC0415

            payload = request.json if isinstance(request.json, dict) else {}
            body, status = PublicWebApi(node.api_url, node.api_key).test_email(payload)
        except Exception as ex:
            msg = "Could not send public-web test e-mail"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        else:
            return body, status


class PublicWebNodeCacheResource(Resource):
    """Clear a public-web node's cache on demand."""

    @auth_required("CONFIG_PUBLIC_WEB_NODE_UPDATE")
    def post(self, node_id: int) -> tuple[dict, HTTPStatus]:
        """Tell the node to drop its cache now and wait for its answer.

        Unlike the reset pushed after each change, this one is asked for: it goes to the node
        whatever its health says, enabled or not, and reports how it went.

        Args:
            node_id (int): The public-web node ID

        Returns:
            (dict, HTTPStatus): ``{"reset": True}``, or the error and the node's status.
        """
        try:
            node = db.session.get(public_web_node.PublicWebNode, node_id)
            if node is None:
                return {"error": "Public-web node not found"}, HTTPStatus.NOT_FOUND
            if not node.api_url:
                return {"error": "Public-web node API URL is not configured"}, HTTPStatus.BAD_REQUEST

            from remote.public_web_api import PublicWebApi  # noqa: PLC0415

            _, status = PublicWebApi(node.api_url, node.api_key).reset_cache()
            if status == HTTPStatus.SERVICE_UNAVAILABLE:
                return {"error": f"Public-web node '{node.name}' could not be reached"}, HTTPStatus.SERVICE_UNAVAILABLE
            if status == HTTPStatus.UNAUTHORIZED:
                return {"error": f"Public-web node '{node.name}' rejected the API key"}, HTTPStatus.BAD_GATEWAY
            if status != HTTPStatus.OK:
                return {"error": f"Public-web node '{node.name}' answered with HTTP {status.value}"}, HTTPStatus.BAD_GATEWAY
            # It answered, so it is up.
            node.update_last_seen()
            log_manager.store_user_activity(get_user_from_jwt(), "PUBLIC_WEB_CACHE_RESET", f"Cache of public-web node '{node.name}' cleared")
        except Exception as ex:
            msg = "Could not clear the public-web node cache"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        else:
            return {"reset": True}, HTTPStatus.OK


class TraefikCertificatesResource(Resource):
    """What Traefik actually serves, per hostname."""

    @auth_required("CONFIG_TRAEFIK_ACCESS")
    def get(self) -> tuple[dict, HTTPStatus]:
        """Report the certificate in force for the main hostname and every web.

        Read directly from Traefik over TLS rather than from the database, because
        the database does not know which certificate won - ACME, an uploaded one,
        the instance default or Traefik's self-signed fallback.

        Returns:
            (dict, HTTPStatus): ``{"items": [...]}``, one entry per hostname.
        """
        hostnames = [os.getenv("TARANIS_NG_HOSTNAME") or ""]
        hostnames += [web.hostname for web in public_web.PublicWeb.get_all_enabled()]
        return {"items": certificate_manager.collect_certificates(hostnames)}, HTTPStatus.OK


class TraefikSettingsResource(Resource):
    """Routing and TLS settings API endpoint (the Traefik configuration core serves)."""

    @auth_required("CONFIG_TRAEFIK_ACCESS")
    def get(self) -> tuple[dict, HTTPStatus]:
        """Get the routing and TLS settings.

        Returns:
            (dict): The routing and TLS settings
        """
        return traefik_settings.TraefikSettings.get_json(), HTTPStatus.OK

    @auth_required("CONFIG_TRAEFIK_UPDATE")
    def put(self) -> tuple[dict, HTTPStatus]:
        """Update the routing and TLS settings.

        Traefik picks the change up on its next poll; nothing is restarted.

        Returns:
            (dict, HTTPStatus): The updated settings, or the reason they were rejected
        """
        try:
            user_object = auth_manager.get_user_from_jwt()
            record = traefik_settings.TraefikSettings.update(request.json, user_object.name)
            return TraefikSettingsSchema().dump(record), HTTPStatus.OK
        except Exception as ex:
            msg = f"Could not update routing and TLS settings: {ex}"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class RemoteNodesResource(Resource):
    """Remote nodes API endpoint."""

    @auth_required("CONFIG_REMOTE_NODE_ACCESS")
    def get(self) -> dict:
        """Get all remote nodes.

        Returns:
            (dict): The remote nodes
        """
        search = request.args.get("search")
        return remote.RemoteNode.get_all_json(search)

    @auth_required("CONFIG_REMOTE_NODE_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create a remote node.

        Returns:
            (str, HTTPStatus): The result of the create
        """
        try:
            remote.RemoteNode.add(request.json)
        except Exception as ex:
            msg = "Could not create remote node"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class RemoteNodeResource(Resource):
    """Remote node API endpoint."""

    @auth_required("CONFIG_REMOTE_NODE_UPDATE")
    def put(self, remote_node_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update a remote node.

        Args:
            remote_node_id (int): The remote node ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            data = keep_stored_api_key(request.json, remote.RemoteNode, remote_node_id, destination=("remote_url", "events_url"))
            if remote.RemoteNode.update(remote_node_id, data) is False:
                remote_manager.disconnect_from_node(remote_node_id)
        except StoredSecretError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update remote node"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_REMOTE_NODE_DELETE")
    def delete(self, remote_node_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a remote node.

        Args:
            remote_node_id (int): The remote node ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            remote_manager.disconnect_from_node(remote_node_id)
            return remote.RemoteNode.delete(remote_node_id)
        except Exception as ex:
            return _delete_failed("Could not delete remote node", ex)


class RemoteNodeEnabledResource(Resource):
    """Switch a remote node on or off from the list."""

    @auth_required("CONFIG_REMOTE_NODE_UPDATE")
    def put(self, remote_node_id: int) -> tuple[dict, HTTPStatus]:
        """Update the enabled state of a remote node.

        Args:
            remote_node_id (int): The remote node ID.

        Returns:
            (dict, HTTPStatus): The result of the update.
        """
        enabled = _switch_state()
        if enabled is None:
            return _not_a_switch()
        try:
            if not remote_manager.set_node_enabled(remote_node_id, enabled=enabled):
                return {"error": "Remote node not found"}, HTTPStatus.NOT_FOUND
            if not enabled:
                remote_manager.disconnect_from_node(remote_node_id)
        except Exception as ex:
            msg = "Could not change the remote node state"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        return {}, HTTPStatus.OK


class RemoteNodeConnectResource(Resource):
    """Remote node connect API endpoint."""

    @auth_required("CONFIG_REMOTE_NODE_UPDATE")
    def get(self, remote_node_id: int) -> tuple[dict, int]:
        """Connect to a remote node.

        Args:
            remote_node_id (int): The remote node ID
        Returns:
            (dict, HTTPStatus): The result of the connect
        """
        try:
            return remote_manager.connect_to_node(remote_node_id)
        except Exception as ex:
            msg = "Could not connect to node"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class PresentersNodesResource(Resource):
    """Presenters nodes API endpoint."""

    @auth_required("CONFIG_PRESENTERS_NODE_ACCESS")
    def get(self) -> dict:
        """Get all presenters nodes.

        Returns:
            (dict): The presenters nodes
        """
        search = request.args.get("search")
        return presenters_node.PresentersNode.get_all_json(search)

    @auth_required("CONFIG_PRESENTERS_NODE_CREATE")
    def post(self) -> tuple[dict | str, int] | None:
        """Create a presenters node.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            return "", presenters_manager.add_presenters_node(request.json)
        except Exception as ex:
            msg = "Could not create presenters node"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class PresentersNodeResource(Resource):
    """Presenters node API endpoint."""

    @auth_required("CONFIG_PRESENTERS_NODE_UPDATE")
    def put(self, node_id: int) -> tuple[dict, int] | None:
        """Update a presenters node.

        Args:
            node_id (int): The presenters node ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            status = presenters_manager.update_presenters_node(node_id, request.json)
        except StoredSecretError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update presenters node"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        return _node_refused(status)

    @auth_required("CONFIG_PRESENTERS_NODE_DELETE")
    def delete(self, node_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a presenters node.

        Args:
            node_id (int): The presenters node ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return presenters_node.PresentersNode.delete(node_id)
        except Exception as ex:
            return _delete_failed("Could not delete presenters node", ex)


class PublisherNodesResource(Resource):
    """Publisher nodes API endpoint."""

    @auth_required("CONFIG_PUBLISHERS_NODE_ACCESS")
    def get(self) -> dict:
        """Get all publisher nodes.

        Returns:
            (dict): The publisher nodes
        """
        search = request.args.get("search")
        return publishers_node.PublishersNode.get_all_json(search)

    @auth_required("CONFIG_PUBLISHERS_NODE_CREATE")
    def post(self) -> tuple[dict | str, int]:
        """Create a publisher node.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            return "", publishers_manager.add_publishers_node(request.json)
        except Exception as ex:
            msg = "Could not create publishers node"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class PublishersNodeResource(Resource):
    """Publisher node API endpoint."""

    @auth_required("CONFIG_PUBLISHERS_NODE_UPDATE")
    def put(self, node_id: int) -> tuple[dict, int] | None:
        """Update a publisher node.

        Args:
            node_id (int): The publisher node ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            status = publishers_manager.update_publishers_node(node_id, request.json)
        except StoredSecretError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update publishers node"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        return _node_refused(status)

    @auth_required("CONFIG_PUBLISHERS_NODE_DELETE")
    def delete(self, node_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a publisher node.

        Args:
            node_id (int): The publisher node ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return publishers_node.PublishersNode.delete(node_id)
        except Exception as ex:
            return _delete_failed("Could not delete publishers node", ex)


class PublishingChannelsResource(Resource):
    """Publishing channels API endpoint."""

    @auth_required("CONFIG_PUBLISHING_CHANNEL_ACCESS")
    def get(self) -> dict:
        """Get all publishing channels.

        Returns:
            (dict): The publishing channels
        """
        search = request.args.get("search")
        return hide_secret_parameters(publishing_channel.PublishingChannel.get_all_json(search))

    @auth_required("CONFIG_PUBLISHING_CHANNEL_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create a publishing channel.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            publishers_manager.add_publishing_channel(request.json)
        except Exception as ex:
            msg = "Could not create publishing channel"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class PublishingChannelResource(Resource):
    """Publishing channel API endpoint."""

    @auth_required("CONFIG_PUBLISHING_CHANNEL_UPDATE")
    def put(self, channel_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update a publishing channel.

        Args:
            channel_id (int): The publishing channel ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            publishing_channel.PublishingChannel.update(channel_id, request.json)
        except Exception as ex:
            msg = "Could not update publishing channel"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_PUBLISHING_CHANNEL_DELETE")
    def delete(self, channel_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a publishing channel.

        Args:
            channel_id (int): The publishing channel ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return publishing_channel.PublishingChannel.delete(channel_id)
        except Exception as ex:
            return _delete_failed("Could not delete publishing channel", ex)


class BotNodesResource(Resource):
    """Bot nodes API endpoint."""

    @auth_required("CONFIG_BOTS_NODE_ACCESS")
    def get(self) -> dict:
        """Get all bot nodes.

        Returns:
            (dict): The bot nodes
        """
        search = request.args.get("search")
        return bots_node.BotsNode.get_all_json(search)

    @auth_required("CONFIG_BOTS_NODE_CREATE")
    def post(self) -> tuple[dict | str, int]:
        """Create a bot node.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            return "", bots_manager.add_bots_node(request.json)
        except Exception as ex:
            msg = "Could not create bots node"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class BotsNodeResource(Resource):
    """Bot node API endpoint."""

    @auth_required("CONFIG_BOTS_NODE_UPDATE")
    def put(self, node_id: str) -> tuple[dict, int] | None:
        """Update a bot node.

        Args:
            node_id (str): The bot node ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            status = bots_manager.update_bots_node(node_id, request.json)
        except StoredSecretError as ex:
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except Exception as ex:
            msg = "Could not update bots node"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST
        return _node_refused(status)

    @auth_required("CONFIG_BOTS_NODE_DELETE")
    def delete(self, node_id: str) -> tuple[dict, HTTPStatus] | None:
        """Delete a bot node.

        Args:
            node_id (str): The bot node ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return bots_node.BotsNode.delete(node_id)
        except Exception as ex:
            return _delete_failed("Could not delete bots node", ex)


class BotPresetsResource(Resource):
    """Bot presets API endpoint."""

    @auth_required("CONFIG_BOT_PRESET_ACCESS")
    def get(self) -> dict:
        """Get all bot presets.

        Returns:
            (dict): The bot presets
        """
        search = request.args.get("search")
        return hide_secret_parameters(bot_preset.BotPreset.get_all_json(search))

    @auth_required("CONFIG_BOT_PRESET_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create a bot preset.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            bots_manager.add_bot_preset(request.json)
        except Exception as ex:
            msg = "Could not create bots preset"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class BotPresetResource(Resource):
    """Bot preset API endpoint."""

    @auth_required("CONFIG_BOT_PRESET_UPDATE")
    def put(self, preset_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update a bot preset.

        Args:
            preset_id (int): The bot preset ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            bot_preset.BotPreset.update(preset_id, request.json)
        except Exception as ex:
            msg = "Could not update bots preset"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_BOT_PRESET_DELETE")
    def delete(self, preset_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a bot preset.

        Args:
            preset_id (int): The bot preset ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            return bot_preset.BotPreset.delete(preset_id)
        except Exception as ex:
            return _delete_failed("Could not delete bots preset", ex)


class StatesResource(Resource):
    """State definitions API endpoint."""

    @auth_required("CONFIG_WORKFLOW_ACCESS")
    def get(self) -> tuple[dict, HTTPStatus]:
        """Get all state definitions.

        Returns:
            (dict): The state definitions
        """
        try:
            search = request.args["search"]
            return StateDefinition.get_all_json(search)
        except Exception as ex:
            msg = "Could not get state definitions"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_WORKFLOW_CREATE")
    def post(self) -> tuple[dict, HTTPStatus] | None:
        """Create a state definition.

        Returns:
            (dict, HTTPStatus): The result of the create
        """
        try:
            user = auth_manager.get_user_from_jwt()
            state_def = StateDefinition.add_new(request.json, user.name)
            schema = StateDefinitionSchema()
            return schema.dump(state_def), HTTPStatus.CREATED

        except Exception as ex:
            msg = "Could not create state definition"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class StateResource(Resource):
    """State definition API endpoint."""

    @auth_required("CONFIG_WORKFLOW_UPDATE")
    def put(self, state_id: int) -> tuple[dict, HTTPStatus] | None:
        """Update a state.

        Args:
            state_id (int): The state ID
        Returns:
            (dict, HTTPStatus): The result of the update
        """
        try:
            state_def = db.session.get(StateDefinition, state_id)
            if not state_def:
                return {"error": "State definition not found"}, HTTPStatus.NOT_FOUND

            if not state_def.editable:
                # System state: only presentation fields (color/icon) may change.
                payload = {
                    "display_name": state_def.display_name,
                    "description": state_def.description,
                    "color": request.json.get("color", state_def.color),
                    "icon": request.json.get("icon", state_def.icon),
                    "editable": False,
                }
            else:
                payload = request.json

            user = auth_manager.get_user_from_jwt()
            state_def = state_def.update(payload, user.name)
            schema = StateDefinitionSchema()
            return schema.dump(state_def), HTTPStatus.OK

        except ValueError as valerr:
            return {"error": str(valerr)}, HTTPStatus.BAD_REQUEST
        except Exception as exception:
            msg = "Could not update state definition"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, exception)
            return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR

    @auth_required("CONFIG_WORKFLOW_DELETE")
    def delete(self, state_id: int) -> tuple[dict, HTTPStatus] | None:
        """Delete a state definition.

        Args:
            state_id (int): The state definition ID
        Returns:
            (dict, HTTPStatus): The result of the delete
        """
        try:
            state_def = db.session.get(StateDefinition, state_id)
            if not state_def:
                return {"error": "State definition not found"}, HTTPStatus.NOT_FOUND

            result, status_code = state_def.delete()

        except Exception as ex:
            return _delete_failed("Could not delete state definition", ex)
        else:
            return result, status_code


class StateEntityTypesResource(Resource):
    """State entity type associations API endpoint."""

    @auth_required("CONFIG_WORKFLOW_ACCESS")
    def get(self) -> tuple[dict, HTTPStatus]:
        """Get all state-entity type associations.

        Returns:
            (dict, HTTPStatus): The state-entity type associations
        """
        try:
            entity_type = request.args.get("entity_type")
            return StateEntityType.get_all_json(entity_type)

        except Exception as ex:
            msg = "Could not get state-entity type associations"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_WORKFLOW_CREATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Create a state-entity type association.

        Returns:
            (dict, HTTPStatus): The created association
        """
        try:
            user = auth_manager.get_user_from_jwt()
            state_def = StateEntityType.add_new(request.json, user.name)
            schema = StateEntityTypeSchema()
            return schema.dump(state_def), HTTPStatus.CREATED

        except Exception as ex:
            db.session.rollback()
            msg = "Could not create state-entity type association"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST


class StateEntityTypeResource(Resource):
    """State entity type association API endpoint."""

    @auth_required("CONFIG_WORKFLOW_UPDATE")
    def put(self, state_entity_type_id: int) -> tuple[dict, HTTPStatus]:
        """Update a state-entity type association.

        Args:
            state_entity_type_id (int): The association ID
        Returns:
            (dict, HTTPStatus): The updated association
        """
        try:
            state_type = db.session.get(StateEntityType, state_entity_type_id)
            if not state_type:
                return {"error": "State entity-type not found"}, HTTPStatus.NOT_FOUND

            if not state_type.editable:
                return {"error": "Cannot modify system state-entity type"}, HTTPStatus.FORBIDDEN

            user = auth_manager.get_user_from_jwt()
            state_type = state_type.update(request.json, user.name)
            schema = StateDefinitionSchema()
            return schema.dump(state_type), HTTPStatus.OK

        except Exception as ex:
            db.session.rollback()
            msg = "Could not update state-entity type association"
            log_manager.store_data_error_activity(get_user_from_jwt(), msg, ex)
            return {"error": msg}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_WORKFLOW_DELETE")
    def delete(self, state_entity_type_id: int) -> tuple[dict, HTTPStatus]:
        """Delete a state-entity type association.

        Args:
            state_entity_type_id (int): The association ID
        Returns:
            (dict, HTTPStatus): The result
        """
        try:
            state_type = db.session.get(StateEntityType, state_entity_type_id)
            if not state_type:
                return {"error": "Association not found"}, HTTPStatus.NOT_FOUND

            if not state_type.editable:
                return {"error": "Cannot delete system state association"}, HTTPStatus.FORBIDDEN

            db.session.delete(state_type)
            db.session.commit()

        except Exception as ex:
            return _delete_failed("Could not delete state-entity type association", ex)
        else:
            return {"message": "Association deleted successfully"}, HTTPStatus.OK


class GlossaryEntriesResource(Resource):
    """AI translation glossary API endpoint: the instance's entries, or a report type's."""

    @auth_required("CONFIG_REPORT_TYPE_ACCESS")
    def get(self) -> tuple[dict, HTTPStatus]:
        """Get the entries of the report type ``report_item_type_id`` names, or of the instance.

        Returns:
            (dict, HTTPStatus): ``{"total_count", "items"}``
        """
        type_id = request.args.get("report_item_type_id", type=int)
        return GlossaryEntry.get_json(type_id), HTTPStatus.OK

    @auth_required("CONFIG_REPORT_TYPE_UPDATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Add an entry to the instance glossary, or to the report type it names.

        Returns:
            (dict, HTTPStatus): The entry, or why it was refused
        """
        try:
            return GlossaryEntry.add_new(request.json, get_user_from_jwt().name).to_dict(), HTTPStatus.CREATED
        except ValueError as ex:
            db.session.rollback()
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except IntegrityError:
            db.session.rollback()
            return {"error": "Not a report type"}, HTTPStatus.BAD_REQUEST


class GlossaryEntryResource(Resource):
    """AI translation glossary entry API endpoint."""

    @auth_required("CONFIG_REPORT_TYPE_UPDATE")
    def put(self, entry_id: int) -> tuple[dict, HTTPStatus]:
        """Change an entry's terms, whether they are kept, and its note.

        Args:
            entry_id (int): The entry ID
        Returns:
            (dict, HTTPStatus): The entry, or why it was refused
        """
        entry = db.session.get(GlossaryEntry, entry_id)
        if entry is None:
            return {"error": "Glossary entry not found"}, HTTPStatus.NOT_FOUND
        try:
            return entry.update(request.json, get_user_from_jwt().name).to_dict(), HTTPStatus.OK
        except ValueError as ex:
            db.session.rollback()
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_REPORT_TYPE_UPDATE")
    def delete(self, entry_id: int) -> tuple[dict, HTTPStatus]:
        """Remove an entry.

        Args:
            entry_id (int): The entry ID
        Returns:
            (dict, HTTPStatus): The result
        """
        entry = db.session.get(GlossaryEntry, entry_id)
        if entry is None:
            return {"error": "Glossary entry not found"}, HTTPStatus.NOT_FOUND
        return entry.delete()


class TagsResource(Resource):
    """Tags API endpoint: admin tags and the built-in ones."""

    @auth_required("CONFIG_WORKFLOW_ACCESS")
    def get(self) -> tuple[dict, HTTPStatus]:
        """Get every tag, the built-in ones last.

        Returns:
            (dict, HTTPStatus): ``{"total_count", "items"}``
        """
        return Tag.get_all_json(request.args.get("search")), HTTPStatus.OK

    @auth_required("CONFIG_WORKFLOW_CREATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Create an admin tag.

        Returns:
            (dict, HTTPStatus): The tag, or why it was refused
        """
        try:
            return Tag.add_new(request.json, get_user_from_jwt().name).to_dict(), HTTPStatus.CREATED
        except ValueError as ex:
            db.session.rollback()
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST


class TagResource(Resource):
    """Tag API endpoint."""

    @auth_required("CONFIG_WORKFLOW_UPDATE")
    def put(self, tag_id: int) -> tuple[dict, HTTPStatus]:
        """Rename or restyle a tag; a built-in tag keeps its key.

        Args:
            tag_id (int): The tag ID
        Returns:
            (dict, HTTPStatus): The tag, or why it was refused
        """
        tag = db.session.get(Tag, tag_id)
        if tag is None:
            return {"error": "Tag not found"}, HTTPStatus.NOT_FOUND
        try:
            return tag.update(request.json, get_user_from_jwt().name).to_dict(), HTTPStatus.OK
        except ValueError as ex:
            db.session.rollback()
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_WORKFLOW_DELETE")
    def delete(self, tag_id: int) -> tuple[dict, HTTPStatus]:
        """Delete an admin tag that no report or product carries.

        Args:
            tag_id (int): The tag ID
        Returns:
            (dict, HTTPStatus): The result; 403 for a built-in tag, 409 with the count for a tag in use
        """
        tag = db.session.get(Tag, tag_id)
        if tag is None:
            return {"error": "Tag not found"}, HTTPStatus.NOT_FOUND
        try:
            return tag.delete()
        except Exception as ex:
            return _delete_failed("Could not delete tag", ex)


class TagEntityTypesResource(Resource):
    """Tag Workflow API endpoint: which tags reports and products use."""

    @auth_required("CONFIG_WORKFLOW_ACCESS")
    def get(self) -> tuple[dict, HTTPStatus]:
        """Get every tag link, of one entity type when ``entity_type`` is given.

        Returns:
            (dict, HTTPStatus): ``{"total_count", "items"}``, each with its tag
        """
        return TagEntityType.get_all_json(request.args.get("entity_type")), HTTPStatus.OK

    @auth_required("CONFIG_WORKFLOW_CREATE")
    def post(self) -> tuple[dict, HTTPStatus]:
        """Link a tag to reports or products.

        Returns:
            (dict, HTTPStatus): The link, or why it was refused
        """
        try:
            return TagEntityType.add_new(request.json, get_user_from_jwt().name).to_dict(), HTTPStatus.CREATED
        except ValueError as ex:
            db.session.rollback()
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST
        except IntegrityError:
            db.session.rollback()
            return {"error": "The tag is already linked to that entity type"}, HTTPStatus.CONFLICT


class TagEntityTypeResource(Resource):
    """Tag Workflow link API endpoint."""

    @auth_required("CONFIG_WORKFLOW_UPDATE")
    def put(self, tag_entity_type_id: int) -> tuple[dict, HTTPStatus]:
        """Change whether a link is active and its order.

        Args:
            tag_entity_type_id (int): The link ID
        Returns:
            (dict, HTTPStatus): The link, or why it was refused
        """
        link = db.session.get(TagEntityType, tag_entity_type_id)
        if link is None:
            return {"error": "Tag link not found"}, HTTPStatus.NOT_FOUND
        try:
            return link.update(request.json, get_user_from_jwt().name).to_dict(), HTTPStatus.OK
        except ValueError as ex:
            db.session.rollback()
            return {"error": str(ex)}, HTTPStatus.BAD_REQUEST

    @auth_required("CONFIG_WORKFLOW_DELETE")
    def delete(self, tag_entity_type_id: int) -> tuple[dict, HTTPStatus]:
        """Unlink an admin tag; a built-in tag's link can only be switched off.

        Args:
            tag_entity_type_id (int): The link ID
        Returns:
            (dict, HTTPStatus): The result
        """
        link = db.session.get(TagEntityType, tag_entity_type_id)
        if link is None:
            return {"error": "Tag link not found"}, HTTPStatus.NOT_FOUND
        return link.delete()


def initialize(api: Api) -> None:  # noqa: PLR0915
    """Initialize the API.

    Args:
        api (Flask): The Flask application
    """
    api.add_resource(DictionariesReloadResource, "/api/v1/config/reload-enum-dictionaries/<string:dictionary_type>")
    api.add_resource(AttributesResource, "/api/v1/config/attributes")
    api.add_resource(AttributeResource, "/api/v1/config/attributes/<int:attribute_id>")
    api.add_resource(AttributeEnumsResource, "/api/v1/config/attributes/<int:attribute_id>/enums")
    api.add_resource(AttributeEnumResource, "/api/v1/config/attributes/<int:attribute_id>/enums/<int:enum_id>")
    api.add_resource(AttributeEnumsTranslateResource, "/api/v1/config/attributes/<int:attribute_id>/enums/translate")
    api.add_resource(AttributeLanguagesResource, "/api/v1/config/attributes/<int:attribute_id>/languages")
    api.add_resource(AiProvidersResource, "/api/v1/config/aiproviders")
    api.add_resource(AiProviderResource, "/api/v1/config/aiprovider/<int:ai_provider_id>")
    api.add_resource(AttributeExtractionRulesResource, "/api/v1/config/attribute-extraction-rules")
    api.add_resource(AttributeExtractionRuleResource, "/api/v1/config/attribute-extraction-rules/<int:rule_id>")
    api.add_resource(DataProvidersResource, "/api/v1/config/data-providers")
    api.add_resource(DataProviderResource, "/api/v1/config/data-provider/<int:data_provider_id>")

    api.add_resource(ReportItemTypesConfigResource, "/api/v1/config/report-item-types")
    api.add_resource(ReportItemTypeResource, "/api/v1/config/report-item-types/<int:type_id>")
    api.add_resource(ReportItemTypeEnabledResource, "/api/v1/config/report-item-types/<int:type_id>/enabled")
    api.add_resource(ReportItemTypeLabelsTranslateResource, "/api/v1/config/report-item-types/translate-labels")
    api.add_resource(ReportTypesExportResource, "/api/v1/config/export-report-types")
    api.add_resource(ReportTypesImportResource, "/api/v1/config/import-report-types")

    api.add_resource(ProductFormatsResource, "/api/v1/config/product-formats")
    api.add_resource(ProductFormatResource, "/api/v1/config/product-formats/<int:format_id>")
    api.add_resource(ProductPresetsResource, "/api/v1/config/product-presets")
    api.add_resource(ProductPresetResource, "/api/v1/config/product-presets/<int:product_preset_id>")
    api.add_resource(ProductPresetEnabledResource, "/api/v1/config/product-presets/<int:product_preset_id>/enabled")
    api.add_resource(ProductPresetOptionsResource, "/api/v1/config/product-presets/options")

    api.add_resource(PermissionsResource, "/api/v1/config/permissions")
    api.add_resource(ExternalPermissionsResource, "/api/v1/config/external-permissions")
    api.add_resource(RolesResource, "/api/v1/config/roles")
    api.add_resource(RoleResource, "/api/v1/config/roles/<int:role_id>")
    api.add_resource(ACLEntriesResource, "/api/v1/config/acls")
    api.add_resource(ACLEntryResource, "/api/v1/config/acls/<int:acl_id>")

    api.add_resource(OrganizationsResource, "/api/v1/config/organizations")
    api.add_resource(OrganizationResource, "/api/v1/config/organizations/<int:organization_id>")

    api.add_resource(UsersResource, "/api/v1/config/users")
    api.add_resource(UserResource, "/api/v1/config/users/<int:user_id>")
    api.add_resource(UserStatusResource, "/api/v1/config/users/<int:user_id>/status")
    api.add_resource(UserMfaResetResource, "/api/v1/config/users/<int:user_id>/reset-mfa")
    api.add_resource(ApiKeysResource, "/api/v1/config/api-keys")
    api.add_resource(ApiKeyPermissionsResource, "/api/v1/config/api-keys/permissions")
    api.add_resource(ApiKeyResource, "/api/v1/config/api-keys/<int:api_key_id>")

    api.add_resource(AuthProvidersResource, "/api/v1/config/auth-providers")
    api.add_resource(AuthProviderResource, "/api/v1/config/auth-providers/<int:auth_provider_id>")
    api.add_resource(SamlMetadataImportResource, "/api/v1/config/auth-providers/saml/import-metadata")
    api.add_resource(SamlKeypairResource, "/api/v1/config/auth-providers/saml/generate-keypair")
    api.add_resource(SamlFederationVerifyResource, "/api/v1/config/auth-providers/saml/verify-federation")
    api.add_resource(OAuthVerifyResource, "/api/v1/config/auth-providers/oauth/verify")
    api.add_resource(SecuritySettingsResource, "/api/v1/config/security")

    api.add_resource(ExternalUsersResource, "/api/v1/config/external-users")
    api.add_resource(ExternalUserResource, "/api/v1/config/external-users/<int:user_id>")

    api.add_resource(SettingsResource, "/api/v1/config/settings")
    api.add_resource(SettingResource, "/api/v1/config/settings/<int:setting_id>")
    api.add_resource(UserSettingResource, "/api/v1/config/user-settings/<int:setting_id>")
    api.add_resource(WordListsResource, "/api/v1/config/word-lists")
    api.add_resource(WordListResource, "/api/v1/config/word-lists/<int:word_list_id>")

    api.add_resource(CollectorsNodesResource, "/api/v1/config/collectors-nodes")
    api.add_resource(CollectorsNodeResource, "/api/v1/config/collectors-nodes/<string:node_id>")
    api.add_resource(OSINTSourcesResource, "/api/v1/config/osint-sources")
    api.add_resource(OSINTSourceResource, "/api/v1/config/osint-sources/<string:source_id>")
    api.add_resource(OSINTSourceCollectResource, "/api/v1/config/osint-sources/<string:source_id>/collect")
    api.add_resource(OSINTSourceEnabledResource, "/api/v1/config/osint-sources/<string:source_id>/enabled")
    api.add_resource(OSINTSourcesExportResource, "/api/v1/config/export-osint-sources")
    api.add_resource(OSINTSourcesImportResource, "/api/v1/config/import-osint-sources")
    api.add_resource(OSINTSourceGroupsResource, "/api/v1/config/osint-source-groups")
    api.add_resource(OSINTSourceGroupResource, "/api/v1/config/osint-source-groups/<string:group_id>")

    api.add_resource(RemoteAccessesResource, "/api/v1/config/remote-accesses")
    api.add_resource(RemoteAccessResource, "/api/v1/config/remote-accesses/<int:remote_access_id>")

    api.add_resource(PublicWebTemplatesResource, "/api/v1/config/public-web-templates")
    api.add_resource(PublicWebTemplatePreviewResource, "/api/v1/config/public-web-templates/preview")
    api.add_resource(PublicWebTemplatePreviewPage, "/api/v1/config/public-web-templates/preview/<string:token>")
    api.add_resource(PublicWebTemplateBuiltinResource, "/api/v1/config/public-web-templates/builtin")
    api.add_resource(PublicWebTemplateResource, "/api/v1/config/public-web-templates/<int:template_id>")
    api.add_resource(PublicWebNodesResource, "/api/v1/config/public-web-nodes")
    api.add_resource(PublicWebNodeResource, "/api/v1/config/public-web-nodes/<int:node_id>")
    api.add_resource(PublicWebNodeCacheResource, "/api/v1/config/public-web-nodes/<int:node_id>/reset-cache")
    api.add_resource(PublicWebsResource, "/api/v1/config/public-web-nodes/<int:node_id>/webs")
    api.add_resource(PublicWebResource, "/api/v1/config/public-web-nodes/<int:node_id>/webs/<int:web_id>")
    api.add_resource(PublicWebEmailTestResource, "/api/v1/config/public-web-nodes/<int:node_id>/webs/test-email")
    api.add_resource(
        PublicWebImageResource,
        "/api/v1/config/public-web-nodes/<int:node_id>/webs/<int:web_id>/images/<string:kind>",
    )
    api.add_resource(TraefikSettingsResource, "/api/v1/config/traefik")
    api.add_resource(TraefikCertificatesResource, "/api/v1/config/traefik/certificates")

    api.add_resource(RemoteNodesResource, "/api/v1/config/remote-nodes")
    api.add_resource(RemoteNodeResource, "/api/v1/config/remote-nodes/<int:remote_node_id>")
    api.add_resource(RemoteNodeEnabledResource, "/api/v1/config/remote-nodes/<int:remote_node_id>/enabled")
    api.add_resource(RemoteNodeConnectResource, "/api/v1/config/remote-nodes/<int:remote_node_id>/connect")

    api.add_resource(PresentersNodesResource, "/api/v1/config/presenters-nodes")
    api.add_resource(PresentersNodeResource, "/api/v1/config/presenters-nodes/<string:node_id>")

    api.add_resource(PublisherNodesResource, "/api/v1/config/publishers-nodes")
    api.add_resource(PublishersNodeResource, "/api/v1/config/publishers-nodes/<string:node_id>")

    api.add_resource(PublishingChannelsResource, "/api/v1/config/publishing-channels")
    api.add_resource(PublishingChannelResource, "/api/v1/config/publishing-channels/<string:channel_id>")

    api.add_resource(BotNodesResource, "/api/v1/config/bots-nodes")
    api.add_resource(BotsNodeResource, "/api/v1/config/bots-nodes/<string:node_id>")

    api.add_resource(BotPresetsResource, "/api/v1/config/bots-presets")
    api.add_resource(BotPresetResource, "/api/v1/config/bots-presets/<string:preset_id>")

    api.add_resource(StatesResource, "/api/v1/config/state-definitions")
    api.add_resource(StateResource, "/api/v1/config/state-definitions/<int:state_id>")
    api.add_resource(StateEntityTypesResource, "/api/v1/config/state-entity-types")
    api.add_resource(StateEntityTypeResource, "/api/v1/config/state-entity-types/<int:state_entity_type_id>")
    api.add_resource(GlossaryEntriesResource, "/api/v1/config/glossary")
    api.add_resource(GlossaryEntryResource, "/api/v1/config/glossary/<int:entry_id>")
    api.add_resource(TagsResource, "/api/v1/config/tags")
    api.add_resource(TagResource, "/api/v1/config/tags/<int:tag_id>")
    api.add_resource(TagEntityTypesResource, "/api/v1/config/tag-entity-types")
    api.add_resource(TagEntityTypeResource, "/api/v1/config/tag-entity-types/<int:tag_entity_type_id>")

    Permission.add("CONFIG_ACCESS", "Configuration access", "Access to Configuration module")

    Permission.add("CONFIG_ORGANIZATION_ACCESS", "Config organizations access", "Access to attributes configuration")
    Permission.add("CONFIG_ORGANIZATION_CREATE", "Config organization create", "Create organization configuration")
    Permission.add("CONFIG_ORGANIZATION_UPDATE", "Config organization update", "Update organization configuration")
    Permission.add("CONFIG_ORGANIZATION_DELETE", "Config organization delete", "Delete organization configuration")

    Permission.add("CONFIG_USER_ACCESS", "Config users access", "Access to users configuration")
    Permission.add("CONFIG_USER_CREATE", "Config user create", "Create user configuration")
    Permission.add("CONFIG_USER_UPDATE", "Config user update", "Update user configuration")
    Permission.add("CONFIG_USER_DELETE", "Config user delete", "Delete user configuration")

    Permission.add("CONFIG_API_KEY_ACCESS", "Config API keys access", "Access to the API keys of all users")
    Permission.add("CONFIG_API_KEY_CREATE", "Config API key create", "Create API keys for any user")
    Permission.add("CONFIG_API_KEY_UPDATE", "Config API key update", "Rename, enable, disable and limit API keys of any user")
    Permission.add("CONFIG_API_KEY_DELETE", "Config API key delete", "Delete API keys of any user")
    Permission.add("MY_API_KEYS_MANAGE", "Own API keys", "Create and manage own API keys")

    Permission.add("CONFIG_ROLE_ACCESS", "Config roles access", "Access to roles configuration")
    Permission.add("CONFIG_ROLE_CREATE", "Config role create", "Create role configuration")
    Permission.add("CONFIG_ROLE_UPDATE", "Config role update", "Update role configuration")
    Permission.add("CONFIG_ROLE_DELETE", "Config role delete", "Delete role configuration")

    Permission.add("CONFIG_ACL_ACCESS", "Config acls access", "Access to acls configuration")
    Permission.add("CONFIG_ACL_CREATE", "Config acl create", "Create acl configuration")
    Permission.add("CONFIG_ACL_UPDATE", "Config acl update", "Update acl configuration")
    Permission.add("CONFIG_ACL_DELETE", "Config acl delete", "Delete acl configuration")

    Permission.add("CONFIG_PRODUCT_FORMAT_ACCESS", "Config product formats access", "Access to product formats configuration")
    Permission.add("CONFIG_PRODUCT_FORMAT_CREATE", "Config product format create", "Create product format configuration")
    Permission.add("CONFIG_PRODUCT_FORMAT_UPDATE", "Config product format update", "Update product format configuration")
    Permission.add("CONFIG_PRODUCT_FORMAT_DELETE", "Config product format delete", "Delete product format configuration")
    Permission.add("CONFIG_PRODUCT_PRESET_ACCESS", "Config product presets access", "Access to product presets configuration")
    Permission.add("CONFIG_PRODUCT_PRESET_CREATE", "Config product preset create", "Create product preset configuration")
    Permission.add("CONFIG_PRODUCT_PRESET_UPDATE", "Config product preset update", "Update product preset configuration")
    Permission.add("CONFIG_PRODUCT_PRESET_DELETE", "Config product preset delete", "Delete product preset configuration")

    Permission.add("CONFIG_ATTRIBUTE_ACCESS", "Config attributes access", "Access to attributes configuration")
    Permission.add("CONFIG_ATTRIBUTE_CREATE", "Config attribute create", "Create attribute configuration")
    Permission.add("CONFIG_ATTRIBUTE_UPDATE", "Config attribute update", "Update attribute configuration")
    Permission.add("CONFIG_ATTRIBUTE_DELETE", "Config attribute delete", "Delete attribute configuration")

    Permission.add("CONFIG_REPORT_TYPE_ACCESS", "Config report item types access", "Access to report item types configuration")
    Permission.add("CONFIG_REPORT_TYPE_CREATE", "Config report item type create", "Create report item type configuration")
    Permission.add("CONFIG_REPORT_TYPE_UPDATE", "Config report item type update", "Update report item type configuration")
    Permission.add("CONFIG_REPORT_TYPE_DELETE", "Config report item type delete", "Delete report item type configuration")

    Permission.add("CONFIG_SETTINGS_ACCESS", "Config settings access", "Access to settings configuration")
    Permission.add("CONFIG_SETTINGS_CREATE", "Config setting create", "Create setting configuration")
    Permission.add("CONFIG_SETTINGS_UPDATE", "Config setting update", "Update setting configuration")
    Permission.add("CONFIG_SETTINGS_DELETE", "Config setting delete", "Delete setting configuration")

    Permission.add("CONFIG_WORD_LIST_ACCESS", "Config word lists access", "Access to word lists configuration")
    Permission.add("CONFIG_WORD_LIST_CREATE", "Config word list create", "Create word list configuration")
    Permission.add("CONFIG_WORD_LIST_UPDATE", "Config word list update", "Update word list configuration")
    Permission.add("CONFIG_WORD_LIST_DELETE", "Config word list delete", "Delete word list configuration")

    Permission.add("CONFIG_AI_ACCESS", "Config AI access", "Access to AI configuration")
    Permission.add("CONFIG_AI_CREATE", "Config AI create", "Create AI configuration")
    Permission.add("CONFIG_AI_UPDATE", "Config AI update", "Update AI configuration")
    Permission.add("CONFIG_AI_DELETE", "Config AI delete", "Delete AI configuration")

    Permission.add("CONFIG_AUTH_PROVIDER_ACCESS", "Config auth providers access", "Access to authentication providers configuration")
    Permission.add("CONFIG_AUTH_PROVIDER_CREATE", "Config auth provider create", "Create authentication provider configuration")
    Permission.add("CONFIG_AUTH_PROVIDER_UPDATE", "Config auth provider update", "Update authentication provider configuration")
    Permission.add("CONFIG_AUTH_PROVIDER_DELETE", "Config auth provider delete", "Delete authentication provider configuration")

    Permission.add("CONFIG_DATA_PROVIDER_ACCESS", "Config data provider access", "Access to data provider configuration")
    Permission.add("CONFIG_DATA_PROVIDER_CREATE", "Config data provider create", "Create data provider configuration")
    Permission.add("CONFIG_DATA_PROVIDER_UPDATE", "Config data provider update", "Update data provider configuration")
    Permission.add("CONFIG_DATA_PROVIDER_DELETE", "Config data provider delete", "Delete data provider configuration")

    Permission.add("CONFIG_COLLECTORS_NODE_ACCESS", "Config collectors nodes access", "Access to collectors nodes configuration")
    Permission.add("CONFIG_COLLECTORS_NODE_CREATE", "Config collectors node create", "Create collectors node configuration")
    Permission.add("CONFIG_COLLECTORS_NODE_UPDATE", "Config collectors node update", "Update collectors node configuration")
    Permission.add("CONFIG_COLLECTORS_NODE_DELETE", "Config collectors node delete", "Delete collectors node configuration")

    Permission.add("CONFIG_OSINT_SOURCE_ACCESS", "Config OSINT source access", "Access to OSINT sources configuration")
    Permission.add("CONFIG_OSINT_SOURCE_CREATE", "Config OSINT source create", "Create OSINT source configuration")
    Permission.add("CONFIG_OSINT_SOURCE_UPDATE", "Config OSINT source update", "Update OSINT source configuration")
    Permission.add("CONFIG_OSINT_SOURCE_DELETE", "Config OSINT source delete", "Delete OSINT source configuration")

    Permission.add("CONFIG_OSINT_SOURCE_GROUP_ACCESS", "Config OSINT source group access", "Access to OSINT sources groups configuration")
    Permission.add("CONFIG_OSINT_SOURCE_GROUP_CREATE", "Config OSINT source group create", "Create OSINT source group configuration")
    Permission.add("CONFIG_OSINT_SOURCE_GROUP_UPDATE", "Config OSINT source group update", "Update OSINT source group configuration")
    Permission.add("CONFIG_OSINT_SOURCE_GROUP_DELETE", "Config OSINT source group delete", "Delete OSINT source group configuration")

    Permission.add("CONFIG_REMOTE_ACCESS_ACCESS", "Config remote access access", "Access to remote access configuration")
    Permission.add("CONFIG_REMOTE_ACCESS_CREATE", "Config remote access create", "Create remote access configuration")
    Permission.add("CONFIG_REMOTE_ACCESS_UPDATE", "Config remote access update", "Update remote access configuration")
    Permission.add("CONFIG_REMOTE_ACCESS_DELETE", "Config remote access delete", "Delete remote access configuration")

    Permission.add("CONFIG_PUBLIC_WEB_NODE_ACCESS", "Config public-web nodes access", "Access to public-web nodes configuration")
    Permission.add("CONFIG_PUBLIC_WEB_NODE_CREATE", "Config public-web node create", "Create public-web node configuration")
    Permission.add("CONFIG_PUBLIC_WEB_NODE_UPDATE", "Config public-web node update", "Update public-web node configuration")
    Permission.add("CONFIG_PUBLIC_WEB_NODE_DELETE", "Config public-web node delete", "Delete public-web node configuration")

    Permission.add("CONFIG_TRAEFIK_ACCESS", "Config routing and TLS access", "Access to routing and TLS configuration")
    Permission.add("CONFIG_TRAEFIK_UPDATE", "Config routing and TLS update", "Update routing and TLS configuration")

    Permission.add("CONFIG_NOTIFICATIONS_ACCESS", "Config notifications access", "Access to notification channels and their delivery log")
    Permission.add("CONFIG_NOTIFICATIONS_UPDATE", "Config notifications update", "Update notification channels and retry deliveries")

    Permission.add("CONFIG_REMOTE_NODE_ACCESS", "Config remote nodes access", "Access to remote nodes configuration")
    Permission.add("CONFIG_REMOTE_NODE_CREATE", "Config remote node create", "Create remote node configuration")
    Permission.add("CONFIG_REMOTE_NODE_UPDATE", "Config remote node update", "Update remote node configuration")
    Permission.add("CONFIG_REMOTE_NODE_DELETE", "Config remote node delete", "Delete remote node configuration")

    Permission.add("CONFIG_PRESENTERS_NODE_ACCESS", "Config presenters nodes access", "Access to presenters nodes configuration")
    Permission.add("CONFIG_PRESENTERS_NODE_CREATE", "Config presenters node create", "Create presenters node configuration")
    Permission.add("CONFIG_PRESENTERS_NODE_UPDATE", "Config presenters node update", "Update presenters node configuration")
    Permission.add("CONFIG_PRESENTERS_NODE_DELETE", "Config presenters node delete", "Delete presenters node configuration")

    Permission.add("CONFIG_PUBLISHERS_NODE_ACCESS", "Config publishers nodes access", "Access to publishers nodes configuration")
    Permission.add("CONFIG_PUBLISHERS_NODE_CREATE", "Config publishers node create", "Create publishers node configuration")
    Permission.add("CONFIG_PUBLISHERS_NODE_UPDATE", "Config publishers node update", "Update publishers node configuration")
    Permission.add("CONFIG_PUBLISHERS_NODE_DELETE", "Config publishers node delete", "Delete publishers node configuration")

    Permission.add("CONFIG_PUBLISHING_CHANNEL_ACCESS", "Config publishing channels access", "Access to publishing channels configuration")
    Permission.add("CONFIG_PUBLISHING_CHANNEL_CREATE", "Config publishing channel create", "Create publishing channel configuration")
    Permission.add("CONFIG_PUBLISHING_CHANNEL_UPDATE", "Config publishing channel update", "Update publishing channel configuration")
    Permission.add("CONFIG_PUBLISHING_CHANNEL_DELETE", "Config publishing channel delete", "Delete publishing channel configuration")

    Permission.add("CONFIG_BOTS_NODE_ACCESS", "Config bots nodes access", "Access to bots nodes configuration")
    Permission.add("CONFIG_BOTS_NODE_CREATE", "Config bots node create", "Create bots node configuration")
    Permission.add("CONFIG_BOTS_NODE_UPDATE", "Config bots node update", "Update bots node configuration")
    Permission.add("CONFIG_BOTS_NODE_DELETE", "Config bots node delete", "Delete bots node configuration")

    Permission.add("CONFIG_BOT_PRESET_ACCESS", "Config bot presets access", "Access to bot presets configuration")
    Permission.add("CONFIG_BOT_PRESET_CREATE", "Config bot preset create", "Create bot preset configuration")
    Permission.add("CONFIG_BOT_PRESET_UPDATE", "Config bot preset update", "Update bot preset configuration")
    Permission.add("CONFIG_BOT_PRESET_DELETE", "Config bot preset delete", "Delete bot preset configuration")
