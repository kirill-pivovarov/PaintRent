import asyncio
import logging
from typing import Literal
from uuid import UUID

from aio_pika.abc import AbstractIncomingMessage
from fastapi import WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ValidationError

logger = logging.getLogger("uvicorn.error.notification")


class OrderPaidEvent(BaseModel):
    order_id: UUID
    customer_id: UUID
    customer_full_name: str
    paintings_by_partner: dict[UUID, list[UUID]]


class OrderNotification(BaseModel):
    type: Literal["order.paid"] = "order.paid"
    order_id: UUID
    customer_id: UUID
    customer_full_name: str
    painting_ids: list[UUID]


async def consume_order_paid(
    message: AbstractIncomingMessage,
    connections: dict[UUID, set[WebSocket]],
) -> None:
    if message.routing_key != "order.paid":
        logger.debug("Ignoring message (routing_key=%s, message_id=%s)", message.routing_key, message.message_id)
        await message.ack()
        return

    try:
        event = OrderPaidEvent.model_validate_json(message.body)
    except ValidationError:
        logger.warning("Discarded invalid order.paid event (message_id=%s)", message.message_id)
        await message.reject(requeue=False)
        return

    partner_count = len(event.paintings_by_partner)
    logger.info(
        "Received order.paid (order_id=%s, partner_count=%d, redelivered=%s)",
        event.order_id, partner_count, message.redelivered,
    )
    sent_count = 0
    for partner_id, painting_ids in event.paintings_by_partner.items():
        sockets = tuple(connections.get(partner_id, ()))
        if not sockets:
            logger.info("Partner offline (order_id=%s, partner_id=%s)", event.order_id, partner_id)
            continue

        notification = OrderNotification(
            order_id=event.order_id,
            customer_id=event.customer_id,
            customer_full_name=event.customer_full_name,
            painting_ids=painting_ids,
        ).model_dump(mode="json")
        for socket in sockets:
            try:
                async with asyncio.timeout(2):
                    await socket.send_json(notification)
            except (WebSocketDisconnect, OSError, RuntimeError, TimeoutError):
                logger.info(
                    "Could not send WebSocket notification (order_id=%s, partner_id=%s)",
                    event.order_id, partner_id,
                )
            else:
                sent_count += 1
                logger.info(
                    "Sent WebSocket notification (order_id=%s, partner_id=%s)",
                    event.order_id, partner_id,
                )

    await message.ack()
    logger.info("Processed order.paid (order_id=%s, sent_count=%d)", event.order_id, sent_count)
