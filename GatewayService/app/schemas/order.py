from pydantic import BaseModel, ConfigDict
from collections import defaultdict
from uuid import UUID
from datetime import datetime
from decimal import Decimal
from typing import List
from app.db.model import Order, OrderStatus, OrderItemStatus, OrderItemType

class OrderItemRead(BaseModel):
    """Детали одной позиции в заказе."""
    id: UUID
    painting_id: UUID
    type: OrderItemType
    status: OrderItemStatus
    price: Decimal

    model_config = ConfigDict(from_attributes=True)

class OrderCreate(BaseModel):
    """
    Схема для создания заказа.
    Клиент передает только тип (RENT или PURCHASE).
    Сами картины берутся из его корзины.
    """
    type: OrderItemType = OrderItemType.RENT

class OrderRead(BaseModel):
    """Полный ответ с деталями заказа."""
    id: UUID
    customer_id: UUID
    status: OrderStatus
    total_price: Decimal
    created_at: datetime
    items: List[OrderItemRead]  # Вложенный список позиций

    model_config = ConfigDict(from_attributes=True)


class OrderMessage(BaseModel):
    """Схема для сообщений о заказах, которые отправляются в RabbitMQ."""
    order_id: UUID
    customer_id: UUID
    customer_full_name: str

    paintings_by_partner: dict[UUID, list[UUID]]


def form_message(order: Order, customer_full_name: str) -> OrderMessage:
    """Формирует сообщение о заказе для RabbitMQ."""
    paintings_by_partner = defaultdict(list)
    for item in order.items:
        paintings_by_partner[item.painting.partner_id].append(item.painting_id)

    return OrderMessage(
        order_id=order.id,
        customer_id=order.customer_id,
        customer_full_name=customer_full_name,
        paintings_by_partner=dict(paintings_by_partner),
    )
