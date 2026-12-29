"""Vista tipizzata dei risultati approvabili, usata da tutte le esportazioni."""

from collections.abc import Iterable, Sequence
from uuid import UUID

from pydantic import BaseModel

from app.persistence.models import Finding, Relation
from app.schemas.findings import (
    ApiEndpointAttributes,
    EntityAttributes,
    FindingRead,
    RelationRead,
    WorkflowAttributes,
)


class Model(BaseModel):
    findings: list[FindingRead]
    relations: list[RelationRead]

    @classmethod
    def build(cls, findings: Sequence[Finding], relations: Iterable[Relation]) -> "Model":
        """Esclude ciò che una persona ha rifiutato e le relazioni che lo riguardano."""
        kept = [FindingRead.model_validate(f) for f in findings if f.status != "rejected"]
        ids = {finding.id for finding in kept}
        return cls(
            findings=kept,
            relations=[
                RelationRead.model_validate(r)
                for r in relations
                if r.source_id in ids and r.target_id in ids
            ],
        )

    def of(self, kind: str) -> list[FindingRead]:
        return [finding for finding in self.findings if finding.kind == kind]

    def get(self, finding_id: UUID) -> FindingRead:
        return next(finding for finding in self.findings if finding.id == finding_id)

    def endpoints(self) -> list[tuple[FindingRead, ApiEndpointAttributes]]:
        return [
            (f, f.attributes)
            for f in self.findings
            if isinstance(f.attributes, ApiEndpointAttributes)
        ]

    def entities(self) -> list[tuple[FindingRead, EntityAttributes]]:
        return [
            (f, f.attributes) for f in self.findings if isinstance(f.attributes, EntityAttributes)
        ]

    def workflows(self) -> list[tuple[FindingRead, WorkflowAttributes]]:
        return [
            (f, f.attributes) for f in self.findings if isinstance(f.attributes, WorkflowAttributes)
        ]

    def related(self, kind: str) -> list[RelationRead]:
        return [relation for relation in self.relations if relation.type == kind]
