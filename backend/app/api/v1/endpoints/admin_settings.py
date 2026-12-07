"""Administrative system actions backed by the live application services."""

from __future__ import annotations

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import require_admin_permission
from app.core.cache import cache_service
from app.core.l1_cache import l1_cache
from app.core.rate_limit import limiter
from app.core.redis import get_redis
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin System Settings"])


@router.post("/cache/clear", response_model=StandardResponse[Dict[str, Any]])
@limiter.limit("5/hour")
async def clear_application_cache(
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("rbac.manage")),
):
    """Clear application search caches without flushing shared Redis databases."""
    local_entries = cache_service.l1.size() + l1_cache.size()
    cache_service.l1.clear()
    l1_cache.clear()
    redis_entries = 0
    redis_client = await get_redis()

    if redis_client is not None:
        try:
            batch = []
            async for cache_key in redis_client.scan_iter(match="cache:*", count=500):
                batch.append(cache_key)
                if len(batch) >= 500:
                    redis_entries += int(await redis_client.unlink(*batch))
                    batch.clear()
            if batch:
                redis_entries += int(await redis_client.unlink(*batch))
        except Exception as exc:
            logger.exception("Redis cache clearing failed after local cache was cleared.")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Local cache was cleared, but distributed Redis cache cleanup failed.",
            ) from exc

    return StandardResponse(
        success=True,
        message="Application search cache cleared",
        data={
            "local_entries_cleared": local_entries,
            "redis_entries_cleared": redis_entries,
            "redis_status": "cleared" if redis_client is not None else "unavailable",
        },
    )
