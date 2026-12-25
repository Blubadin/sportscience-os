"""Redis guards for paid AI calls: one analysis per log at a time, and daily quotas.

Everything fails closed. Without Redis no AI call is made; manual logging still works.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from uuid import UUID, uuid4

import redis.asyncio as aioredis
from fastapi import HTTPException, status
from redis.exceptions import RedisError

from app.core.config import settings

logger = logging.getLogger(__name__)

QUOTA_TTL_SECONDS = 2 * 24 * 3600

_RELEASE_LOCK = """
if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) end
return 0
"""

# Checks both limits before counting, so a rejected call never uses up the other quota.
_RESERVE_QUOTA = """
if tonumber(redis.call('GET', KEYS[1]) or '0') >= tonumber(ARGV[1]) then return 1 end
if tonumber(redis.call('GET', KEYS[2]) or '0') >= tonumber(ARGV[2]) then return 2 end
for i = 1, 2 do
  redis.call('INCR', KEYS[i])
  redis.call('EXPIRE', KEYS[i], ARGV[3])
end
return 0
"""


def _client() -> aioredis.Redis:
    return aioredis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


def _unavailable(exc: Exception) -> HTTPException:
    logger.warning("AI usage guard unavailable: %s", type(exc).__name__)
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="AI analysis is temporarily unavailable. Please choose foods manually.",
    )


@asynccontextmanager
async def single_analysis(log_id: UUID) -> AsyncIterator[None]:
    """Reject a second analysis of the same log while the first is still running."""
    key, token = f"ai:lock:food-log:{log_id}", uuid4().hex
    ttl = int(settings.ai_timeout_seconds) + 60
    async with _client() as client:
        try:
            acquired = await client.set(key, token, nx=True, ex=ttl)
        except (RedisError, OSError) as exc:
            raise _unavailable(exc) from exc
        if not acquired:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This food log is already being analyzed",
            )
        try:
            yield
        finally:
            try:
                await client.eval(_RELEASE_LOCK, 1, key, token)
            except (RedisError, OSError):
                logger.warning("AI lock not released; it expires in %ss", ttl)


def _quota_keys(org_id: UUID, athlete_id: UUID, day: date) -> tuple[str, str]:
    # The shared {org} tag keeps both keys in one slot on Redis Cluster.
    prefix = f"ai:quota:{{{org_id}}}:{day.isoformat()}"
    return f"{prefix}:athlete:{athlete_id}", f"{prefix}:org"


async def reserve_quota(org_id: UUID, athlete_id: UUID, day: date) -> None:
    async with _client() as client:
        try:
            verdict = await client.eval(
                _RESERVE_QUOTA,
                2,
                *_quota_keys(org_id, athlete_id, day),
                settings.ai_daily_limit_per_athlete,
                settings.ai_daily_limit_per_org,
                QUOTA_TTL_SECONDS,
            )
        except (RedisError, OSError) as exc:
            raise _unavailable(exc) from exc
    if verdict:
        scope = "athlete" if int(verdict) == 1 else "organization"
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Daily AI analysis limit reached for this {scope}. "
            "Please choose foods manually.",
        )


async def refund_quota(org_id: UUID, athlete_id: UUID, day: date) -> None:
    """Give the attempt back when the provider never processed the request."""
    async with _client() as client:
        try:
            for key in _quota_keys(org_id, athlete_id, day):
                await client.decr(key)
        except (RedisError, OSError):
            logger.warning("AI quota not refunded")
