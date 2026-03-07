"""Redis cache utility for DutyGuard (T073).

Provides async get/set with JSON serialisation and configurable TTL.
Gracefully degrades to no-cache when Redis is unavailable.
"""

from __future__ import annotations

import json
import logging
from typing import Any

try:
    import redis.asyncio as aioredis
except ImportError:  # pragma: no cover
    import redis as aioredis  # type: ignore[no-redef]

from src.config import get_settings

logger = logging.getLogger(__name__)

_pool: aioredis.Redis | None = None


def _get_client() -> aioredis.Redis:
    """Lazy-create a shared Redis connection pool."""
    global _pool
    if _pool is None:
        settings = get_settings()
        _pool = aioredis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=2,
        )
    return _pool


async def cache_get(key: str) -> Any | None:
    """Return cached JSON value or None on miss / error."""
    try:
        client = _get_client()
        raw = await client.get(key)
        if raw is not None:
            return json.loads(raw)
    except Exception:
        logger.debug("Redis cache miss/error for key=%s", key)
    return None


async def cache_set(key: str, value: Any, ttl_seconds: int = 60) -> None:
    """Store value as JSON with TTL. Silently ignores errors."""
    try:
        client = _get_client()
        await client.set(key, json.dumps(value, default=str), ex=ttl_seconds)
    except Exception:
        logger.debug("Redis cache set error for key=%s", key)


async def cache_invalidate(*keys: str) -> None:
    """Delete one or more cache keys. Silently ignores errors."""
    try:
        client = _get_client()
        await client.delete(*keys)
    except Exception:
        logger.debug("Redis cache invalidate error for keys=%s", keys)


async def cache_invalidate_pattern(pattern: str) -> None:
    """Delete all keys matching a glob pattern. Silently ignores errors."""
    try:
        client = _get_client()
        cursor = 0
        while True:
            cursor, keys = await client.scan(cursor=cursor, match=pattern, count=100)
            if keys:
                await client.delete(*keys)
            if cursor == 0:
                break
    except Exception:
        logger.debug("Redis cache invalidate_pattern error for pattern=%s", pattern)
