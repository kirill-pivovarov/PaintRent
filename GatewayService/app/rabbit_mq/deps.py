from aio_pika.abc import AbstractExchange
from fastapi import Request


def get_rabbitmq_exchange(request: Request) -> AbstractExchange:
    return request.app.state.rabbitmq_exchange
