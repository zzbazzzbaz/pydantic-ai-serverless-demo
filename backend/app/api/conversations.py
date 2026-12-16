from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.deps import ConversationServiceDep
from app.schemas.conversations import (
    ConversationCreate,
    ConversationDetail,
    ConversationSummary,
)

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.get("")
async def list_conversations(service: ConversationServiceDep) -> list[ConversationSummary]:
    items = await service.list_conversations()
    return [ConversationSummary.model_validate(item) for item in items]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreate, service: ConversationServiceDep
) -> ConversationSummary:
    item = await service.create_conversation(payload.title)
    return ConversationSummary.model_validate(item)


@router.get("/{conversation_id}")
async def get_conversation(
    conversation_id: UUID, service: ConversationServiceDep
) -> ConversationDetail:
    item = await service.get_conversation(conversation_id)
    return ConversationDetail.model_validate(item)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(conversation_id: UUID, service: ConversationServiceDep) -> Response:
    await service.delete_conversation(conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
