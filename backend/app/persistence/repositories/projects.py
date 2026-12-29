from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.persistence.models import DiscoveryRun, Project, ReadRequest, Target
from app.schemas.discovery import ACTIVE_STATUSES


class DuplicateOrigin(Exception):
    pass


class ProjectRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list(self) -> Sequence[Project]:
        return self._session.scalars(select(Project).order_by(Project.created_at.desc())).all()

    def get(self, project_id: UUID) -> Project | None:
        return self._session.get(Project, project_id)

    def get_target(self, project_id: UUID, target_id: UUID) -> Target | None:
        return self._session.scalar(
            select(Target).where(Target.id == target_id, Target.project_id == project_id)
        )

    def read_requests(self, project_id: UUID) -> Sequence[ReadRequest]:
        return self._session.scalars(
            select(ReadRequest)
            .where(ReadRequest.project_id == project_id)
            .order_by(ReadRequest.url)
        ).all()

    def lock_read_request(self, project_id: UUID, request_id: UUID) -> ReadRequest | None:
        return self._session.scalar(
            select(ReadRequest)
            .where(ReadRequest.id == request_id, ReadRequest.project_id == project_id)
            .with_for_update()
        )

    def commit(self) -> None:
        self._session.commit()

    def has_active_run(self, project_id: UUID) -> bool:
        query = select(DiscoveryRun.id).where(
            DiscoveryRun.project_id == project_id, DiscoveryRun.status.in_(ACTIVE_STATUSES)
        )
        return self._session.scalar(query.limit(1)) is not None

    def save(self, project: Project) -> Project:
        self._session.add(project)
        self._session.commit()
        self._session.refresh(project)
        return project

    def add_target(self, target: Target) -> Target:
        self._session.add(target)
        try:
            self._session.commit()
        except IntegrityError as error:
            self._session.rollback()
            constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
            if constraint == "uq_targets_project_id":
                raise DuplicateOrigin from error
            raise
        self._session.refresh(target)
        return target

    def delete(self, item: Project | Target) -> None:
        self._session.delete(item)
        self._session.commit()
