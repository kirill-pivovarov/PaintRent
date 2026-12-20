import asyncio

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, inspect
from sqlalchemy.ext.asyncio import create_async_engine

from app.db.model import Base
from app.settings import get_settings


def migrate(connection: Connection) -> None:
    config = Config("alembic.ini")
    config.attributes["connection"] = connection

    tables = set(inspect(connection).get_table_names())
    if not tables:
        # The first existing revision assumes that the old schema already exists.
        Base.metadata.create_all(connection)
        command.stamp(config, "head")
    elif "alembic_version" in tables:
        command.upgrade(config, "head")
    else:
        raise RuntimeError("The Gateway database has tables but no Alembic history.")


async def main() -> None:
    engine = create_async_engine(get_settings().db_url)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(migrate)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
