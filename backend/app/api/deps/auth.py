from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.deps.services import AuthServiceDep
from app.db.models import User
from app.services.exceptions import UnauthorizedError

_bearer_scheme = HTTPBearer(auto_error=False)
BearerCredsDep = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)]


async def get_current_user(creds: BearerCredsDep, auth: AuthServiceDep) -> User:
    if creds is None:
        raise UnauthorizedError("missing bearer token")
    return await auth.authenticate_token(creds.credentials)


CurrentUserDep = Annotated[User, Depends(get_current_user)]
