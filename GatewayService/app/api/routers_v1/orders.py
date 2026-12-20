import logging
from asyncio import timeout

from aio_pika import DeliveryMode, Message
from aio_pika.abc import AbstractExchange
from aio_pika.exceptions import AMQPException, ChannelInvalidStateError
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import UUID
from typing import List

from app.api.deps import require_role, get_current_user
from app.db.deps import get_db
from app.db.crud.order import OrderCRUD
from app.db.model import Order, User, UserRole, OrderStatus, OrderItemStatus
from app.rabbit_mq.deps import get_rabbitmq_exchange
from app.schemas.order import OrderRead, form_message
from app.schemas import JWTPayload
from app.settings import get_settings

logger = logging.getLogger("uvicorn.error.gateway")
router = APIRouter(prefix="/orders", tags=["Orders"])

order_crud = OrderCRUD()

@router.post(
    "/form",
    response_model=OrderRead,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_role(UserRole.CLIENT))],
)
async def form_order(
    db: AsyncSession = Depends(get_db),
    exchange: AbstractExchange = Depends(get_rabbitmq_exchange),
    current_user: User = Depends(get_current_user)
) -> Order:
    order = await order_crud.create_order_from_cart(db, user_id=current_user.id)
    event = form_message(order, customer_full_name=f"{current_user.name} {current_user.surname}")
    try:
        async with timeout(5):
            await exchange.publish(
                Message(
                    body=event.model_dump_json().encode("utf-8"),
                    content_type="application/json",
                    delivery_mode=DeliveryMode.PERSISTENT,
                    message_id=str(order.id),
                ),
                routing_key="order.paid",
            )
    except (AMQPException, ChannelInvalidStateError, OSError, TimeoutError):
        logger.exception("Could not publish order.paid (order_id=%s)", order.id)
    else:
        logger.info("Order notification published (order_id=%s)", order.id)
    return order

@router.get("/my", response_model=List[OrderRead])
async def get_my_orders(
        db: AsyncSession = Depends(get_db),
        jwt_payload: JWTPayload = Depends(require_role(UserRole.CLIENT))
):
    """История заказов текущего клиента."""
    return await order_crud.get_by_customer(db, jwt_payload.sub)


@router.patch("/{order_id}/cancel", response_model=OrderRead)
async def cancel_order(
        order_id: UUID,
        db: AsyncSession = Depends(get_db),
        jwt_payload: JWTPayload = Depends(require_role(UserRole.CLIENT, UserRole.ADMIN))
):
    """Отмена заказа (клиентом или админом). Картины возвращаются в каталог."""
    crud = OrderCRUD()
    order = await db.get(Order, order_id, with_for_update=True)

    if not order or (jwt_payload.role == UserRole.CLIENT and order.customer_id != jwt_payload.sub):
        raise HTTPException(404, "Order not found")


    if order.status == OrderStatus.PAID:
        raise HTTPException(400, "Cannot cancel already paid order")

    if order.status == OrderStatus.CANCELED:
        return order

    updated_order = await crud.update_status(db, order_id, OrderStatus.CANCELED)
    return updated_order


@router.delete("/{order_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_order(
    order_id: UUID,
    db: AsyncSession = Depends(get_db),
    jwt_payload: JWTPayload = Depends(require_role(UserRole.CLIENT, UserRole.ADMIN)),
) -> None:
    order = await order_crud.get_by_id(db, order_id)
    if order is None or (jwt_payload.role == UserRole.CLIENT and order.customer_id != jwt_payload.sub):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    if order.status != OrderStatus.CANCELED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cancel the order before deleting it.")
    await order_crud.delete(db, order)


@router.post("/{order_id}/test-reset", response_model=OrderRead)
async def reset_test_order(
    order_id: UUID,
    db: AsyncSession = Depends(get_db),
    jwt_payload: JWTPayload = Depends(require_role(UserRole.CLIENT)),
) -> Order:
    """Отменяет свежий тестовый заказ и возвращает его картины в каталог."""
    # if not get_settings().enable_test_order_reset:
    #     raise HTTPException(status.HTTP_404_NOT_FOUND, "Test reset is disabled.")

    order = await db.get(Order, order_id, with_for_update=True)
    if order is None or order.customer_id != jwt_payload.sub:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    if order.status == OrderStatus.CANCELED:
        return order
    if order.status not in (OrderStatus.CREATED, OrderStatus.PAID) or any(
        item.status.value != order.status.value for item in order.items
    ):
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a newly formed order can be reset.")

    return await order_crud.update_status(db, order_id, OrderStatus.CANCELED)
