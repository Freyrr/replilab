"""Scadenza dei dati raccolti, scelta progetto per progetto (ADR-017)."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from app.persistence.repositories.retention import RetentionRepository
from app.services.artifacts import ArtifactStore


@dataclass(frozen=True)
class Expired:
    project_id: UUID
    runs: list[UUID]
    blueprints: int
    # Le discovery dell'applicazione sorgente alimentano il modello: va ricalcolato.
    model_changed: bool


class RetentionService:
    def __init__(self, repository: RetentionRepository, artifacts: ArtifactStore) -> None:
        self._repository = repository
        self._artifacts = artifacts

    def sweep(self, now: datetime) -> list[Expired]:
        results = []
        for project_id, days in self._repository.projects():
            before = now - timedelta(days=days)
            runs = self._repository.expired_runs(project_id, before)
            source = [run.created_at for run in runs if run.target_purpose == "source"]
            blueprints = self._repository.expired_blueprints(
                project_id, before, min(source, default=None)
            )
            if runs or blueprints:
                expired = Expired(
                    project_id, [run.id for run in runs], len(blueprints), bool(source)
                )
                files = self._repository.delete(project_id, runs, blueprints)
                self._repository.forget_evidence(project_id)
                # Prima i file: se qualcosa si interrompe le righe restano e si riprova.
                for uri in files:
                    self._artifacts.delete(uri)
                results.append(expired)
            self._repository.commit()
        return results
