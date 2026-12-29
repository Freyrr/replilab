"""Comandi e letture dell'API. L'esecuzione avviene nel worker (runner.py)."""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from app.core.errors import ConflictError, NotFoundError, RejectedError
from app.persistence.models import CrawlItem, DiscoveryRun, Evidence, Page, UserAction
from app.persistence.repositories.discovery import ActiveRunExists, DiscoveryRepository
from app.schemas.discovery import (
    ActionApproval,
    HumanInput,
    HumanRequest,
    RunCreate,
    RunRead,
)
from app.services.secrets import SecretBox

FINISHED = ("completed", "completed_with_gaps")


class DiscoveryService:
    def __init__(self, repository: DiscoveryRepository, secrets: SecretBox) -> None:
        self._repository = repository
        self._secrets = secrets

    def _require_project(self, project_id: UUID) -> None:
        if self._repository.project(project_id) is None:
            raise NotFoundError("Progetto inesistente")

    def _run(self, run_id: UUID, lock: bool = True) -> DiscoveryRun:
        run = self._repository.run(run_id, lock)
        if run is None:
            raise NotFoundError("Discovery inesistente")
        return run

    def _read(self, run: DiscoveryRun) -> RunRead:
        return RunRead.model_validate(
            {
                **{name: getattr(run, name) for name in RunRead.model_fields if hasattr(run, name)},
                "has_session": run.session_state is not None,
                "progress": self._repository.progress(run.id),
            }
        )

    def _commit(self) -> None:
        try:
            self._repository.commit()
        except ActiveRunExists as error:
            raise ConflictError("C'è già un'altra discovery in corso") from error

    def _save(self, run: DiscoveryRun) -> RunRead:
        self._commit()
        self._repository.refresh(run)
        return self._read(run)

    def start(self, project_id: UUID, data: RunCreate) -> RunRead:
        self._require_project(project_id)
        target = self._repository.target(project_id, data.target_id)
        if target is None:
            raise NotFoundError("Target inesistente")
        if target.purpose == "resource":
            raise RejectedError("Un servizio collegato non si esplora: scegli l'applicazione")
        if target.purpose == "login":
            raise RejectedError("Un sito di accesso non si esplora: scegli l'applicazione")
        run = DiscoveryRun(
            project_id=project_id,
            target_id=target.id,
            target_origin=target.origin,
            target_purpose=target.purpose,
            role_label=data.role_label,
            limits=data.limits.model_dump(),
        )
        try:
            return self._read(self._repository.create_run(run, target.start_url))
        except ActiveRunExists as error:
            raise ConflictError("C'è già una discovery in corso per questo progetto") from error

    def get(self, run_id: UUID) -> RunRead:
        return self._read(self._run(run_id, lock=False))

    def list(self, project_id: UUID) -> list[RunRead]:
        self._require_project(project_id)
        return [self._read(run) for run in self._repository.runs(project_id)]

    def pause(self, run_id: UUID) -> RunRead:
        run = self._run(run_id)
        if run.status == "queued":
            run.status = "paused"
        elif run.status == "running":
            run.stop_request = "pause"
        else:
            raise ConflictError("Questa discovery non è in esecuzione")
        return self._save(run)

    def resume(self, run_id: UUID) -> RunRead:
        run = self._run(run_id)
        if run.status not in ("paused", "failed"):
            raise ConflictError("Si può riprendere solo una discovery sospesa o interrotta")
        run.status = "waiting_for_human" if run.human_request else "queued"
        run.stop_request = run.error = None
        return self._save(run)

    def cancel(self, run_id: UUID) -> RunRead:
        run = self._run(run_id)
        if run.status in ("running", "synthesizing"):
            run.stop_request = "cancel"
        elif run.status in ("created", "queued", "paused", "waiting_for_human"):
            run.status, run.finished_at = "cancelled", datetime.now(UTC)
            run.human_request = run.human_input = run.session_state = None
        else:
            raise ConflictError("Questa discovery è già terminata")
        return self._save(run)

    def answer(self, run_id: UUID, data: HumanInput) -> RunRead:
        run = self._run(run_id)
        if run.status != "waiting_for_human" or run.human_request is None:
            raise ConflictError("Questa discovery non attende risposte")
        request = HumanRequest.model_validate(run.human_request)
        if not data.skip and set(data.values) != {field.name for field in request.fields}:
            raise RejectedError("I campi inviati non corrispondono a quelli richiesti")
        run.human_input = self._secrets.seal(data.model_dump())
        run.status = "queued"
        return self._save(run)

    def revoke_session(self, run_id: UUID) -> RunRead:
        run = self._run(run_id)
        if run.status in ("running", "synthesizing"):
            raise ConflictError("Sospendi prima la discovery")
        run.session_state = None
        return self._save(run)

    def items(self, run_id: UUID) -> Sequence[CrawlItem]:
        return self._repository.items(self._run(run_id, lock=False).id)

    def pages(self, project_id: UUID, run_id: UUID | None) -> Sequence[Page]:
        self._require_project(project_id)
        return self._repository.pages(project_id, run_id)

    def actions(self, project_id: UUID, run_id: UUID | None) -> Sequence[UserAction]:
        self._require_project(project_id)
        return self._repository.actions(project_id, run_id)

    def evidence_list(self, project_id: UUID, run_id: UUID | None) -> Sequence[Evidence]:
        self._require_project(project_id)
        return self._repository.evidence_list(project_id, run_id)

    def evidence(self, evidence_id: UUID) -> Evidence:
        evidence = self._repository.evidence(evidence_id)
        if evidence is None:
            raise NotFoundError("Evidenza inesistente")
        return evidence

    def _action(self, action_id: UUID) -> UserAction:
        action = self._repository.action(action_id, lock=True)
        if action is None:
            raise NotFoundError("Azione inesistente")
        if action.status not in ("candidate", "blocked", "failed", "done", "dismissed"):
            raise ConflictError("Azione già approvata o in corso")
        return action

    def approve(self, action_id: UUID, data: ActionApproval) -> UserAction:
        """Un'approvazione vale per una sola esecuzione, con quei valori."""
        action = self._action(action_id)
        project = self._repository.project(action.project_id)
        if project is None or not project.writes_enabled:
            raise ConflictError("Le azioni con effetti sono disattivate per questo progetto")
        visible = [field for field in action.fields if field["type"] != "hidden"]
        unusable = [f for f in visible if f.get("custom") or f["type"] == "file"]
        if needed := [f["label"] or f["name"] for f in unusable if f["required"]]:
            raise RejectedError(f"Campi obbligatori che non so compilare: {', '.join(needed)}")
        expected = {field["name"] for field in visible if field not in unusable}
        if not set(data.values) <= expected:
            raise RejectedError("Sono stati inviati campi non previsti dal modulo")
        missing = [
            field["label"] or field["name"]
            for field in action.fields
            if field["name"] in expected
            and field["required"]
            and not data.values.get(field["name"], "").strip()
        ]
        if missing:
            raise RejectedError(f"Campi obbligatori mancanti: {', '.join(missing)}")
        run = self._run(action.run_id)
        if run.status in FINISHED:
            run.status, run.finished_at = "queued", None
        elif run.status not in ("queued", "running", "paused", "waiting_for_human"):
            raise ConflictError("La discovery di questa azione non può essere ripresa")
        action.status, action.approved_at = "approved", datetime.now(UTC)
        action.input = self._secrets.seal(data.values)
        self._commit()
        return action

    def dismiss(self, action_id: UUID) -> UserAction:
        action = self._action(action_id)
        action.status = "dismissed"
        self._repository.commit()
        return action
