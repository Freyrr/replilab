from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.domain.analysis.snapshot import Snapshot
from app.persistence.models import (
    ApiObservation,
    BlueprintVersion,
    Comparison,
    DiscoveryRun,
    Evidence,
    Finding,
    Page,
    Project,
    Relation,
    Review,
    UserAction,
)
from app.schemas.findings import AnalysisResult


class FindingRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def commit(self) -> None:
        self._session.commit()

    def project(self, project_id: UUID, lock: bool = False) -> Project | None:
        query = select(Project).where(Project.id == project_id)
        return self._session.scalar(query.with_for_update() if lock else query)

    def run(self, run_id: UUID) -> DiscoveryRun | None:
        return self._session.get(DiscoveryRun, run_id)

    def snapshot(self, project_id: UUID, run_id: UUID | None = None) -> Snapshot:
        """Dati di una run, oppure di tutte le run sull'applicazione sorgente."""
        query = select(DiscoveryRun).where(DiscoveryRun.project_id == project_id)
        query = query.where(
            DiscoveryRun.id == run_id if run_id else DiscoveryRun.target_purpose == "source"
        )
        runs = self._session.scalars(query.order_by(DiscoveryRun.created_at)).all()
        ids = [run.id for run in runs]
        return Snapshot(
            runs=runs,
            pages=self._session.scalars(
                select(Page).where(Page.run_id.in_(ids)).order_by(Page.observed_at, Page.url)
            ).all(),
            actions=self._session.scalars(
                select(UserAction)
                .where(UserAction.run_id.in_(ids), UserAction.status != "dismissed")
                .order_by(UserAction.created_at, UserAction.key)
            ).all(),
            observations=self._session.scalars(
                select(ApiObservation)
                .where(ApiObservation.run_id.in_(ids))
                .order_by(ApiObservation.observed_at, ApiObservation.id)
            ).all(),
        )

    def findings(self, project_id: UUID, kind: str | None = None) -> Sequence[Finding]:
        query = select(Finding).where(Finding.project_id == project_id)
        if kind:
            query = query.where(Finding.kind == kind)
        return self._session.scalars(query.order_by(Finding.kind, Finding.key)).all()

    def finding(self, finding_id: UUID, lock: bool = False) -> Finding | None:
        query = select(Finding).where(Finding.id == finding_id)
        return self._session.scalar(query.with_for_update() if lock else query)

    def relations(self, project_id: UUID) -> Sequence[Relation]:
        return self._session.scalars(
            select(Relation).where(Relation.project_id == project_id).order_by(Relation.type)
        ).all()

    def save_analysis(self, project_id: UUID, result: AnalysisResult) -> None:
        """Aggiorna i risultati senza perdere le decisioni prese dalle persone."""
        existing = {(f.kind, f.key): f for f in self.findings(project_id)}
        seen: dict[tuple[str, str], Finding] = {}
        for draft in result.findings:
            values = draft.model_dump(mode="json")
            attributes, evidence = values["attributes"], values["evidence"]
            finding = existing.get((draft.kind, draft.key))
            if finding is None:
                finding = Finding(
                    project_id=project_id,
                    kind=draft.kind,
                    key=draft.key,
                    name=draft.name,
                    description=draft.description,
                    status=draft.status,
                    derived_status=draft.status,
                    evidence=evidence,
                    attributes=attributes,
                )
                self._session.add(finding)
            else:
                changed = finding.attributes != attributes or finding.derived_status != draft.status
                if not finding.edited:
                    finding.name, finding.description = draft.name, draft.description
                finding.evidence, finding.attributes = evidence, attributes
                finding.derived_status = draft.status
                if finding.status not in ("verified", "rejected"):
                    finding.status = draft.status
                if changed:
                    finding.version += 1
                    finding.needs_review = True
            seen[(draft.kind, draft.key)] = finding
        for key, finding in existing.items():
            # Un risultato non più ricavabile resta solo se una persona l'ha valutato.
            if key not in seen and finding.status not in ("verified", "rejected"):
                self._session.delete(finding)
        self._session.flush()
        self._session.execute(delete(Relation).where(Relation.project_id == project_id))
        for relation in result.relations:
            source, target = seen.get(relation.source), seen.get(relation.target)
            if source is not None and target is not None:
                self._session.add(
                    Relation(
                        project_id=project_id,
                        type=relation.type,
                        source_id=source.id,
                        target_id=target.id,
                        status=relation.status,
                        evidence=[str(item) for item in relation.evidence],
                        attributes=relation.attributes,
                    )
                )
        self._session.commit()

    def add_review(self, review: Review) -> None:
        self._session.add(review)

    def reviews(self, project_id: UUID) -> Sequence[Review]:
        return self._session.scalars(
            select(Review).where(Review.project_id == project_id).order_by(Review.created_at.desc())
        ).all()

    def evidence(self, project_id: UUID) -> Sequence[Evidence]:
        return self._session.scalars(
            select(Evidence)
            .join(DiscoveryRun, Evidence.run_id == DiscoveryRun.id)
            .where(Evidence.project_id == project_id, DiscoveryRun.target_purpose == "source")
            .order_by(Evidence.observed_at, Evidence.id)
        ).all()

    # Blueprint e confronti
    def next_blueprint_number(self, project_id: UUID) -> int:
        query = select(func.max(BlueprintVersion.number)).where(
            BlueprintVersion.project_id == project_id
        )
        return (self._session.scalar(query) or 0) + 1

    def add_blueprint(self, blueprint: BlueprintVersion) -> None:
        self._session.add(blueprint)
        self._session.commit()

    def blueprints(self, project_id: UUID) -> Sequence[BlueprintVersion]:
        return self._session.scalars(
            select(BlueprintVersion)
            .where(BlueprintVersion.project_id == project_id)
            .order_by(BlueprintVersion.number.desc())
        ).all()

    def blueprint(self, blueprint_id: UUID) -> BlueprintVersion | None:
        return self._session.get(BlueprintVersion, blueprint_id)

    def add_comparison(self, comparison: Comparison) -> None:
        self._session.add(comparison)
        self._session.commit()

    def comparisons(self, project_id: UUID) -> Sequence[Comparison]:
        return self._session.scalars(
            select(Comparison)
            .where(Comparison.project_id == project_id)
            .order_by(Comparison.created_at.desc())
        ).all()
