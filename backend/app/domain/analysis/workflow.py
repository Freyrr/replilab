"""Stati e transizioni: osservate solo se un'azione approvata le ha mostrate."""

import re
from dataclasses import dataclass, field
from uuid import UUID

from app.domain.analysis.functional import action_key
from app.domain.analysis.semantic import collect_entities, record_label
from app.domain.analysis.snapshot import (
    Snapshot,
    action_evidence,
    entity_name,
    page_evidence,
    resource_of,
)
from app.schemas.findings import (
    AnalysisResult,
    DraftStatus,
    FindingDraft,
    RelationDraft,
    Transition,
    WorkflowAttributes,
    WorkflowState,
)

_STATE_FIELD = re.compile(r"(?i)^(status|state|stato|phase|fase|stage)$")
# `state_id` no: negli indirizzi è la provincia.
_STATE_RECORD = re.compile(r"(?i)^(status|stato|phase|fase|stage)(_id)?$")


@dataclass
class _Workflow:
    column: str = "status"
    states: dict[str, DraftStatus] = field(default_factory=dict)
    transitions: dict[tuple[str | None, str], Transition] = field(default_factory=dict)
    evidence: list[UUID] = field(default_factory=list)
    features: dict[str, list[UUID]] = field(default_factory=dict)

    def state(self, name: str, status: DraftStatus) -> None:
        if self.states.get(name) != "observed":
            self.states[name] = status

    def transition(self, source: str | None, target: str, label: str, status: DraftStatus) -> None:
        current = self.transitions.get((source, target))
        if current is None or current.status != "observed":
            self.transitions[(source, target)] = Transition(
                source=source, target=target, trigger=label, status=status
            )

    def current(self, facts: dict[str, str]) -> str | None:
        named = [value for key, value in facts.items() if _STATE_FIELD.match(key)]
        return next((value for value in named if value in self.states), None)


def analyze_workflows(snapshot: Snapshot) -> AnalysisResult:
    workflows: dict[str, _Workflow] = {}

    for name, entity in collect_entities(snapshot).items():
        for column in dict.fromkeys([*entity.schema.get("properties", {}), *entity.declared]):
            values = [row.get(column) for row in entity.samples]
            if _STATE_FIELD.match(column):
                states = {value for value in values if isinstance(value, str) and value}
            elif not _STATE_RECORD.match(column):
                continue
            else:
                states = set()
            if _STATE_RECORD.match(column):
                linked = [value for value in values if isinstance(value, dict | list)]
                states |= {label for value in linked if (label := record_label(value))}
            declared = entity.declared[column][0].values if column in entity.declared else []
            if states or declared:
                workflow = workflows.setdefault(name, _Workflow(column=column))
                workflow.evidence += entity.evidence
                for state in states:
                    workflow.state(state, "observed")
                for state in declared:
                    workflow.state(state, "inferred")

    # I pulsanti che inviano un valore di stato rivelano le transizioni possibili.
    offered = []
    for page in snapshot.usable_pages:
        for form in page.components.get("forms", []):
            for submit in form["submits"]:
                if _STATE_FIELD.match(submit["name"]) and submit["value"]:
                    name = entity_name(resource_of(page.template))
                    workflow = workflows.setdefault(name, _Workflow(column=submit["name"]))
                    workflow.state(submit["value"], "inferred")
                    workflow.evidence += page_evidence(page)
                    offered.append((workflow, page.facts, submit))
    for workflow, facts, submit in offered:
        if source := workflow.current(facts):
            workflow.transition(source, submit["value"], submit["label"], "inferred")

    for action in snapshot.actions:
        name = entity_name(resource_of(action.endpoint))
        if name not in workflows:
            continue
        workflow = workflows[name]
        value = action.submit.get("value", "")
        if value in workflow.states:
            workflow.features[action_key(action)] = action_evidence(action) or workflow.evidence
        if action.status != "done":
            continue
        before = workflow.current(action.result.get("facts_before", {}))
        after_facts = action.result.get("facts_after", {})
        after = next((v for k, v in after_facts.items() if _STATE_FIELD.match(k)), None)
        if after is None or after == before:
            continue
        workflow.state(after, "observed")
        workflow.transition(before, after, action.label, "observed")
        workflow.evidence = [*action_evidence(action), *workflow.evidence]
        workflow.features[action_key(action)] = action_evidence(action)

    findings, relations = [], []
    for name, workflow in sorted(workflows.items()):
        unseen = sum(t.status != "observed" for t in workflow.transitions.values())
        findings.append(
            FindingDraft(
                key=f"workflow:{name}",
                name=f"Ciclo di vita di {name}",
                description=(
                    f"{len(workflow.states)} stati e {len(workflow.transitions)} transizioni, "
                    f"di cui {unseen} non osservate direttamente."
                ),
                status="inferred",
                evidence=workflow.evidence,
                attributes=WorkflowAttributes(
                    resource=name,
                    field=workflow.column,
                    states=[
                        WorkflowState(name=state, status=status)
                        for state, status in sorted(workflow.states.items())
                    ],
                    transitions=sorted(
                        workflow.transitions.values(), key=lambda t: (t.source or "", t.target)
                    ),
                ),
            )
        )
        relations += [
            RelationDraft(
                type="FEATURE_IMPLEMENTED_BY_WORKFLOW",
                source=("feature", feature),
                target=("workflow", f"workflow:{name}"),
                status="inferred",
                evidence=evidence,
            )
            for feature, evidence in sorted(workflow.features.items())
        ]
    return AnalysisResult(findings=findings, relations=relations)
