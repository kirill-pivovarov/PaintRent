import asyncio
import logging
import time
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from jose import JWTError, jwt
from pydantic import BaseModel

from app.settings import get_settings

router = APIRouter()
logger = logging.getLogger("uvicorn.error.notification")


class Subscription(BaseModel):
    token: str


async def wait_for_disconnect(websocket: WebSocket) -> None:
    while (await websocket.receive())["type"] != "websocket.disconnect":
        pass


@router.websocket("/api/v1/notifications/ws")
async def subscribe(websocket: WebSocket) -> None:
    await websocket.accept()
    settings = get_settings()
    try:
        async with asyncio.timeout(5):
            subscription = Subscription.model_validate_json(await websocket.receive_text())
        payload = jwt.decode(
            subscription.token,
            settings.secret_key.get_secret_value(),
            algorithms=[settings.access_token_algorithm],
            options={"require_exp": True, "require_sub": True},
        )
        partner_id = UUID(payload["sub"])
        ttl = int(payload["exp"]) - time.time()
        if payload.get("role") != "PARTNER" or ttl <= 0:
            logger.warning("Rejected WebSocket subscription (reason=role_or_expiration)")
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
    except WebSocketDisconnect:
        return
    except (JWTError, ValueError, TypeError, KeyError, TimeoutError) as error:
        logger.warning("Rejected WebSocket subscription (reason=%s)", type(error).__name__)
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    connections = websocket.app.state.partner_connections
    partner_connections = connections.setdefault(partner_id, set())
    partner_connections.add(websocket)
    logger.info("Partner subscribed to WebSocket notifications (partner_id=%s)", partner_id)
    try:
        async with asyncio.timeout(ttl):
            await wait_for_disconnect(websocket)
    except WebSocketDisconnect:
        pass
    except TimeoutError:
        logger.info("WebSocket subscription expired (partner_id=%s)", partner_id)
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
    finally:
        partner_connections.remove(websocket)
        if not partner_connections:
            del connections[partner_id]
        logger.info("Partner WebSocket subscription closed (partner_id=%s)", partner_id)
