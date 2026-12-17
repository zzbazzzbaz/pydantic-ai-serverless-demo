from fastapi import APIRouter, status

from app.api.deps.common import CurrentUserDep
from app.api.deps.services import AuthServiceDep
from app.schemas.auth import AuthRequest, AuthTokenResponse, UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(payload: AuthRequest, service: AuthServiceDep) -> AuthTokenResponse:
    token, user = await service.register(payload.username, payload.password)
    return AuthTokenResponse(access_token=token, user=UserRead.model_validate(user))


@router.post("/login")
async def login(payload: AuthRequest, service: AuthServiceDep) -> AuthTokenResponse:
    token, user = await service.login(payload.username, payload.password)
    return AuthTokenResponse(access_token=token, user=UserRead.model_validate(user))


@router.get("/me")
async def me(current_user: CurrentUserDep) -> UserRead:
    return UserRead.model_validate(current_user)
