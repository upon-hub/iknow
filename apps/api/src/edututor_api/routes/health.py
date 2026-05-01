from typing import Literal

import asyncpg
import redis.asyncio as redis_async
from fastapi import APIRouter
from pydantic import BaseModel

from edututor_api.config import settings

router = APIRouter(tags=["health"])

Status = Literal["ok", "skipped", "error"]


class HealthResponse(BaseModel):
    db: Status
    redis: Status
    llm: Status
    environment: str


async def _check_db() -> Status:
    if not settings.database_url:
        return "skipped"
    raw_url = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
    try:
        conn = await asyncpg.connect(raw_url, timeout=5)
        try:
            await conn.fetchval("SELECT 1")
        finally:
            await conn.close()
        return "ok"
    except Exception:
        return "error"


async def _check_redis() -> Status:
    if not settings.redis_url:
        return "skipped"
    try:
        client: redis_async.Redis = redis_async.Redis.from_url(
            settings.redis_url, socket_timeout=5
        )
        try:
            await client.ping()
        finally:
            await client.aclose()
        return "ok"
    except Exception:
        return "error"


def _check_llm() -> Status:
    if not settings.ollama_api_key:
        return "skipped"
    return "ok"


@router.get("/healthz", response_model=HealthResponse)
async def healthz() -> HealthResponse:
    return HealthResponse(
        db=await _check_db(),
        redis=await _check_redis(),
        llm=_check_llm(),
        environment=settings.environment,
    )
