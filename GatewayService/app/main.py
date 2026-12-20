from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from redis.asyncio import Redis
from aio_pika import ExchangeType, connect_robust

from app.db.deps import get_db
from app.settings import get_settings
from app.api.routers_v1.user import clients_router, partners_router
from app.api.routers_v1.paintings import router as paintings_router
from app.api.routers_v1.cart import router as carts_router
from app.api.routers_v1.media import router as media_router
from app.api.routers_v1.orders import router as order_router
from app.api.routers_v1.invite import router as invite_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()

    async with Redis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
    ) as redis:
        connection = await connect_robust(settings.rabbitmq_url, timeout=5)

        async with connection:
            app.state.redis = redis
            channel = await connection.channel(on_return_raises=True)
            exchange = await channel.declare_exchange("paintrent.events", ExchangeType.DIRECT, durable=True)
            queue = await channel.declare_queue("notifications", durable=True)
            await queue.bind(exchange, routing_key="order.paid")
            app.state.rabbitmq_exchange = exchange
            yield


# Создаем приложение FastAPI
app = FastAPI(
    lifespan=lifespan,
    title="PaintRent API",
    version="1.0.0",
    docs_url="/api/v1/docs",       # Где будет доступен Swagger UI
    openapi_url="/api/v1/openapi.json" # Где лежит JSON-схема API
)

@app.get("/db-check")
async def db_check(db: AsyncSession = Depends(get_db)):
    """
    Проверяем, что подключение к базе данных работает.
    """
    # Выполняем самый простой SQL-запрос: "выбери 1"
    result = await db.execute(text("SELECT 1"))
    value = result.scalar()  # Достаем результат

    return {
        "db_status": "connected" if value == 1 else "error",
        "result": value
    }

app.include_router(clients_router, prefix="/api/v1")
app.include_router(partners_router, prefix="/api/v1")
app.include_router(paintings_router, prefix="/api/v1")
app.include_router(carts_router, prefix="/api/v1")
app.include_router(media_router, prefix="/api/v1")
app.include_router(order_router, prefix="/api/v1")
app.include_router(invite_router, prefix="/api/v1")
