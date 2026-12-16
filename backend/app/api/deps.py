from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import User
from app.db.session import get_session
from app.infra.repositories.conversations import ConversationStoreRepository
from app.infra.repositories.projects import ProjectRepository
from app.infra.repositories.users import UserRepository
from app.services.auth import AuthService
from app.services.conversations import ConversationService
from app.services.exceptions import UnauthorizedError
from app.services.projects import ProjectService

SessionDep = Annotated[AsyncSession, Depends(get_session)]
_bearer_scheme = HTTPBearer(auto_error=False)
BearerCredsDep = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)]


def get_auth_service(session: SessionDep) -> AuthService:
    return AuthService(UserRepository(session), get_settings().jwt_secret_key)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


async def get_current_user(creds: BearerCredsDep, auth: AuthServiceDep) -> User:
    if creds is None:
        raise UnauthorizedError("missing bearer token")
    return await auth.authenticate_token(creds.credentials)


CurrentUserDep = Annotated[User, Depends(get_current_user)]


def get_project_service(session: SessionDep) -> ProjectService:
    return ProjectService(ProjectRepository(session))


ProjectServiceDep = Annotated[ProjectService, Depends(get_project_service)]


def get_conversation_service(session: SessionDep) -> ConversationService:
    return ConversationService(
        ProjectRepository(session),
        ConversationStoreRepository(get_settings().database_url),
    )


ConversationServiceDep = Annotated[ConversationService, Depends(get_conversation_service)]
