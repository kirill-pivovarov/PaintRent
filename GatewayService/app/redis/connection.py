from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis

from app.settings import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with Redis.from_url(get_settings().redis_url, decode_responses=True) as redis:
        app.state.redis = redis
        yield
