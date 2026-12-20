import logging
import secrets

from fastapi import APIRouter, Depends
from redis.asyncio import Redis

from app.api.deps import require_role
from app.db import UserRole
from app.redis.deps import get_redis


logger = logging.getLogger("uvicorn.error.gateway")
router = APIRouter(prefix="/invite", tags=["Invite"])
INVITE_TTL_HOURS = 24


@router.post(
    "/admin",
    summary="Сгенерировать ссылку для нового админа",
    dependencies=[Depends(require_role(UserRole.ADMIN))],
)
async def create_admin_invite(redis: Redis = Depends(get_redis)):
    invite_token = secrets.token_urlsafe(32)
    await redis.set(
        name=f"admin_invite:{invite_token}",
        value=UserRole.ADMIN.value,
        ex=INVITE_TTL_HOURS * 3600,
    )
    logger.info("Admin invite created")
    return {
        "invite_url": f"/api/v1/auth/signup/{invite_token}",
        "expires_in_hours": INVITE_TTL_HOURS,
    }
