import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from uuid import UUID

from app.persistence.models import ApiObservation, DiscoveryRun, Page, UserAction
from app.services.crawler.urls import split_origin


@dataclass(frozen=True)
class Snapshot:
    """Tutto ciò che è stato osservato sull'applicazione sorgente."""

    runs: Sequence[DiscoveryRun]
    pages: Sequence[Page]
    actions: Sequence[UserAction]
    observations: Sequence[ApiObservation]

    @cached_property
    def _authenticated_runs(self) -> set[UUID]:
        return {page.run_id for page in self.pages if page.authenticated}

    def role(self, run_id: UUID) -> str:
        run = next(run for run in self.runs if run.id == run_id)
        authenticated = run_id in self._authenticated_runs
        # Con un accesso saltato la run mostra solo ciò che vede un visitatore.
        return (run.role_label or "Utente autenticato") if authenticated else "Visitatore"

    def is_authenticated(self, run_id: UUID) -> bool:
        return run_id in self._authenticated_runs

    def page_role(self, page: Page) -> str:
        return self.role(page.run_id) if page.authenticated else "Visitatore"

    @cached_property
    def usable_pages(self) -> list[Page]:
        return [page for page in self.pages if page.status_code < 400]

    def page(self, page_id: UUID) -> Page | None:
        return next((page for page in self.pages if page.id == page_id), None)


def page_evidence(page: Page) -> list[UUID]:
    return [
        item.id
        for item in page.evidence
        if item.action_id is None and item.evidence_type in ("screenshot", "dom_snapshot")
    ]


def action_evidence(action: UserAction) -> list[UUID]:
    return [UUID(item) for item in (action.result or {}).get("evidence", [])]


def resource_of(template: str) -> str:
    """Il nome della risorsa in un percorso: `/api/orders/{id}/status` -> `orders`."""
    segments = [segment for segment in split_origin(template)[1].split("/") if segment]
    if "{id}" in segments:
        index = len(segments) - 1 - segments[::-1].index("{id}")
        return segments[index - 1] if index else ""
    return segments[-1] if segments else ""


def singular(word: str) -> str:
    lower = word.lower()
    if lower.endswith("ies") and len(lower) > 4:
        return word[:-3] + "y"
    if lower.endswith(("sses", "xes", "ches", "shes")):
        return word[:-2]
    if lower.endswith("s") and not lower.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def entity_name(resource: str) -> str:
    """Anche per i nomi di modello: `sale.order` e `Sales Order`."""
    parts = re.split(r"[-_.\s]+", singular(resource))
    return "".join(part[:1].upper() + part[1:] for part in parts if part)
