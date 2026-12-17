from uuid import UUID

import jwt

from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.infra.db.models import User
from app.infra.repositories.users import UserRepository


class AuthService:
    def __init__(self, users: UserRepository, jwt_secret_key: str) -> None:
        self._users = users
        self._jwt_secret_key = jwt_secret_key

    async def register(self, username: str, password: str) -> tuple[str, User]:
        if await self._users.get_by_username(username) is not None:
            raise ConflictError(f"username {username} already exists")
        user = await self._users.add(User(username=username, password_hash=hash_password(password)))
        token = create_access_token(user.id, self._jwt_secret_key)
        return token, user

    async def login(self, username: str, password: str) -> tuple[str, User]:
        user = await self._users.get_by_username(username)
        if user is None or not verify_password(password, user.password_hash):
            raise UnauthorizedError("invalid username or password")
        token = create_access_token(user.id, self._jwt_secret_key)
        return token, user

    async def authenticate_token(self, token: str) -> User:
        try:
            user_id: UUID = decode_access_token(token, self._jwt_secret_key)
        except (jwt.PyJWTError, ValueError) as exc:
            raise UnauthorizedError("invalid or expired token") from exc
        user = await self._users.get(user_id)
        if user is None:
            raise UnauthorizedError("user not found")
        return user
