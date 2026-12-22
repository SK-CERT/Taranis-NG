"""Remote manager, Server-Sent Events (SSE) handling."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import Flask

import json
import threading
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

# A connection that fails is tried again after this many seconds, then after twice as long each
# time, up to the cap: a peer restarting behind its proxy is back within seconds, and one that
# stays away is asked every five minutes for as long as its node is enabled.
RETRY_DELAY_SECONDS = 5
MAX_RETRY_DELAY_SECONDS = 300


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
        # Read here, where the node's session is open; the thread reads the node again itself.
        self.node_id = remote_node.id
        self.event_handler = event_handler

    def _enabled_node(self) -> RemoteNode | None:
        """The node as it is stored now, or None when it was deleted, switched off or disconnected.

        Read before every connection, in a session of this thread. The object the listener was
        started with belongs to the session of whoever started it: once that session commits
        again and closes, its values cannot be read any more, and every later connection would
        fail on it. Reading it again also ends the listener with its node, and gives a listener
        that lives for weeks the URL, key and event id as they are now.

        Returns:
            RemoteNode | None: The node, detached with its values loaded, or None.
        """
        with EventThread.app.app_context():
            node = RemoteNode.find(self.node_id)
            # Without an event id the node is not connected (the peer disconnected it, or the
            # connection was never made): no event could be told to be meant for it.
            if node is None or not node.enabled or not node.event_id:
                return None
            # Read by this thread long after this application context is gone.
            db.session.expunge(node)
            return node

    def run(self) -> None:
        """Run the thread to listen for SSE events and handle them accordingly.

        The listener lasts as long as its node is enabled: a connection that cannot be made, an
        answer other than 200 and a stream that drops are tried again, after a wait that grows up
        to MAX_RETRY_DELAY_SECONDS. It ends when it is told to (``event_handler``), when the peer
        disconnects the node, and when the node was deleted or switched off.
        """
        # The wait before the next connection; none before the first.
        delay = 0
        while not self.event_handler.wait(delay):
            # What a failure of this connection will wait: twice the last wait, within the two bounds.
            delay = min(max(delay * 2, RETRY_DELAY_SECONDS), MAX_RETRY_DELAY_SECONDS)
            try:
                node = self._enabled_node()
                if node is None:
                    logger.info(f"SSE listener of remote node {self.node_id} ends: the node was deleted, disabled or disconnected.")
                    return
                self.remote_node = node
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
                    # Not the end of the listener: a peer restarting behind its proxy answers
                    # 502 or 503 for a moment.
                    continue
                # Connected: whatever ends this stream is a new failure, tried again after the short wait.
                delay = RETRY_DELAY_SECONDS
                client = sseclient.SSEClient(response)
                for event in client.events():
                    # Told to stop while the stream was open (the peer sends a heartbeat every few seconds).
                    if self.event_handler.is_set():
                        return
                    try:
                        data = json.loads(event.data)
                        logger.debug(f"SSE event received: {event.event}, data: {data}")
                        if event.event == "remote_access_disconnect":
                            if self.remote_node.event_id in data:
                                with EventThread.app.app_context():
                                    # The stored node: this thread's copy belongs to no session.
                                    stored_node = RemoteNode.find(self.node_id)
                                    if stored_node is not None:
                                        stored_node.disconnect()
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
                logger.warning(f"Waiting for connection to SSE: {ex}. Next attempt in {delay} seconds.")

        logger.info(f"SSE listener of remote node {self.node_id} was stopped.")


def connect_to_events(remote_node: RemoteNode) -> None:
    """Connect to SSE events for a given remote node.

    Args:
        remote_node (RemoteNode): The remote node to connect to.
    """
    event_handler = threading.Event()
    event_thread = EventThread(remote_node, event_handler)
    # One listener a node: connecting again replaces the listener, which no longer ends by itself
    # and would handle every event a second time.
    disconnect_from_events(remote_node)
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
    if remote_node is None:
        return {"error": "Remote node not found"}, HTTPStatus.NOT_FOUND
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
    # The node is switched off or deleted: its listener in this process ends now, not when its
    # stream next drops.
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
