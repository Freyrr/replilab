from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from app.persistence.models import (
    BlueprintVersion,
    DiscoveryRun,
    Evidence,
    Finding,
    Project,
    Relation,
)

# Una run in coda o al lavoro non scade mai sotto i piedi del worker.
_IDLE = ("waiting_for_human", "paused", "completed", "completed_with_gaps", "failed", "cancelled")


class RetentionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def commit(self) -> None:
        self._session.commit()

    def projects(self) -> Sequence[tuple[UUID, int]]:
        rows = self._session.execute(
            select(Project.id, Project.retention_days).where(Project.retention_days.is_not(None))
        )
        return [(project_id, days) for project_id, days in rows if days is not None]

    def expired_runs(self, project_id: UUID, before: datetime) -> Sequence[DiscoveryRun]:
        last_use = func.coalesce(
            DiscoveryRun.finished_at, DiscoveryRun.heartbeat_at, DiscoveryRun.created_at
        )
        return self._session.scalars(
            select(DiscoveryRun)
            .where(
                DiscoveryRun.project_id == project_id,
                DiscoveryRun.status.in_(_IDLE),
                last_use < before,
            )
            .with_for_update(skip_locked=True)
        ).all()

    def expired_blueprints(
        self, project_id: UUID, before: datetime, oldest_source_run: datetime | None
    ) -> Sequence[BlueprintVersion]:
        """Un Blueprint contiene le prove di tutte le discovery fatte fino a quel momento."""
        expired = BlueprintVersion.created_at < before
        if oldest_source_run is not None:
            expired = or_(expired, BlueprintVersion.created_at >= oldest_source_run)
        return self._session.scalars(
            select(BlueprintVersion).where(and_(BlueprintVersion.project_id == project_id, expired))
        ).all()

    def delete(
        self,
        project_id: UUID,
        runs: Sequence[DiscoveryRun],
        blueprints: Sequence[BlueprintVersion],
    ) -> set[str]:
        """Elimina le righe e restituisce i file che nessun'altra riga usa più."""
        run_ids = [run.id for run in runs]
        files = {item.artifact_uri for item in blueprints} | set(
            self._session.scalars(select(Evidence.artifact_uri).where(Evidence.run_id.in_(run_ids)))
        )
        self._session.execute(
            delete(BlueprintVersion).where(BlueprintVersion.id.in_([b.id for b in blueprints]))
        )
        self._session.execute(delete(DiscoveryRun).where(DiscoveryRun.id.in_(run_ids)))
        return files - self._used(project_id)

    def _used(self, project_id: UUID) -> set[str]:
        return {
            uri
            for table in (Evidence, BlueprintVersion)
            for uri in self._session.scalars(
                select(table.artifact_uri).where(table.project_id == project_id)
            )
        }

    def forget_evidence(self, project_id: UUID) -> None:
        """Toglie i rimandi a prove eliminate: ciò che resta senza prove non è più dimostrato."""
        known = {
            str(item)
            for item in self._session.scalars(
                select(Evidence.id).where(Evidence.project_id == project_id)
            )
        }
        relations = self._session.scalars(
            select(Relation).where(Relation.project_id == project_id).with_for_update()
        ).all()
        findings = self._session.scalars(
            select(Finding).where(Finding.project_id == project_id).with_for_update()
        ).all()
        gone: dict[type[Relation | Finding], list[UUID]] = {Relation: [], Finding: []}
        items: list[Relation | Finding] = [*relations, *findings]
        for item in items:
            kept = [reference for reference in item.evidence if reference in known]
            if len(kept) == len(item.evidence):
                continue
            if not kept and item.status not in ("verified", "rejected"):
                gone[type(item)].append(item.id)
                continue
            item.evidence = kept
            if isinstance(item, Finding):
                item.needs_review = True
                item.version += 1
        self._session.flush()
        for table, ids in gone.items():
            self._session.execute(delete(table).where(table.id.in_(ids)))
