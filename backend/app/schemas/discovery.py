from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.core.i18n import Translated, TranslatedName, localize, tr

RunStatus = Literal[
    "created",
    "queued",
    "running",
    "waiting_for_human",
    "synthesizing",
    "paused",
    "completed",
    "completed_with_gaps",
    "failed",
    "cancelled",
]
ACTIVE_STATUSES: tuple[RunStatus, ...] = (
    "created",
    "queued",
    "running",
    "waiting_for_human",
    "synthesizing",
    "paused",
)
ActionStatus = Literal["candidate", "approved", "running", "done", "blocked", "failed", "dismissed"]


class RunLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_pages: int = Field(default=50, ge=1, le=500)
    max_depth: int = Field(default=5, ge=0, le=20)
    # Quante pagine visitare per ogni modello di percorso, es. /orders/{id}.
    max_per_template: int = Field(default=5, ge=1, le=100)
    max_interactions: int = Field(default=30, ge=0, le=300)
    delay_ms: int = Field(default=500, ge=0, le=60_000)
    max_minutes: int = Field(default=20, ge=1, le=240)


class RunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_id: UUID
    role_label: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] = ""
    limits: RunLimits = Field(default_factory=RunLimits)


class RequestedField(BaseModel):
    name: str
    type: str
    label: str


# Campo aggiunto da Replilab: la pagina lo mostrerà solo dopo il nome utente.
NEXT_PASSWORD = "replilab:next-password"  # noqa: S105


class HumanRequest(BaseModel):
    """Ciò che la run chiede a una persona per proseguire."""

    kind: Literal["login", "one_time_code"]
    message: str
    page_url: str
    form_selector: str
    submit_selector: str
    form_action: str
    fields: list[RequestedField]
    hidden: list[str] = []


FormValue = Annotated[str, StringConstraints(max_length=5000)]


class HumanInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skip: bool = False
    values: dict[str, FormValue] = Field(default_factory=dict, max_length=100)


class ActionApproval(BaseModel):
    model_config = ConfigDict(extra="forbid")

    values: dict[str, FormValue] = Field(default_factory=dict, max_length=100)


class RunProgress(BaseModel):
    pending: int = 0
    done: int = 0
    failed: int = 0
    skipped: int = 0


class RunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    target_origin: str
    target_purpose: str
    status: RunStatus
    role_label: str
    limits: RunLimits
    stop_request: str | None
    human_request: HumanRequest | None
    has_session: bool
    gaps: list[Translated]
    error: Translated | None
    created_at: datetime
    finished_at: datetime | None
    progress: RunProgress = Field(default_factory=RunProgress)

    @field_validator("human_request")
    @classmethod
    def translate(cls, request: HumanRequest | None) -> HumanRequest | None:
        return request and request.model_copy(update={"message": tr(request.message)})


class CrawlItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    url: str
    depth: int
    status: str
    detail: Translated | None


class EvidenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    page_id: UUID | None
    action_id: UUID | None
    evidence_type: str
    source_url: str
    content_hash: str
    excerpt: str
    details: dict[str, Any]
    capture_method: str
    sensitivity_level: str
    observed_at: datetime


class PageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    url: str
    template: str
    title: str
    heading: str
    status_code: int
    depth: int
    authenticated: bool
    login_required: bool
    components: dict[str, Any]
    facts: dict[str, str]
    observed_at: datetime
    evidence: list[EvidenceRead]


class ActionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    run_id: UUID
    page_id: UUID
    kind: str
    label: TranslatedName
    page_url: str
    method: str
    endpoint: str
    fields: list[dict[str, Any]]
    submit: dict[str, Any]
    status: ActionStatus
    result: dict[str, Any]
    executed_at: datetime | None

    @field_validator("result")
    @classmethod
    def translate(cls, result: dict[str, Any]) -> dict[str, Any]:
        translated: dict[str, Any] = localize(result, frozenset({"error"}))
        return translated
