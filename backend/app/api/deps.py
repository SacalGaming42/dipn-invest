"""FastAPI dependency helpers owned by Dev B (Redis).

get_current_user is provided by Dev A in app.core.security — imported here
so all routers have a single import point.
"""
from typing import AsyncGenerator

import redis.asyncio as aioredis

from app.core.config import settings

# Re-export Dev A's auth dependency
from app.core.deps import get_current_user as get_current_user  # noqa: F401

_redis_pool: aioredis.Redis | None = None


async def get_redis() -> AsyncGenerator[aioredis.Redis, None]:
    global _redis_pool
    if _redis_pool is None:
        _redis_pool = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    yield _redis_pool
