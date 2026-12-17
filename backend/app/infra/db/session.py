from collections.abc import AsyncIterator

import asyncpg
from pydantic_ai_harness.conversation_store._postgres import PostgresConversationStore
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionFactory.begin() as session:
        yield session


async def get_conversation_store() -> AsyncIterator[PostgresConversationStore]:
    dsn = get_settings().database_url.replace("postgresql+asyncpg://", "postgresql://", 1)
    conn = await asyncpg.connect(dsn)
    try:
        yield PostgresConversationStore(connection=conn)
    finally:
        await conn.close()
