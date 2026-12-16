from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import asyncpg
from pydantic_ai.conversation_store import Conversation, ConversationRecord
from pydantic_ai_harness.conversation_store._postgres import PostgresConversationStore

from app.core.constants import CONVERSATION_STORE_TABLE


def _to_asyncpg_dsn(database_url: str) -> str:
    return database_url.replace("postgresql+asyncpg://", "postgresql://", 1)


class ConversationStoreRepository:
    def __init__(self, database_url: str) -> None:
        self._dsn = _to_asyncpg_dsn(database_url)

    @asynccontextmanager
    async def _store(self) -> AsyncGenerator[PostgresConversationStore]:
        conn = await asyncpg.connect(self._dsn)
        try:
            yield PostgresConversationStore(connection=conn, table=CONVERSATION_STORE_TABLE)
        finally:
            await conn.close()

    async def list_by_project(self, project_id: UUID) -> list[ConversationRecord]:
        async with self._store() as store:
            return await store.list_conversations(scope=str(project_id))

    async def create_in_project(self, project_id: UUID, title: str) -> ConversationRecord:
        conversation_id = str(uuid4())
        scope = str(project_id)
        async with self._store() as store:
            await store.save(Conversation(conversation_id=conversation_id), scope=scope)
            return await store.update(conversation_id, title=title, scope=scope)

    async def load_in_project(
        self, project_id: UUID, conversation_id: str
    ) -> tuple[ConversationRecord, Conversation] | None:
        scope = str(project_id)
        async with self._store() as store:
            conversation = await store.load(conversation_id, scope=scope)
            if conversation is None:
                return None
            record = await store.read_record(conversation_id)
            if record is None or record.scope != scope:
                return None
            return record, conversation

    async def delete_in_project(self, project_id: UUID, conversation_id: str) -> None:
        async with self._store() as store:
            await store.delete(conversation_id, scope=str(project_id))
