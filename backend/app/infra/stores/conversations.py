from collections.abc import AsyncIterator

import asyncpg
from pydantic_ai_harness.conversation_store._postgres import PostgresConversationStore

from app.core.config import get_settings


async def get_conversation_store() -> AsyncIterator[PostgresConversationStore]:
    dsn = get_settings().database_url.replace("postgresql+asyncpg://", "postgresql://", 1)
    conn = await asyncpg.connect(dsn)
    try:
        yield PostgresConversationStore(connection=conn)
    finally:
        await conn.close()
