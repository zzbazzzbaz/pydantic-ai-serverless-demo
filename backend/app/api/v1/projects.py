from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.deps.common import CurrentUserDep
from app.api.deps.services import ProjectServiceDep
from app.schemas.projects import ProjectCreate, ProjectRead

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("")
async def list_projects(
    current_user: CurrentUserDep, service: ProjectServiceDep
) -> list[ProjectRead]:
    items = await service.list_projects(current_user.id)
    return [ProjectRead.model_validate(item) for item in items]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate, current_user: CurrentUserDep, service: ProjectServiceDep
) -> ProjectRead:
    item = await service.create_project(current_user.id, payload.name)
    return ProjectRead.model_validate(item)


@router.get("/{project_id}")
async def get_project(
    project_id: UUID, current_user: CurrentUserDep, service: ProjectServiceDep
) -> ProjectRead:
    item = await service.get_project(current_user.id, project_id)
    return ProjectRead.model_validate(item)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: UUID, current_user: CurrentUserDep, service: ProjectServiceDep
) -> Response:
    await service.delete_project(current_user.id, project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
