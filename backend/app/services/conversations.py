from typing import Any
from uuid import UUID, uuid4

from fastapi import Request, Response
from pydantic_ai.conversation_store import Conversation, ConversationStore
from pydantic_ai.run import AgentRunResult
from pydantic_ai.ui.vercel_ai import VercelAIAdapter
from pydantic_ai.workspaces import WorkspaceRef

from app.agent.agents import get_socratic_agent
from app.core.exceptions import NotFoundError
from app.infra.db.models import Project
from app.infra.repositories.projects import ProjectRepository
from app.schemas.conversations import ConversationDetail, ConversationSummary

DEFAULT_CONVERSATION_TITLE = "新对话"


class ConversationService:
    def __init__(self, projects: ProjectRepository, store: ConversationStore) -> None:
        self._projects = projects
        self._store = store

    async def _require_project(self, user_id: UUID, project_id: UUID) -> Project:
        project = await self._projects.get_for_user(project_id, user_id)
        if project is None:
            raise NotFoundError(f"project {project_id} not found")
        return project

    async def list_conversations(
            self, user_id: UUID, project_id: UUID
    ) -> list[ConversationSummary]:
        await self._require_project(user_id, project_id)
        records = await self._store.list_conversations(scope=str(project_id))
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
        conversation_id = str(uuid4())
        scope = str(project_id)
        await self._store.save(Conversation(conversation_id=conversation_id), scope=scope)
        record = await self._store.update(
            conversation_id, title=title or DEFAULT_CONVERSATION_TITLE, scope=scope
        )
        return ConversationSummary(
            id=record.conversation_id,
            project_id=scope,
            title=record.title or DEFAULT_CONVERSATION_TITLE,
            updated_at=record.updated_at,
        )

    async def get_conversation(
            self, user_id: UUID, project_id: UUID, conversation_id: str
    ) -> ConversationDetail:
        await self._require_project(user_id, project_id)
        scope = str(project_id)
        conversation = await self._store.load(conversation_id, scope=scope)
        record = await self._store.read_record(conversation_id)
        if conversation is None or record is None or record.scope != scope:
            raise NotFoundError(f"conversation {conversation_id} not found")
        ui_messages = [
            msg.model_dump(mode="json", by_alias=True)
            for msg in VercelAIAdapter.dump_messages(conversation.messages, sdk_version=6)
        ]
        return ConversationDetail(
            id=record.conversation_id,
            project_id=scope,
            title=record.title or DEFAULT_CONVERSATION_TITLE,
            updated_at=record.updated_at,
            ui_messages=ui_messages,
        )

    async def stream_chat(
            self, user_id: UUID, project_id: UUID, conversation_id: str, request: Request
    ) -> Response:
        project = await self._require_project(user_id, project_id)
        workspace = (
            WorkspaceRef(provider="e2b", id=project.sandbox_id) if project.sandbox_id else None
        )

        async def on_complete(result: AgentRunResult[Any]) -> None:
            ref = result.workspace.ref if result.workspace is not None else None
            if ref is None or ref.id == project.sandbox_id:
                return
            await self._projects.update_sandbox_id(project.id, ref.id)

        return await VercelAIAdapter.dispatch_request(
            request,
            agent=get_socratic_agent(),
            sdk_version=6,
            conversation_id=conversation_id,
            conversation_store=self._store,
            conversation_scope=str(project_id),
            workspace=workspace,
            on_complete=on_complete,
            metadata={
                "user_id": str(user_id),
                "project_id": str(project_id),
                "conversation_id": conversation_id,
            },
        )

    async def delete_conversation(
            self, user_id: UUID, project_id: UUID, conversation_id: str
    ) -> None:
        await self._require_project(user_id, project_id)
        await self._store.delete(conversation_id, scope=str(project_id))
