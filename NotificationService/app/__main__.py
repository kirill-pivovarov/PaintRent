import logging
from contextlib import asynccontextmanager
from functools import partial

from aio_pika import ExchangeType, connect_robust
from fastapi import FastAPI

from app.api.ws import router
from app.order_notifications import consume_order_paid
from app.settings import get_settings

logger = logging.getLogger("uvicorn.error.notification")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting notification service")
    settings = get_settings()
    app.state.partner_connections = {}
    connection = await connect_robust(settings.rabbitmq_url, timeout=5)
    async with connection:
        channel = await connection.channel()
        await channel.set_qos(prefetch_count=1)
        exchange = await channel.declare_exchange("paintrent.events", ExchangeType.DIRECT, durable=True)
        queue = await channel.declare_queue("notifications", durable=True)
        await queue.bind(exchange, routing_key="order.paid")
        await queue.consume(partial(consume_order_paid, connections=app.state.partner_connections))
        logger.info("Subscribed to RabbitMQ (queue=%s, routing_key=order.paid)", queue.name)
        try:
            yield
        finally:
            logger.info("Stopping notification service")

app = FastAPI(
    title="Notification Service",
    description="Сервис уведомлений для PaintRent",
    lifespan=lifespan
)
app.include_router(router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.__main__:app", host="0.0.0.0", port=8003)
