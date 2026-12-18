from uuid import UUID

from app.core.exceptions import NotFoundError
from app.infra.db.models import Project
from app.infra.repositories.projects import ProjectRepository


class ProjectService:
    def __init__(self, projects: ProjectRepository) -> None:
        self._projects = projects

    async def list_projects(self, user_id: UUID) -> list[Project]:
        return await self._projects.list_projects(user_id)

    async def get_project(self, user_id: UUID, project_id: UUID) -> Project:
        project = await self._projects.get_project(project_id, user_id)
        if project is None:
            raise NotFoundError(f"project {project_id} not found")
        return project

    async def create_project(self, user_id: UUID, name: str) -> Project:
        return await self._projects.add_project(Project(user_id=user_id, name=name))

    async def delete_project(self, user_id: UUID, project_id: UUID) -> None:
        project = await self.get_project(user_id, project_id)
        await self._projects.delete(project)
