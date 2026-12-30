"""Letture del modello, revisioni umane, Blueprint e confronti."""

from collections import defaultdict
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from app.core.errors import ConflictError, NotFoundError, RejectedError
from app.core.i18n import localize, tr, tr_name
from app.domain.analysis.coverage import coverage
from app.domain.reconstruction.blueprint import SCHEMA_VERSION, Blueprint
from app.domain.reconstruction.comparison import Comparator
from app.persistence.models import (
    BlueprintVersion,
    Comparison,
    CrawlItem,
    DiscoveryRun,
    Finding,
    Project,
    Relation,
    Review,
)
from app.persistence.repositories.discovery import DiscoveryRepository
from app.persistence.repositories.findings import FindingRepository
from app.schemas.findings import ReviewCreate, WorkflowAttributes
from app.schemas.reconstruction import ComparisonCreate, ComparisonRead
from app.services.artifacts import ArtifactStore
from app.services.export.diagrams import bpmn_process, er_diagram, state_diagram
from app.services.export.model import Model
from app.services.export.ontology import Ontology
from app.services.export.openapi import build_openapi

COMPARABLE = ("completed", "completed_with_gaps")


class ModelService:
    def __init__(
        self,
        repository: FindingRepository,
        discovery: DiscoveryRepository,
        artifacts: ArtifactStore,
    ) -> None:
        self._repository = repository
        self._discovery = discovery
        self._artifacts = artifacts

    def _project(self, project_id: UUID, lock: bool = False) -> Project:
        project = self._repository.project(project_id, lock)
        if project is None:
            raise NotFoundError("Progetto inesistente")
        return project

    def _model(self, project_id: UUID) -> Model:
        return Model.build(
            self._repository.findings(project_id), self._repository.relations(project_id)
        )

    def findings(self, project_id: UUID, kind: str | None = None) -> Sequence[Finding]:
        self._project(project_id)
        return self._repository.findings(project_id, kind)

    def relations(self, project_id: UUID) -> Sequence[Relation]:
        self._project(project_id)
        return self._repository.relations(project_id)

    # Revisioni
    def review(self, data: ReviewCreate) -> Finding:
        finding = self._repository.finding(data.finding_id, lock=True)
        if finding is None:
            raise NotFoundError("Elemento inesistente")
        if finding.version != data.version:
            raise ConflictError("L'elemento è cambiato: ricarica e valuta la nuova versione")
        changes: dict[str, Any] = {}
        for field in ("name", "description"):
            value, current = getattr(data, field), getattr(finding, field)
            # Chi legge in un'altra lingua rimanda la traduzione: non è una correzione.
            if value is not None and value not in (current, tr(current), tr_name(current)):
                changes[field] = {"from": current, "to": value}
                setattr(finding, field, value)
                finding.edited = True
        self._repository.add_review(
            Review(
                project_id=finding.project_id,
                finding_id=finding.id,
                finding_version=finding.version,
                decision=data.decision,
                note=data.note,
                changes=changes,
            )
        )
        finding.status = finding.derived_status if data.decision == "reopened" else data.decision
        finding.needs_review = data.decision == "reopened"
        finding.version += 1
        self._repository.commit()
        return finding

    def reviews(self, project_id: UUID) -> Sequence[Review]:
        self._project(project_id)
        return self._repository.reviews(project_id)

    # Esportazioni singole
    def _source_origin(self, project_id: UUID) -> str:
        runs = self._repository.snapshot(project_id).runs
        if not runs:
            raise ConflictError("Serve prima una discovery dell'applicazione sorgente")
        return runs[0].target_origin

    def openapi(self, project_id: UUID) -> dict[str, Any]:
        project = self._project(project_id)
        return build_openapi(self._model(project_id), project.name, self._source_origin(project_id))

    def er_diagram(self, project_id: UUID) -> str:
        self._project(project_id)
        return er_diagram(self._model(project_id))

    def ontology(self, project_id: UUID, name: str) -> str:
        self._project(project_id)
        graph = getattr(Ontology(project_id, self._model(project_id)), name)
        return str(graph.serialize(format="turtle"))

    def workflow_diagram(self, finding_id: UUID, bpmn: bool) -> str:
        finding = self._repository.finding(finding_id)
        if finding is None or finding.kind != "workflow":
            raise NotFoundError("Workflow inesistente")
        workflow = WorkflowAttributes.model_validate(finding.attributes)
        return bpmn_process(tr_name(finding.name), workflow) if bpmn else state_diagram(workflow)

    def _items(self, runs: Sequence[DiscoveryRun]) -> list[CrawlItem]:
        """Un elemento per URL: se una run l'ha visitato, conta come visitato."""
        best: dict[str, CrawlItem] = {}
        for run in runs:
            for item in self._discovery.items(run.id):
                if item.url not in best or item.status == "done":
                    best[item.url] = item
        return [best[url] for url in sorted(best)]

    def coverage(self, project_id: UUID) -> dict[str, Any]:
        self._project(project_id)
        snapshot = self._repository.snapshot(project_id)
        return coverage(snapshot, self._items(snapshot.runs), self._model(project_id))

    # Blueprint
    def create_blueprint(self, project_id: UUID) -> BlueprintVersion:
        project = self._project(project_id, lock=True)
        snapshot = self._repository.snapshot(project_id)
        if not snapshot.pages:
            raise ConflictError("Serve prima una discovery dell'applicazione sorgente")
        number = self._repository.next_blueprint_number(project_id)
        blueprint = Blueprint(
            project,
            number,
            snapshot,
            self._items(snapshot.runs),
            self._model(project_id),
            self._repository.evidence(project_id),
            self._artifacts.read,
        )
        uri, digest = self._artifacts.save(project_id, blueprint.archive(), "zip")
        version = BlueprintVersion(
            project_id=project_id,
            number=number,
            schema_version=SCHEMA_VERSION,
            artifact_uri=uri,
            content_hash=digest,
            valid=not blueprint.problems,
            problems=blueprint.problems,
            summary=blueprint.summary,
        )
        self._repository.add_blueprint(version)
        return version

    def blueprints(self, project_id: UUID) -> Sequence[BlueprintVersion]:
        self._project(project_id)
        return self._repository.blueprints(project_id)

    def blueprint(self, blueprint_id: UUID) -> BlueprintVersion:
        blueprint = self._repository.blueprint(blueprint_id)
        if blueprint is None:
            raise NotFoundError("Blueprint inesistente")
        return blueprint

    # Confronti
    def compare(self, project_id: UUID, data: ComparisonCreate) -> ComparisonRead:
        self._project(project_id)
        for run_id, purpose in (
            (data.source_run_id, "source"),
            (data.reconstruction_run_id, "reconstruction"),
        ):
            run = self._repository.run(run_id)
            if run is None or run.project_id != project_id:
                raise NotFoundError("Discovery inesistente")
            if run.target_purpose != purpose:
                raise RejectedError("Servono una discovery sorgente e una della ricostruzione")
            if run.status not in COMPARABLE:
                raise ConflictError("Si possono confrontare solo discovery completate")
        result = Comparator(
            self._repository.snapshot(project_id, data.source_run_id),
            self._repository.snapshot(project_id, data.reconstruction_run_id),
            self._artifacts.read,
        ).run()
        values = result.model_dump(mode="json")
        comparison = Comparison(
            project_id=project_id,
            source_run_id=data.source_run_id,
            reconstruction_run_id=data.reconstruction_run_id,
            **values,
        )
        self._repository.add_comparison(comparison)
        return self._read_comparison(comparison)

    def comparisons(self, project_id: UUID) -> list[ComparisonRead]:
        self._project(project_id)
        return [self._read_comparison(item) for item in self._repository.comparisons(project_id)]

    @staticmethod
    def _read_comparison(comparison: Comparison) -> ComparisonRead:
        read = ComparisonRead.model_validate(comparison)
        groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for check in comparison.checks:
            if not check["passed"]:
                subject = check["subject"].split(":")[0].split(" (")[0]
                groups[(check["category"], subject)].append(check)
        order = {"high": 0, "medium": 1, "low": 2}
        ranked = sorted(groups.items(), key=lambda item: min(order[c["severity"]] for c in item[1]))
        read.corrective_tasks = [
            {
                "id": f"C{number:03}",
                "title": tr(f"Correggi {category}: {subject}"),
                "severity": min((c["severity"] for c in checks), key=lambda s: order[s]),
                "criteria": [
                    tr(f"{c['subject']}: atteso {c['expected']}, trovato {c['actual']}")
                    for c in map(_translate_check, checks)
                ],
                "status": "proposed",
            }
            for number, ((category, subject), checks) in enumerate(ranked, 1)
        ]
        read.checks = [_translate_check(check) for check in comparison.checks]
        read.metrics = localize(read.metrics, frozenset({"note"}))
        return read


def _translate_check(check: dict[str, Any]) -> dict[str, Any]:
    # Le differenze di struttura sono un elenco: si traducono una per una.
    actual = "; ".join(tr(part) for part in check["actual"].split("; "))
    return {
        **check,
        "subject": tr(check["subject"]),
        "expected": tr(check["expected"]),
        "actual": actual,
    }
