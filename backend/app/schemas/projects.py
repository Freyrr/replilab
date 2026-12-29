from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


def _text(minimum: int, maximum: int) -> StringConstraints:
    # PostgreSQL non accetta il carattere NUL nei testi.
    return StringConstraints(
        strip_whitespace=True, min_length=minimum, max_length=maximum, pattern=r"^[^\x00]*$"
    )


Name = Annotated[str, _text(1, 120)]
Description = Annotated[str, _text(0, 2000)]
# "resource": API o CDN usata dalle pagine, caricata ma mai esplorata.
# "login": sito di accesso (SSO), aperto solo per far entrare la persona.
Purpose = Literal["source", "reconstruction", "resource", "login"]


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    description: Description = ""


class ProjectUpdate(ProjectCreate):
    """Sostituisce per intero i campi modificabili."""

    description: Description
    writes_enabled: bool
    # Obbligatorio anche se nullo: dimenticarlo non deve cambiare la scadenza.
    retention_days: Annotated[int, Field(ge=1, le=3650)] | None


class TargetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_url: Annotated[str, StringConstraints(min_length=1, max_length=2000)]
    authorization_note: Annotated[str, _text(1, 500)]
    authorization_confirmed: Literal[True]
    purpose: Purpose = "source"


class TargetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    origin: str
    start_url: str
    authorization_note: str
    private_exception: bool
    purpose: Purpose
    created_at: datetime


class ReadApproval(BaseModel):
    model_config = ConfigDict(extra="forbid")

    read_only_confirmed: Literal[True]


class ReadDecision(BaseModel):
    at: datetime
    approved: bool
    by: str


class ReadRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    url: str
    page_url: str
    from_row: bool
    approved: bool
    history: list[ReadDecision]
    created_at: datetime


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str
    writes_enabled: bool
    retention_days: int | None
    created_at: datetime
    updated_at: datetime
    targets: list[TargetRead]
