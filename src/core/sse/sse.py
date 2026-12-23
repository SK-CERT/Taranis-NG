"""Live-update events between core's processes, through Redis publish/subscribe.

An event is published by whichever process made the change - a gunicorn worker, the scheduler -
and every open stream (see api.sse) subscribes to all of them.

Every container on the compose network reaches Redis, also those that handle untrusted content.
So an event travels encrypted with core's own key: nobody else can read one, and what nobody but
core could have sent is the only thing a stream passes on.
"""

import json

from managers import crypto_manager
from managers.cache_manager import redis_client, subscriber_client
from managers.log_manager import logger

CHANNEL = "taranis-ng:sse"

# The most bytes one event may take. Each event is sent to every open stream, and carries ids to
# read again through the API, not content: a longer one is a mistake where it was published.
MAX_EVENT_BYTES = 8192

# An event older than this many seconds is not passed on. It arrives at once, so an old one was
# recorded and sent again by somebody else.
MAX_EVENT_AGE = 300


class SSE:
    """Server-Sent Events (SSE) class for publishing events."""

    def publish(self, data: dict | list, event: str, channel: str | None = None) -> None:  # noqa: ARG002 - one stream carries every channel
        """Publish data to the SSE channel.

        An event over MAX_EVENT_BYTES is not sent: it is logged and dropped.

        Args:
            data (dict): The data to be published.
            event (str): The event name.
            channel (str, optional): The channel name. Defaults to None.
        """
        message = self.format_sse(data, event)
        size = len(message.encode("utf-8"))
        if size > MAX_EVENT_BYTES:
            # Without the data: it is what is too long.
            logger.error(f"SSE: event '{event}' not sent: {size} bytes, the limit is {MAX_EVENT_BYTES}")
            return
        logger.debug(f"SSE: publish event: {event}, data: {data}")
        try:
            redis_client.publish(CHANNEL, crypto_manager.encrypt(message))
        except Exception as error:
            logger.exception(f"SSE: Error sending publish data: {error}")

    @staticmethod
    def format_sse(data: dict | list, event: str | None = None) -> str:
        """Format the data for SSE.

        Args:
            data (dict): The data to be formatted.
            event (str, optional): The event name. Defaults to None.

        Returns:
            str: The formatted SSE message.
        """
        return json.dumps({"event": event, "data": data})


class Subscription:
    """The events published from now on, for one open stream.

    Holds a Redis connection until it is closed. A lost connection is an error of next_event and
    not repaired here: the events in between are gone, so the stream has to end for its client to
    connect again and read anew what it shows.
    """

    def __init__(self) -> None:
        """Subscribe to the events; fails when Redis cannot be reached."""
        self._pubsub = subscriber_client.pubsub()
        self._pubsub.subscribe(CHANNEL)

    def next_event(self, timeout: float) -> dict | None:
        """Wait for the next event.

        Args:
            timeout (float): The most seconds to wait.

        Returns:
            dict | None: The event's name as "event" and its data as "data", or None when there is
                none: nothing came in time, Redis confirmed the subscription (always the first
                answer), or something came that core did not send.
        """
        message = self._pubsub.get_message(timeout=timeout)
        if message is None or message["type"] != "message":
            return None
        text = crypto_manager.decrypt_recent(message["data"], MAX_EVENT_AGE)
        if text is None:
            logger.warning("SSE: ignoring a message on the event channel that core did not send")
            return None
        return json.loads(text)

    def close(self) -> None:
        """Give the Redis connection back."""
        self._pubsub.close()
