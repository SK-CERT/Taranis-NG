"""This module provides methods for interacting with the Taranis-NG API."""

import os
import urllib.parse
from http import HTTPStatus
from pathlib import Path

import requests
from config import Config
from shared.log_manager import logger


def read_collector_config_id() -> str | tuple[dict, HTTPStatus]:
    """Read the collector configuration ID.

    Returns:
        str | tuple[dict, HTTPStatus]: The ID, or the error answer when it cannot be read.
    """
    config_file = os.getenv("COLLECTOR_CONFIG_FILE")

    if not config_file:
        msg = "COLLECTOR_CONFIG_FILE is not configured"
        logger.error(msg)
        return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR

    try:
        collector_id = Path(config_file).read_text(encoding="utf-8").strip()
    except OSError as ex:
        msg = "Cannot read collector config file. Try re-saving the Collector in the application"
        logger.exception(f"{msg}: {ex}")
        return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR

    if not collector_id:
        msg = "Collector configuration ID is empty"
        logger.error(msg)
        return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR

    return collector_id


# What core answers a path or a method it has no route for.
NO_SUCH_ROUTE = (HTTPStatus.NOT_FOUND, HTTPStatus.METHOD_NOT_ALLOWED)
# How much of core's own reason goes into a log line.
MAX_REASON = 300


def _refusal(response: requests.Response) -> str:
    """Why core did not accept a call, for the log: the status, and the reason core gives.

    A core of another version has other routes for the node (they are not versioned: core and its
    collectors nodes are upgraded together), and answers 404 or 405 without a reason of its own.
    That case is named, as nothing else on the node points at it.

    Args:
        response: Core's answer.

    Returns:
        str: E.g. ``HTTP 403 (News items for OSINT sources this node does not collect)``.
    """
    try:
        body = response.json()
    except ValueError:
        body = None
    reason = str(body.get("error") or "") if isinstance(body, dict) else ""
    if reason:
        return f"HTTP {int(response.status_code)} ({reason[:MAX_REASON]})"
    if response.status_code in NO_SUCH_ROUTE:
        return (
            f"HTTP {int(response.status_code)}: core has no such route, so core is of another version than this collectors node "
            "(upgrade them together)"
        )
    return f"HTTP {int(response.status_code)}"


class CoreApi:
    """The CoreApi class provides methods for interacting with the Taranis-NG API."""

    api_url = os.getenv("TARANIS_NG_CORE_URL")
    api_url = api_url.removesuffix("/")
    headers = {"Authorization": f"ApiKey {Config.API_KEY}"}  # noqa: RUF012
    ADD_NEWS_ITEMS_TIMEOUT = 30

    @classmethod
    def get_osint_sources(cls, collector_type: str) -> tuple[dict, HTTPStatus]:
        """Retrieve the OSINT sources for a given collector type.

        Args:
            collector_type (str): The type of collector.

        Returns:
            tuple: A tuple containing the JSON response and the HTTP status code.
        """
        collector_id = read_collector_config_id()
        if isinstance(collector_id, tuple):
            return collector_id

        try:
            response = requests.get(
                f"{cls.api_url}/api/v1/collectors/{urllib.parse.quote(collector_id)}/osint-sources"
                f"?collector_type={urllib.parse.quote(collector_type)}",
                headers=cls.headers,
                timeout=30,
            )
            return response.json(), response.status_code
        except Exception as ex:
            msg = "Get OSINT sources failed"
            logger.exception(f"{msg}: {ex}")
            return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR

    @classmethod
    def get_attribute_extraction_rules(cls) -> tuple[dict, HTTPStatus]:
        """Retrieve the enabled attribute extraction rules.

        Core leaves disabled rules out, so an empty list here simply means nothing is extracted.

        Returns:
            tuple: The JSON response and the HTTP status code.
        """
        collector_id = read_collector_config_id()
        if isinstance(collector_id, tuple):
            return collector_id

        try:
            response = requests.get(
                f"{cls.api_url}/api/v1/collectors/{urllib.parse.quote(collector_id)}/attribute-extraction-rules",
                headers=cls.headers,
                timeout=30,
            )
            return response.json(), response.status_code
        except Exception as ex:
            msg = "Get attribute extraction rules failed"
            logger.exception(f"{msg}: {ex}")
            return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR

    @classmethod
    def update_collector_status(cls) -> tuple[dict, HTTPStatus]:
        """Update the status of the collector.

        This method retrieves the collector ID from the environment variable COLLECTOR_CONFIG_FILE,
        reads the collector config file, and sends a GET request to the API endpoint to update the
        collector status.

        Returns:
            tuple: A tuple containing the JSON response and the HTTP status code.
        """
        collector_id = read_collector_config_id()
        if isinstance(collector_id, tuple):
            return collector_id

        try:
            response = requests.get(f"{cls.api_url}/api/v1/collectors/{urllib.parse.quote(collector_id)}", headers=cls.headers, timeout=30)
            return response.json(), response.status_code
        except Exception as ex:
            msg = "Update collector status failed"
            logger.exception(f"{msg}: {ex}")
            return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR

    @classmethod
    def is_live(cls, show_error: bool = True) -> tuple[dict, HTTPStatus]:
        """Is alive.

        Returns:
            tuple: A tuple containing the JSON response and the HTTP status code.
        """
        msg = "Is CORE alive failed"
        try:
            response = requests.get(
                f"{cls.api_url}/api/v1/isalive",
                headers=cls.headers,
                timeout=10,
            )
        except Exception as ex:
            if show_error:
                logger.exception(f"{msg}: {ex}")
            return {"error": f"{msg}: {ex}"}, HTTPStatus.INTERNAL_SERVER_ERROR
        try:
            return response.json(), response.status_code
        except ValueError:
            # Not core answering but something in front of it - typically Traefik's plain-text
            # 404 for a path it does not route. Its status is the clue, so it is kept; a 200
            # that is not core's JSON still never counts as alive.
            status_code = HTTPStatus.BAD_GATEWAY if response.status_code == HTTPStatus.OK else response.status_code
            if show_error:
                logger.error(f"{msg}: HTTP {response.status_code} with a non-JSON body")
            return {"error": f"{msg}: non-JSON answer {response.text[:100]!r}"}, status_code

    @classmethod
    def update_sources_schedule(cls, next_run_by_source: dict) -> tuple[dict, HTTPStatus]:
        """Report when each source is next due to be collected.

        Args:
            next_run_by_source (dict): Source id to ISO 8601 timestamp.

        Returns:
            tuple: A tuple containing the JSON response and the HTTP status code.
        """
        collector_id = read_collector_config_id()
        if isinstance(collector_id, tuple):
            return collector_id

        try:
            response = requests.post(
                f"{cls.api_url}/api/v1/collectors/{urllib.parse.quote(collector_id)}/schedule",
                json=next_run_by_source,
                headers=cls.headers,
                timeout=30,
            )
            return response.json(), response.status_code
        except Exception as ex:
            msg = "Update sources schedule failed"
            logger.exception(f"{msg}: {ex}")
            return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR

    @classmethod
    def update_source_last_attempt(cls, source_id: str) -> tuple[dict, HTTPStatus]:
        """Update OSINT source's "last attempted" record with current datetime.

        Args:
            source_id (str): The ID of the source.

        Returns:
            tuple: A tuple containing the JSON response and the HTTP status code.
        """
        collector_id = read_collector_config_id()
        if isinstance(collector_id, tuple):
            return collector_id

        try:
            response = requests.get(
                f"{cls.api_url}/api/v1/collectors/{urllib.parse.quote(collector_id)}/osint-sources/{urllib.parse.quote(source_id)}/attempt",
                headers=cls.headers,
                timeout=30,
            )
            return response.json(), response.status_code
        except Exception as ex:
            msg = "Update collector last attemt failed"
            logger.exception(f"{msg}: {ex}")
            return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR

    @classmethod
    def update_source_last_error_message(cls, source_id: str, error_message: str | None) -> tuple[dict, HTTPStatus]:
        """Update OSINT source's "last error message" record with current one.

        Args:
            source_id (str): The ID of the source.
            error_message (str | None): The error message to update, if any.

        Returns:
            tuple: A tuple containing the JSON response and the HTTP status code.
        """
        collector_id = read_collector_config_id()
        if isinstance(collector_id, tuple):
            return collector_id

        try:
            encoded_message = f"?message={urllib.parse.quote(error_message)}" if error_message else ""
            url = (
                f"{cls.api_url}/api/v1/"
                f"collectors/{urllib.parse.quote(collector_id)}/"
                f"osint-sources/{urllib.parse.quote(source_id)}/"
                f"error_message{encoded_message}"
            )
            response = requests.get(url, headers=cls.headers, timeout=30)
            return response.json(), response.status_code
        except Exception as ex:
            msg = "Update collector last error message failed"
            logger.exception(f"{msg}: {ex}")
            return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR

    @classmethod
    def add_news_items(cls, news_items: list) -> tuple[dict, HTTPStatus]:
        """Add news items to the collector.

        This method sends a POST request to the API endpoint for adding news items to the collector.

        Args:
            news_items (list): A list of news items to be added.

        Returns:
            int: The HTTP status code of the response, or an error tuple when the request
                failed - with HTTPStatus.GATEWAY_TIMEOUT when core did not answer in time.
        """
        collector_id = read_collector_config_id()
        if isinstance(collector_id, tuple):
            return collector_id

        try:
            response = requests.post(
                f"{cls.api_url}/api/v1/collectors/{urllib.parse.quote(collector_id)}/news-items",
                json=news_items,
                headers=cls.headers,
                timeout=cls.ADD_NEWS_ITEMS_TIMEOUT,
            )
            if response.status_code != HTTPStatus.OK:
                # Core stored none of them, and most collectors do not look at this answer: it
                # is said here, or nothing on the node would show that the items were lost.
                logger.error(f"Core did not take {len(news_items)} news item(s): {_refusal(response)}")
        except requests.exceptions.Timeout:
            # Core carries on after the client gives up, and usually stores the items anyway:
            # this is not a rejection, and a traceback would only point away from core.
            msg = "Add news items timed out"
            logger.warning(f"{msg}: core did not answer within {cls.ADD_NEWS_ITEMS_TIMEOUT} seconds and may still store them")
            return {"error": msg}, HTTPStatus.GATEWAY_TIMEOUT
        except Exception as ex:
            msg = "Add news items failed"
            logger.exception(f"{msg}: {ex}")
            return {"error": msg}, HTTPStatus.INTERNAL_SERVER_ERROR
        return response.status_code
