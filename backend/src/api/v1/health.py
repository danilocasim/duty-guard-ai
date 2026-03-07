from fastapi import APIRouter
from sqlalchemy import text

from src.config import get_settings
from src.models import async_session_maker

try:
    import redis.asyncio as redis
except ImportError:  # pragma: no cover - fallback for redis import
    import redis

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/health")
async def health_check() -> dict:
    settings = get_settings()
    database_status = "disconnected"
    redis_status = "disconnected"

    async with async_session_maker() as session:
        try:
            await session.execute(text("SELECT 1"))
            database_status = "connected"
        except Exception:
            database_status = "disconnected"

    try:
        client = redis.from_url(settings.redis_url)
        await client.ping()
        redis_status = "connected"
        await client.close()
    except Exception:
        redis_status = "disconnected"

    return {
        "status": "healthy" if database_status == "connected" and redis_status == "connected" else "degraded",
        "database": database_status,
        "redis": redis_status,
    }
