from typing import Annotated

from fastapi import Depends

from app.api.deps.common import ConversationStoreDep, SessionDep, StepStoreDep
from app.core.config import get_settings
from app.infra.repositories.projects import ProjectRepository
from app.infra.repositories.users import UserRepository
from app.services.auth import AuthService
from app.services.conversations import ConversationService
from app.services.projects import ProjectService


def get_auth_service(session: SessionDep) -> AuthService:
    return AuthService(UserRepository(session), get_settings().jwt_secret_key)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def get_project_service(session: SessionDep) -> ProjectService:
    return ProjectService(ProjectRepository(session))


ProjectServiceDep = Annotated[ProjectService, Depends(get_project_service)]


def get_conversation_service(
    session: SessionDep, conversation_store: ConversationStoreDep, step_store: StepStoreDep
) -> ConversationService:
    return ConversationService(ProjectRepository(session), conversation_store, step_store)


ConversationServiceDep = Annotated[ConversationService, Depends(get_conversation_service)]
