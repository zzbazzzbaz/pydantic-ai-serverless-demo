from uuid import UUID

from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.db.models import Project
from app.infra.db.session import get_session_factory


class ProjectRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list(self, user_id: UUID) -> list[Project]:
        result = await self._session.scalars(
            select(Project).where(Project.user_id == user_id).order_by(Project.updated_at.desc())
        )
        return list(result.all())

    async def get(self, project_id: UUID, user_id: UUID) -> Project | None:
        return await self._session.scalar(
            select(Project).where(Project.id == project_id, Project.user_id == user_id)
        )

    async def add(self, project: Project) -> Project:
        self._session.add(project)
        await self._session.flush()
        await self._session.refresh(project)
        return project

    async def update_sandbox_id(self, project_id: UUID, sandbox_id: str) -> None:
        await self._session.execute(
            update(Project).where(Project.id == project_id).values(sandbox_id=sandbox_id)
        )
        await self._session.flush()

    async def try_lock(self, conversion_id: str) -> bool:
        acquired = await self._session.scalar(
            select(func.pg_try_advisory_xact_lock(func.hashtext(conversion_id)))
        )
        return bool(acquired)

    async def get_or_create_sandbox(self, project_id: UUID, user_id: UUID) -> str | None:
        async with get_session_factory().begin() as session:
            project = await session.scalar(
                select(Project).where(Project.id == project_id, Project.user_id == user_id).with_for_update()
            )
            if project is None:
                return None
            if project.sandbox_id:
                # 这是不是还需要判断沙盒是否存在？
                return project.sandbox_id
            sandbox_id = await create_sandbox()
            await session.execute(
                update(Project).where(Project.id == project_id).values(sandbox_id=sandbox_id)
            )
            return sandbox_id

    async def delete(self, project: Project) -> None:
        await self._session.delete(project)
        await self._session.flush()
