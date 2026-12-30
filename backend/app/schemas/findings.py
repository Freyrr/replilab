"""Contratti versionati dei risultati di analisi, uno schema per tipo."""

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.core.i18n import localize, tr, tr_name

SCHEMA_VERSION = "1.0"
FindingStatus = Literal["observed", "inferred", "hypothesis", "verified", "rejected"]
DraftStatus = Literal["observed", "inferred", "hypothesis"]
FindingKind = Literal[
    "feature",
    "use_case",
    "business_rule",
    "api_endpoint",
    "entity",
    "workflow",
    "role",
    "permission",
]
RelationType = Literal[
    "FEATURE_USES_ENDPOINT",
    "ENDPOINT_READS_ENTITY",
    "ENDPOINT_WRITES_ENTITY",
    "ENTITY_RELATES_TO_ENTITY",
    "FEATURE_IMPLEMENTED_BY_WORKFLOW",
    "ROLE_HAS_PERMISSION",
]


class Suggestion(BaseModel):
    """Proposta di un modello linguistico: resta separata dai dati osservati."""

    name: str
    description: str
    model: str
    prompt_version: str


class FeatureAttributes(BaseModel):
    kind: Literal["feature"] = "feature"
    category: Literal["access", "view", "action", "interaction", "list"]
    template: str
    method: str = ""
    endpoint: str = ""
    fields: list[str] = []
    requires_login: bool | None = None
    roles: list[str] = []
    suggestion: Suggestion | None = None


class UseCaseAttributes(BaseModel):
    kind: Literal["use_case"] = "use_case"
    feature: str
    actors: list[str]
    preconditions: list[str]
    steps: list[str]
    postconditions: list[str]


class BusinessRuleAttributes(BaseModel):
    kind: Literal["business_rule"] = "business_rule"
    subject: str
    field: str = ""
    rule: Literal[
        "required",
        "max_length",
        "range",
        "step",
        "pattern",
        "allowed_values",
        "suggested_values",
        "record_list",
        "multiple",
        "file_types",
        "login_required",
    ]
    value: Any = None


class ApiEndpointAttributes(BaseModel):
    kind: Literal["api_endpoint"] = "api_endpoint"
    method: str
    template: str
    statuses: list[int]
    query: list[str]
    request_content_types: list[str] = []
    request_schema: dict[str, Any] | None
    responses: dict[str, dict[str, Any]]
    credentials_sent: bool
    observations: int


class EntityAttribute(BaseModel):
    name: str
    types: list[str]
    required: bool
    identifier: bool
    status: DraftStatus
    sources: list[str]
    # Scritta mostrata nell'interfaccia.
    label: str = ""
    # Entità a cui rimanda, anche quando non è stata osservata; `many` se sono più d'una.
    references: str = ""
    many: bool = False
    # Valori ammessi dichiarati dall'applicazione.
    values: list[str] = []


class EntityAttributes(BaseModel):
    kind: Literal["entity"] = "entity"
    resource: str
    attributes: list[EntityAttribute]
    suggestion: Suggestion | None = None


class WorkflowState(BaseModel):
    name: str
    status: DraftStatus


class Transition(BaseModel):
    source: str | None
    target: str
    trigger: str
    status: DraftStatus


class WorkflowAttributes(BaseModel):
    kind: Literal["workflow"] = "workflow"
    resource: str
    field: str
    states: list[WorkflowState]
    transitions: list[Transition]


class RoleAttributes(BaseModel):
    kind: Literal["role"] = "role"
    authenticated: bool
    runs: int


class PermissionAttributes(BaseModel):
    kind: Literal["permission"] = "permission"
    role: str
    feature: str
    access: Literal["allowed", "denied", "not_seen"]


Attributes = Annotated[
    FeatureAttributes
    | UseCaseAttributes
    | BusinessRuleAttributes
    | ApiEndpointAttributes
    | EntityAttributes
    | WorkflowAttributes
    | RoleAttributes
    | PermissionAttributes,
    Field(discriminator="kind"),
]


class FindingDraft(BaseModel):
    """`key` è stabile tra le analisi: identifica lo stesso oggetto nel tempo."""

    key: str
    name: str
    description: str = ""
    status: DraftStatus
    evidence: list[UUID] = []
    attributes: Attributes

    @property
    def kind(self) -> FindingKind:
        return self.attributes.kind

    @model_validator(mode="after")
    def evidence_first(self) -> "FindingDraft":
        self.evidence = list(dict.fromkeys(self.evidence))[:20]
        if not self.evidence:
            self.status = "hypothesis"
        return self


class RelationDraft(BaseModel):
    type: RelationType
    source: tuple[FindingKind, str]
    target: tuple[FindingKind, str]
    status: DraftStatus
    evidence: list[UUID] = []
    attributes: dict[str, Any] = {}

    @model_validator(mode="after")
    def evidence_first(self) -> "RelationDraft":
        self.evidence = list(dict.fromkeys(self.evidence))[:20]
        if not self.evidence:
            self.status = "hypothesis"
        return self


class AnalysisResult(BaseModel):
    schema_version: str = SCHEMA_VERSION
    findings: list[FindingDraft] = []
    relations: list[RelationDraft] = []
    warnings: list[str] = []


class FindingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: FindingKind
    key: str
    name: str
    description: str
    status: FindingStatus
    needs_review: bool
    version: int
    evidence: list[UUID]
    attributes: Attributes
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def translate(self) -> "FindingRead":
        self.name, self.description = tr_name(self.name), tr(self.description)
        attributes = self.attributes
        if isinstance(attributes, FeatureAttributes):
            attributes.roles = [tr(role) for role in attributes.roles]
        elif isinstance(attributes, UseCaseAttributes):
            attributes.actors = [tr(role) for role in attributes.actors]
            attributes.preconditions = [tr(step) for step in attributes.preconditions]
            attributes.steps = [tr(step) for step in attributes.steps]
            attributes.postconditions = [tr(step) for step in attributes.postconditions]
        elif isinstance(attributes, PermissionAttributes):
            role, separator, feature = self.name.partition(": ")
            self.name = tr(role) + separator + tr_name(feature)
            attributes.role = tr(attributes.role)
        return self


class RelationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    type: RelationType
    source_id: UUID
    target_id: UUID
    status: DraftStatus
    evidence: list[UUID]
    attributes: dict[str, Any]

    @model_validator(mode="after")
    def translate(self) -> "RelationRead":
        self.attributes = localize(self.attributes, frozenset({"reason"}))
        return self


class ReviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_id: UUID
    version: int
    decision: Literal["verified", "rejected", "reopened"]
    name: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
        | None
    ) = None
    description: Annotated[str, StringConstraints(max_length=5000)] | None = None
    note: Annotated[str, StringConstraints(max_length=2000)] = ""


class ReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    finding_id: UUID
    finding_version: int
    decision: str
    note: str
    changes: dict[str, Any]
    created_at: datetime
