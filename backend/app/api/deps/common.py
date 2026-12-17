from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic_ai.conversation_store import ConversationStore
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.db.models import User
from app.db.session import get_session
from app.infra.repositories.users import UserRepository
from app.infra.stores.conversations import get_conversation_store
from app.services.auth import AuthService

SessionDep = Annotated[AsyncSession, Depends(get_session)]
ConversationStoreDep = Annotated[ConversationStore, Depends(get_conversation_store)]
_bearer_scheme = HTTPBearer(auto_error=False)
BearerCredsDep = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)]


async def get_current_user(creds: BearerCredsDep, session: SessionDep) -> User:
    if creds is None:
        raise UnauthorizedError("missing bearer token")
    auth = AuthService(UserRepository(session), get_settings().jwt_secret_key)
    return await auth.authenticate_token(creds.credentials)


CurrentUserDep = Annotated[User, Depends(get_current_user)]
