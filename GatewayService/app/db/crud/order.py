from decimal import Decimal
from uuid import UUID

from sqlalchemy import update, select, delete
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException, status

from app.db.model import (
    Order, 
    OrderStatus, 
    OrderItem, 
    OrderItemStatus, 
    PaintingStatus, 
    OrderItemType, 
    Painting,
    Cart,
    CartItem,
    RentalType,
)
from app.db.crud.base import BaseCRUD


class OrderCRUD(BaseCRUD[Order]):
    def __init__(self):
        super().__init__(Order)

    async def create_order_from_cart(self, db: AsyncSession, user_id: UUID) -> Order:
        # 1. Загружаем корзину со всеми позициями и картинами
        stmt = (
            select(Cart)
            .where(Cart.user_id == user_id)
            .with_for_update(of=Cart)
            .execution_options(populate_existing=True)
            .options(
                selectinload(Cart.items).selectinload(CartItem.painting)
            )
        )
        cart = (await db.execute(stmt)).scalar_one_or_none()

        if not cart or not cart.items:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Корзина пуста. Невозможно оформить заказ."
            )

        total_order_price = Decimal("0.00")
        order_items_to_create = []
        locked_paintings = await db.execute(
            select(Painting.id, Painting.status)
            .where(Painting.id.in_([item.painting_id for item in cart.items]))
            .order_by(Painting.id)
            .with_for_update()
        )
        painting_statuses = dict(locked_paintings.all())

        # 2. Проверяем доступность и рассчитываем цены для каждой картины
        for cart_item in cart.items:
            painting = cart_item.painting

            # Проверка: доступна ли картина?
            if painting_statuses.get(cart_item.painting_id) != PaintingStatus.AVAILABLE:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Картина '{painting.title}' более недоступна для заказа."
                )

            item_price = cart_item.item_price
            if item_price is None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Невозможно рассчитать стоимость картины '{painting.title}'."
                )

            if cart_item.rental_type == RentalType.PURCHASE:
                # Если покупка — картина будет продана насовсем
                painting.status = PaintingStatus.SOLD
            else:
                # Картина переходит в статус арендованной
                painting.status = PaintingStatus.RENTED

            total_order_price += item_price

            # Создаем объект позиции заказа со слепком данных
            order_item = OrderItem(
                painting=painting,
                type=OrderItemType(cart_item.rental_type.value),
                price=item_price,
                status=OrderItemStatus.PAID,
                rental_begin_date=cart_item.rental_begin_date,
                rental_end_date=cart_item.rental_end_date,
            )
            order_items_to_create.append(order_item)

        # 3. Создаем сам Заказ
        new_order = Order(
            customer_id=user_id,
            status=OrderStatus.PAID,
            total_price=total_order_price,
            items=order_items_to_create
        )
        db.add(new_order)

        # 4. Очищаем корзину клиента
        await db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))

        # 5. Фиксируем все изменения одной транзакцией
        await db.commit()

        return new_order


    async def update_order(self,
                           db: AsyncSession,
                           order_id: UUID,
                           **kwargs) -> Order | None:
        await db.execute(
            update(Order)
            .where(Order.id == order_id)
            .values(**kwargs)
        )

        return await self.get_by_id(db, order_id)

    async def create_order_from_paintings(
            self,
            db: AsyncSession,
            customer_id: UUID,
            paintings: list[Painting],
            order_type: OrderItemType = OrderItemType.RENT
    ) -> Order:
        """Создаёт оплаченный заказ из списка доступных картин."""
        order = Order(
            customer_id=customer_id,
            status=OrderStatus.PAID,
            total_price=Decimal("0.00"),
            items=[],
        )
        db.add(order)

        total_price = Decimal("0.00")

        for painting in paintings:
            if painting.status != PaintingStatus.AVAILABLE:
                raise ValueError(f"Painting '{painting.title}' is not available")

            price = painting.rent_price if order_type == OrderItemType.RENT else painting.price

            order_item = OrderItem(
                painting=painting,
                type=order_type,
                status=OrderItemStatus.PAID,
                price=price
            )
            order.items.append(order_item)
            total_price += price

            painting.status = (
                PaintingStatus.RENTED if order_type == OrderItemType.RENT else PaintingStatus.SOLD
            )

        order.total_price = total_price
        await db.flush()
        return order


    async def update_status(self, db: AsyncSession, order_id: UUID, new_status: OrderStatus):
        """Меняет статус заказа. При отмене — возвращает картины в продажу."""
        stmt = (
            select(Order)
            .where(Order.id == order_id)
            .options(selectinload(Order.items).selectinload(OrderItem.painting))
        )
        result = await db.execute(stmt)
        order = result.scalar_one_or_none()

        if not order:
            return None

        # Логика отмены: если отменяем, возвращаем картины в продажу
        if new_status == OrderStatus.CANCELED:
            for item in order.items:
                item.status = OrderItemStatus.CANCELED
                item.painting.status = PaintingStatus.AVAILABLE

        order.status = new_status
        await db.flush()

        # Перезагружаем, чтобы вернуть в ответе с items
        stmt = select(Order).where(Order.id == order.id).options(selectinload(Order.items))
        result = await db.execute(stmt)
        return result.scalar_one()


    async def get_by_customer(self, db: AsyncSession, customer_id: UUID) -> list[Order]:
        """Возвращает все заказы конкретного клиента с загруженными позициями."""
        stmt = (
            select(Order)
            .where(Order.customer_id == customer_id)
            .order_by(Order.created_at.desc())
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())
