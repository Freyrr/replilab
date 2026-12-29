from collections.abc import Sequence
from datetime import UTC, datetime
from urllib.parse import urlsplit
from uuid import UUID

from app.core.errors import ConflictError, NotFoundError, RejectedError
from app.persistence.models import Project, ReadRequest, Target
from app.persistence.repositories.projects import DuplicateOrigin, ProjectRepository
from app.schemas.projects import ProjectCreate, ProjectUpdate, ReadDecision, TargetCreate
from app.services.artifacts import ArtifactStore
from app.services.crawler.policy import PolicyViolation, format_origin, parse_origin
from app.services.crawler.resolver import OriginResolver


class ProjectService:
    def __init__(
        self, repository: ProjectRepository, resolver: OriginResolver, artifacts: ArtifactStore
    ) -> None:
        self._repository = repository
        self._artifacts = artifacts
        self._resolver = resolver

    def list(self) -> Sequence[Project]:
        return self._repository.list()

    def get(self, project_id: UUID) -> Project:
        project = self._repository.get(project_id)
        if project is None:
            raise NotFoundError("Progetto inesistente")
        return project

    def create(self, data: ProjectCreate) -> Project:
        return self._repository.save(Project(name=data.name, description=data.description))

    def update(self, project_id: UUID, data: ProjectUpdate) -> Project:
        project = self.get(project_id)
        project.name = data.name
        project.description = data.description
        project.writes_enabled = data.writes_enabled
        project.retention_days = data.retention_days
        return self._repository.save(project)

    def delete(self, project_id: UUID) -> None:
        project = self.get(project_id)
        if self._repository.has_active_run(project_id):
            raise ConflictError("Annulla prima la discovery in corso")
        self._repository.delete(project)
        self._artifacts.delete_project(project_id)

    def add_target(self, project_id: UUID, data: TargetCreate) -> Target:
        project = self.get(project_id)
        try:
            origin = format_origin(parse_origin(data.start_url))
            parts = urlsplit(data.start_url)
            if parts.query or parts.fragment:
                raise PolicyViolation("Indica l'URL senza parametri né frammento")
            resolved = self._resolver.resolve(origin)
        except PolicyViolation as error:
            raise RejectedError(str(error)) from error
        try:
            return self._repository.add_target(
                Target(
                    project_id=project.id,
                    origin=origin,
                    start_url=origin + (parts.path or "/"),
                    authorization_note=data.authorization_note,
                    purpose=data.purpose,
                    private_exception=resolved.private_exception,
                )
            )
        except DuplicateOrigin as error:
            raise ConflictError("Questa origine è già autorizzata nel progetto") from error

    def read_requests(self, project_id: UUID) -> Sequence[ReadRequest]:
        return self._repository.read_requests(self.get(project_id).id)

    def decide_read(
        self, project_id: UUID, request_id: UUID, approved: bool, username: str
    ) -> ReadRequest:
        item = self._repository.lock_read_request(project_id, request_id)
        if item is None:
            raise NotFoundError("Richiesta inesistente")
        if item.approved != approved:
            decision = ReadDecision(at=datetime.now(UTC), approved=approved, by=username)
            item.approved = approved
            item.history = [*item.history, decision.model_dump(mode="json")]
        self._repository.commit()
        return item

    def remove_target(self, project_id: UUID, target_id: UUID) -> None:
        target = self._repository.get_target(project_id, target_id)
        if target is None:
            raise NotFoundError("Target inesistente")
        self._repository.delete(target)
