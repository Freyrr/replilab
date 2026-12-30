from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.core.i18n import Translated


class BlueprintRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    number: int
    schema_version: str
    content_hash: str
    valid: bool
    problems: list[Translated]
    summary: dict[str, Any]
    created_at: datetime


class ComparisonCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_run_id: UUID
    reconstruction_run_id: UUID


class ComparisonRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_run_id: UUID
    reconstruction_run_id: UUID
    metrics: dict[str, Any]
    warnings: list[Translated]
    checks: list[dict[str, Any]]
    corrective_tasks: list[dict[str, Any]] = []
    created_at: datetime
