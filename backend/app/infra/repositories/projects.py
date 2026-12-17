from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.db.models import Project


class ProjectRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_by_user(self, user_id: UUID) -> list[Project]:
        result = await self._session.scalars(
            select(Project).where(Project.user_id == user_id).order_by(Project.updated_at.desc())
        )
        return list(result.all())

    async def get_for_user(self, project_id: UUID, user_id: UUID) -> Project | None:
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

    async def delete(self, project: Project) -> None:
        await self._session.delete(project)
        await self._session.flush()
