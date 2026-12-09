"""Remote manager, Server-Sent Events (SSE) handling."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import Flask

import json
import threading
import time
from http import HTTPStatus

import requests
import sseclient
from managers import sse_manager
from managers.db_manager import db
from managers.log_manager import logger
from model.news_item import NewsItemAggregate
from model.remote import RemoteNode
from model.report_item import ReportItem
from remote.remote_api import RemoteApi

event_handlers = {}


class EventThread(threading.Thread):
    """Thread to handle Server-Sent Events (SSE) from a remote node."""

    app = None

    def __init__(self, remote_node: RemoteNode, event_handler: threading.Event) -> None:
        """Initialize the EventThread.

        Args:
            remote_node (RemoteNode): The remote node to connect to.
            event_handler (threading.Event): The event handler to manage thread events.
        """
        threading.Thread.__init__(self)
        self.remote_node = remote_node
        self.event_handler = event_handler

    def run(self) -> None:
        """Run the thread to listen for SSE events and handle them accordingly."""
        attempt = 1
        retries = 3
        while not self.event_handler.is_set() and attempt <= retries:
            try:
                response = requests.get(
                    self.remote_node.events_url + "?channel=remote",
                    headers={
                        "Authorization": f"ApiKey {self.remote_node.api_key}",
                    },
                    stream=True,
                    timeout=30,
                )
                if response.status_code != HTTPStatus.OK:
                    response_text = ""
                    if response is not None and response.text:
                        response_text = " ".join(response.text.strip().splitlines())[:200]
                    logger.error(
                        f"SSE connection to '{self.remote_node.events_url}' failed, Code: {response.status_code}, Response: {response_text}",
                    )
                    return
                client = sseclient.SSEClient(response)
                for event in client.events():
                    if self.event_handler.is_set():
                        return
                    try:
                        data = json.loads(event.data)
                        logger.debug(f"SSE event received: {event.event}, data: {data}")
                        if event.event == "remote_access_disconnect":
                            if self.remote_node.event_id in data:
                                with EventThread.app.app_context():
                                    self.remote_node.disconnect()
                                return

                        elif (
                            event.event == "remote_access_news_items_updated"
                            and self.remote_node.sync_news_items
                            and self.remote_node.osint_source_group_id is not None
                            and self.remote_node.event_id in data
                        ):
                            data, status_code = RemoteApi(self.remote_node.remote_url, self.remote_node.api_key).get_news_items()
                            if status_code == HTTPStatus.OK:
                                with EventThread.app.app_context():
                                    # print("NEWS", data["news_items"], flush=True)
                                    NewsItemAggregate.add_remote_news_items(
                                        data["news_items"],
                                        self.remote_node,
                                        self.remote_node.osint_source_group_id,
                                    )

                                RemoteApi(self.remote_node.remote_url, self.remote_node.api_key).confirm_news_items_sync(
                                    {"last_sync_time": data["last_sync_time"]},
                                )

                                with EventThread.app.app_context():
                                    sse_manager.sse_manager.news_items_updated()
                            else:
                                logger.error(f"Get remote news items failed. Code: {status_code}")

                        elif (
                            event.event == "remote_access_report_items_updated"
                            and self.remote_node.sync_report_items
                            and self.remote_node.event_id in data
                        ):
                            data, status_code = RemoteApi(self.remote_node.remote_url, self.remote_node.api_key).get_report_items()
                            if status_code == HTTPStatus.OK:
                                with EventThread.app.app_context():
                                    ReportItem.add_remote_report_items(data["report_items"], self.remote_node.name)

                                RemoteApi(self.remote_node.remote_url, self.remote_node.api_key).confirm_report_items_sync(
                                    {"last_sync_time": data["last_sync_time"]},
                                )

                                with EventThread.app.app_context():
                                    sse_manager.sse_manager.report_items_updated()
                            else:
                                logger.error(f"Get remote report items failed. Code: {status_code}")

                    except Exception as ex:
                        logger.exception(f"SSE processing failed: {ex}")

            except Exception as ex:
                logger.warning(f"Waiting for connection to SSE: {ex}. Attempt {attempt} of {retries}.")

            time.sleep(5)
            attempt += 1

        logger.error("Could not connect to SSE.")


def connect_to_events(remote_node: RemoteNode) -> None:
    """Connect to SSE events for a given remote node.

    Args:
        remote_node (RemoteNode): The remote node to connect to.
    """
    event_handler = threading.Event()
    event_thread = EventThread(remote_node, event_handler)
    event_handlers[remote_node.id] = event_handler
    event_thread.start()


def disconnect_from_events(remote_node: RemoteNode) -> None:
    """Disconnect from SSE events for a given remote node.

    Args:
        remote_node (RemoteNode): The remote node to disconnect from.
    """
    if remote_node.id in event_handlers:
        event_handlers[remote_node.id].set()


def connect_to_node(node_id: int) -> tuple[dict, HTTPStatus]:
    """Connect to a remote node by its ID.

    Args:
        node_id (int): The ID of the remote node to connect to.

    Returns:
        tuple: A tuple containing the access information and status code.
    """
    remote_node = RemoteNode.find(node_id)
    access_info, status_code = RemoteApi(remote_node.remote_url, remote_node.api_key).connect()
    if status_code == HTTPStatus.OK:
        remote_node.connect(access_info)
        connect_to_events(remote_node)
    else:
        logger.error(f"Connect to remote node failed, Code: {status_code}. Response: {access_info}")
        remote_node.disconnect()
        disconnect_from_events(remote_node)

    return access_info, status_code


def set_node_enabled(node_id: int, *, enabled: bool) -> bool:
    """Switch a remote node without rewriting its connection and sync settings.

    Args:
        node_id (int): ID of the remote node to switch.
        enabled (bool): Whether the remote node is enabled.

    Returns:
        (bool): False when the node does not exist.
    """
    remote_node = RemoteNode.find(node_id)
    if remote_node is None:
        return False
    remote_node.enabled = enabled
    if not enabled:
        remote_node.event_id = None
    db.session.commit()
    return True


def disconnect_from_node(node_id: int) -> None:
    """Disconnect from a remote node by its ID.

    Args:
        node_id (int): The ID of the remote node to disconnect from.
    """
    remote_node = RemoteNode.find(node_id)
    if remote_node is None:
        return
    disconnect_from_events(remote_node)
    if remote_node.remote_url and remote_node.api_key:
        RemoteApi(remote_node.remote_url, remote_node.api_key).disconnect()


def initialize(app: Flask) -> None:
    """Initialize the remote manager with the given application context.

    Args:
        app: The application context to use.
    """
    EventThread.app = app
    remote_nodes, _count = RemoteNode.get(None)
    for remote_node in remote_nodes:
        if remote_node.enabled:
            connect_to_node(remote_node.id)
