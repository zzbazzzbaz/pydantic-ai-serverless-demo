from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.infra.repositories.conversations import ConversationRepository
from app.services.conversations import ConversationService

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_conversation_service(session: SessionDep) -> ConversationService:
    return ConversationService(ConversationRepository(session))


ConversationServiceDep = Annotated[ConversationService, Depends(get_conversation_service)]
