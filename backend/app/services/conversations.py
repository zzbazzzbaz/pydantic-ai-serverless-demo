from uuid import UUID, uuid4

import e2b
from fastapi import Request, Response
from pydantic_ai import CancellationToken, RunCancelled
from pydantic_ai.conversation_store import Conversation, ConversationStore
from pydantic_ai.ui.vercel_ai import VercelAIAdapter
from pydantic_ai.workspaces import WorkspaceRef
from pydantic_ai_harness import StepPersistence
from pydantic_ai_harness.step_persistence import StepStore

from app.agent.agents import get_socratic_agent
from app.agent.common import SANDBOX_TEMPLATE, SANDBOX_TIMEOUT_SECONDS, get_e2b_client
from app.agent.prompts.loader import PROMPT_VERSION
from app.core.exceptions import ConflictError, NotFoundError
from app.core.streaming import detach_streaming_response
from app.infra.db.models import Project
from app.infra.repositories.projects import ProjectRepository
from app.schemas.conversations import ConversationDetail, ConversationSummary

DEFAULT_CONVERSATION_TITLE = "新对话"
CHAT_RUN_TIMEOUT_SECONDS = 120.0


async def _create_sandbox() -> str:
    sandbox = await get_e2b_client().AsyncSandbox.create(
        template=SANDBOX_TEMPLATE, timeout=SANDBOX_TIMEOUT_SECONDS
    )
    return sandbox.sandbox_id


class ConversationService:
    def __init__(
        self,
        projects: ProjectRepository,
        conversation_store: ConversationStore,
        step_store: StepStore,
    ) -> None:
        self._projects = projects
        self._conversation_store = conversation_store
        self._step_store = step_store

    async def _require_project(self, user_id: UUID, project_id: UUID) -> Project:
        project = await self._projects.get_project(project_id, user_id)
        if project is None:
            raise NotFoundError(f"project {project_id} not found")
        return project

    async def _ensure_sandbox(self, user_id: UUID, project: Project) -> str | None:
        stale_sandbox_id: str | None = None
        if project.sandbox_id:
            try:
                await get_e2b_client().AsyncSandbox.connect(
                    project.sandbox_id, timeout=SANDBOX_TIMEOUT_SECONDS
                )
                return project.sandbox_id
            except e2b.NotFoundException:
                stale_sandbox_id = project.sandbox_id
        return await self._projects.get_or_create_sandbox(
            project.id, user_id, _create_sandbox, stale_sandbox_id
        )

    async def stream_chat(
        self, user_id: UUID, project_id: UUID, conversation_id: str, request: Request
    ) -> Response:
        project = await self._require_project(user_id, project_id)
        if not await self._projects.try_lock(conversation_id):
            raise ConflictError(f"conversation {conversation_id} is busy")
        sandbox_id = await self._ensure_sandbox(user_id, project)
        workspace = WorkspaceRef(provider="e2b", id=sandbox_id) if sandbox_id else None
        metadata = {
            "user_id": str(user_id),
            "project_id": str(project_id),
            "conversation_id": conversation_id,
            "prompt_version": PROMPT_VERSION,
        }
        cancellation_token = CancellationToken()

        async def on_cancel(cancelled: RunCancelled) -> None:
            if cancelled.conversation is not None:
                await self._conversation_store.save(cancelled.conversation, scope=str(project_id))

        response = await VercelAIAdapter.dispatch_request(
            request,
            agent=get_socratic_agent(),
            sdk_version=6,
            conversation_id=conversation_id,
            conversation_store=self._conversation_store,
            conversation_scope=str(project_id),
            workspace=workspace,
            cancellation_token=cancellation_token,
            timeout=CHAT_RUN_TIMEOUT_SECONDS,
            on_cancel=on_cancel,
            capabilities=[
                StepPersistence(
                    store=self._step_store,
                ),
            ],
            metadata=metadata,
        )
        return detach_streaming_response(response, cancellation_token)

    async def list_conversations(
        self, user_id: UUID, project_id: UUID
    ) -> list[ConversationSummary]:
        await self._require_project(user_id, project_id)
        records = await self._conversation_store.list_conversations(scope=str(project_id))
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
        await self._conversation_store.save(
            Conversation(conversation_id=conversation_id), scope=scope
        )
        record = await self._conversation_store.update(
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
        conversation = await self._conversation_store.load(conversation_id, scope=scope)
        record = await self._conversation_store.read_record(conversation_id)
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

    async def delete_conversation(
        self, user_id: UUID, project_id: UUID, conversation_id: str
    ) -> None:
        await self._require_project(user_id, project_id)
        await self._conversation_store.delete(conversation_id, scope=str(project_id))
