from collections.abc import AsyncIterator
from functools import lru_cache

import asyncpg
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings


@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    engine = create_async_engine(get_settings().sqlalchemy_database_url, poolclass=NullPool)
    return async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with get_session_factory().begin() as session:
        yield session


async def get_pg_pool() -> AsyncIterator[asyncpg.Pool]:
    async with asyncpg.create_pool(
        get_settings().database_url,
        min_size=1,
        max_size=2,
    ) as pool:
        yield pool
