from collections.abc import AsyncIterator
from functools import lru_cache

import asyncpg
from pydantic_ai_harness.conversation_store._postgres import PostgresConversationStore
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


async def get_conversation_store() -> AsyncIterator[PostgresConversationStore]:
    conn = await asyncpg.connect(get_settings().database_url)
    try:
        yield PostgresConversationStore(connection=conn)
    finally:
        await conn.close()
