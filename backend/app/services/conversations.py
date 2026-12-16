from uuid import UUID

from pydantic_ai.ui.vercel_ai import VercelAIAdapter

from app.core.constants import DEFAULT_CONVERSATION_TITLE
from app.infra.repositories.conversations import ConversationStoreRepository
from app.infra.repositories.projects import ProjectRepository
from app.schemas.conversations import ConversationDetail, ConversationSummary
from app.services.exceptions import NotFoundError


class ConversationService:
    def __init__(
        self,
        projects: ProjectRepository,
        conversations: ConversationStoreRepository,
    ) -> None:
        self._projects = projects
        self._conversations = conversations

    async def _require_project(self, user_id: UUID, project_id: UUID) -> None:
        project = await self._projects.get_for_user(project_id, user_id)
        if project is None:
            raise NotFoundError(f"project {project_id} not found")

    async def list_conversations(
        self, user_id: UUID, project_id: UUID
    ) -> list[ConversationSummary]:
        await self._require_project(user_id, project_id)
        records = await self._conversations.list_by_project(project_id)
        return [
            ConversationSummary(
                id=record.conversation_id,
                project_id=str(project_id),
                title=record.title or DEFAULT_CONVERSATION_TITLE,
                updated_at=record.updated_at,
            )
            for record in records
        ]

    async def create_conversation(
        self, user_id: UUID, project_id: UUID, title: str | None = None
    ) -> ConversationSummary:
        await self._require_project(user_id, project_id)
        record = await self._conversations.create_in_project(
            project_id, title or DEFAULT_CONVERSATION_TITLE
        )
        return ConversationSummary(
            id=record.conversation_id,
            project_id=str(project_id),
            title=record.title or DEFAULT_CONVERSATION_TITLE,
            updated_at=record.updated_at,
        )

    async def get_conversation(
        self, user_id: UUID, project_id: UUID, conversation_id: str
    ) -> ConversationDetail:
        await self._require_project(user_id, project_id)
        loaded = await self._conversations.load_in_project(project_id, conversation_id)
        if loaded is None:
            raise NotFoundError(f"conversation {conversation_id} not found")
        record, conversation = loaded
        ui_messages = [
            msg.model_dump(mode="json", by_alias=True)
            for msg in VercelAIAdapter.dump_messages(conversation.messages, sdk_version=6)
        ]
        return ConversationDetail(
            id=record.conversation_id,
            project_id=str(project_id),
            title=record.title or DEFAULT_CONVERSATION_TITLE,
            updated_at=record.updated_at,
            ui_messages=ui_messages,
        )

    async def delete_conversation(
        self, user_id: UUID, project_id: UUID, conversation_id: str
    ) -> None:
        await self._require_project(user_id, project_id)
        await self._conversations.delete_in_project(project_id, conversation_id)
