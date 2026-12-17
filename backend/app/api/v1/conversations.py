from uuid import UUID

from fastapi import APIRouter, Request, Response, status

from app.api.deps.common import CurrentUserDep
from app.api.deps.services import ConversationServiceDep
from app.schemas.conversations import (
    ConversationCreate,
    ConversationDetail,
    ConversationSummary,
)

router = APIRouter(prefix="/projects/{project_id}/conversations", tags=["conversations"])


@router.get("")
async def list_conversations(
    project_id: UUID, current_user: CurrentUserDep, service: ConversationServiceDep
) -> list[ConversationSummary]:
    return await service.list_conversations(current_user.id, project_id)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_conversation(
    project_id: UUID,
    payload: ConversationCreate,
    current_user: CurrentUserDep,
    service: ConversationServiceDep,
) -> ConversationSummary:
    return await service.create_conversation(current_user.id, project_id, payload.title)


@router.get("/{conversation_id}")
async def get_conversation(
    project_id: UUID,
    conversation_id: str,
    current_user: CurrentUserDep,
    service: ConversationServiceDep,
) -> ConversationDetail:
    return await service.get_conversation(current_user.id, project_id, conversation_id)


@router.post("/{conversation_id}/chat")
async def stream_chat(
    project_id: UUID,
    conversation_id: str,
    request: Request,
    current_user: CurrentUserDep,
    service: ConversationServiceDep,
) -> Response:
    return await service.stream_chat(current_user.id, project_id, conversation_id, request)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    project_id: UUID,
    conversation_id: str,
    current_user: CurrentUserDep,
    service: ConversationServiceDep,
) -> Response:
    await service.delete_conversation(current_user.id, project_id, conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
