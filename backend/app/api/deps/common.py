from typing import Annotated

import asyncpg
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic_ai.conversation_store import ConversationStore
from pydantic_ai_harness.conversation_store import PostgresConversationStore
from pydantic_ai_harness.step_persistence import PostgresStepStore, StepStore
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.infra.db.models import User
from app.infra.db.session import get_pg_pool, get_session
from app.infra.repositories.users import UserRepository
from app.services.auth import AuthService

SessionDep = Annotated[AsyncSession, Depends(get_session)]
PgPoolDep = Annotated[asyncpg.Pool, Depends(get_pg_pool)]


def get_conversation_store(pool: PgPoolDep) -> ConversationStore:
    return PostgresConversationStore(pool=pool)


def get_step_store(pool: PgPoolDep) -> StepStore:
    return PostgresStepStore(pool=pool)


ConversationStoreDep = Annotated[ConversationStore, Depends(get_conversation_store)]
StepStoreDep = Annotated[StepStore, Depends(get_step_store)]


_bearer_scheme = HTTPBearer(auto_error=False)
BearerCredsDep = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)]


async def get_current_user(creds: BearerCredsDep, session: SessionDep) -> User:
    if creds is None:
        raise UnauthorizedError("missing bearer token")
    auth = AuthService(UserRepository(session), get_settings().jwt_secret_key)
    return await auth.authenticate_token(creds.credentials)


CurrentUserDep = Annotated[User, Depends(get_current_user)]
