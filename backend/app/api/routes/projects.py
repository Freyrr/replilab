from collections.abc import Sequence
from uuid import UUID

from fastapi import APIRouter, status

from app.api.dependencies import AuthContextDep, ProjectServiceDep
from app.persistence.models import Project, ReadRequest, Target
from app.schemas.projects import (
    ProjectCreate,
    ProjectRead,
    ProjectUpdate,
    ReadApproval,
    ReadRequestRead,
    TargetCreate,
    TargetRead,
)

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectRead])
def list_projects(service: ProjectServiceDep) -> Sequence[Project]:
    return service.list()


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(data: ProjectCreate, service: ProjectServiceDep) -> Project:
    return service.create(data)


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(project_id: UUID, service: ProjectServiceDep) -> Project:
    return service.get(project_id)


@router.put("/{project_id}", response_model=ProjectRead)
def update_project(project_id: UUID, data: ProjectUpdate, service: ProjectServiceDep) -> Project:
    return service.update(project_id, data)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: UUID, service: ProjectServiceDep) -> None:
    service.delete(project_id)


@router.post(
    "/{project_id}/targets", response_model=TargetRead, status_code=status.HTTP_201_CREATED
)
def add_target(project_id: UUID, data: TargetCreate, service: ProjectServiceDep) -> Target:
    return service.add_target(project_id, data)


@router.get("/{project_id}/read-requests", response_model=list[ReadRequestRead])
def list_read_requests(project_id: UUID, service: ProjectServiceDep) -> Sequence[ReadRequest]:
    return service.read_requests(project_id)


@router.post("/{project_id}/read-requests/{request_id}/approve", response_model=ReadRequestRead)
def approve_read_request(
    project_id: UUID,
    request_id: UUID,
    data: ReadApproval,
    service: ProjectServiceDep,
    context: AuthContextDep,
) -> ReadRequest:
    return service.decide_read(project_id, request_id, True, context.user.username)


@router.post("/{project_id}/read-requests/{request_id}/revoke", response_model=ReadRequestRead)
def revoke_read_request(
    project_id: UUID, request_id: UUID, service: ProjectServiceDep, context: AuthContextDep
) -> ReadRequest:
    return service.decide_read(project_id, request_id, False, context.user.username)


@router.delete("/{project_id}/targets/{target_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_target(project_id: UUID, target_id: UUID, service: ProjectServiceDep) -> None:
    service.remove_target(project_id, target_id)
