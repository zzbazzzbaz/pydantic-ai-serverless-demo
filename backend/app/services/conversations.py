from uuid import UUID

from app.core.constants import DEFAULT_CONVERSATION_TITLE
from app.db.models import Conversation
from app.infra.repositories.conversations import ConversationRepository
from app.services.exceptions import NotFoundError


class ConversationService:
    def __init__(self, conversations: ConversationRepository) -> None:
        self._conversations = conversations

    async def list_conversations(self) -> list[Conversation]:
        return await self._conversations.list_all()

    async def get_conversation(self, conversation_id: UUID) -> Conversation:
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise NotFoundError(f"conversation {conversation_id} not found")
        return conversation

    async def create_conversation(self, title: str | None = None) -> Conversation:
        conversation = Conversation(title=title or DEFAULT_CONVERSATION_TITLE)
        return await self._conversations.add(conversation)

    async def delete_conversation(self, conversation_id: UUID) -> None:
        conversation = await self.get_conversation(conversation_id)
        await self._conversations.delete(conversation)
