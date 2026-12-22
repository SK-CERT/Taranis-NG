"""Cache manager module for Redis operations."""

import os

import redis
from redis.backoff import NoBackoff
from redis.retry import Retry

REDIS_URL = os.getenv("REDIS_URL", "redis://redis")

# Redis client for caching (works across multiple workers/processes)
redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=False)

# For the open live-update streams (see sse.sse.Subscription), each of which holds a connection for
# as long as it lasts. A pool of their own, so that many open browsers leave the other users of
# Redis their connections, and as large as the number of clients a gunicorn worker serves at once.
# Without retries: a subscription that is quietly made again has missed events.
subscriber_client = redis.Redis.from_url(REDIS_URL, decode_responses=False, max_connections=1000, retry=Retry(NoBackoff(), 0))


def initialize(app: object) -> None:
    """Initialize the Redis cache with the given Flask application.

    This function can be used to perform any Redis-specific initialization
    if needed in the future.

    Args:
        app (Flask): The Flask application instance.
    """
    # Redis client is already initialized at module level
    # This function is here for consistency with other managers
