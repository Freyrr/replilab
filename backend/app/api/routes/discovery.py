from collections.abc import Sequence
from uuid import UUID

from fastapi import APIRouter, status
from fastapi.responses import FileResponse

from app.api.dependencies import ArtifactsDep, DiscoveryServiceDep
from app.core.errors import NotFoundError
from app.persistence.models import CrawlItem, Evidence, Page, UserAction
from app.schemas.discovery import (
    ActionApproval,
    ActionRead,
    CrawlItemRead,
    EvidenceRead,
    HumanInput,
    PageRead,
    RunCreate,
    RunRead,
)

router = APIRouter(tags=["discovery"])

# Il contenuto acquisito non è attendibile: solo le immagini si mostrano nel browser.
_MEDIA_TYPES = {".png": "image/png", ".json": "application/json"}


@router.post("/projects/{project_id}/discovery-runs", status_code=status.HTTP_201_CREATED)
def start_run(project_id: UUID, data: RunCreate, service: DiscoveryServiceDep) -> RunRead:
    return service.start(project_id, data)


@router.get("/projects/{project_id}/discovery-runs")
def list_runs(project_id: UUID, service: DiscoveryServiceDep) -> list[RunRead]:
    return service.list(project_id)


@router.get("/discovery-runs/{run_id}")
def get_run(run_id: UUID, service: DiscoveryServiceDep) -> RunRead:
    return service.get(run_id)


@router.post("/discovery-runs/{run_id}/pause")
def pause_run(run_id: UUID, service: DiscoveryServiceDep) -> RunRead:
    return service.pause(run_id)


@router.post("/discovery-runs/{run_id}/resume")
def resume_run(run_id: UUID, service: DiscoveryServiceDep) -> RunRead:
    return service.resume(run_id)


@router.post("/discovery-runs/{run_id}/cancel")
def cancel_run(run_id: UUID, service: DiscoveryServiceDep) -> RunRead:
    return service.cancel(run_id)


@router.post("/discovery-runs/{run_id}/human-input")
def answer_run(run_id: UUID, data: HumanInput, service: DiscoveryServiceDep) -> RunRead:
    return service.answer(run_id, data)


@router.delete("/discovery-runs/{run_id}/session")
def revoke_session(run_id: UUID, service: DiscoveryServiceDep) -> RunRead:
    return service.revoke_session(run_id)


@router.get("/discovery-runs/{run_id}/urls", response_model=list[CrawlItemRead])
def list_urls(run_id: UUID, service: DiscoveryServiceDep) -> Sequence[CrawlItem]:
    return service.items(run_id)


@router.get("/projects/{project_id}/pages", response_model=list[PageRead])
def list_pages(
    project_id: UUID, service: DiscoveryServiceDep, run_id: UUID | None = None
) -> Sequence[Page]:
    return service.pages(project_id, run_id)


@router.get("/projects/{project_id}/actions", response_model=list[ActionRead])
def list_actions(
    project_id: UUID, service: DiscoveryServiceDep, run_id: UUID | None = None
) -> Sequence[UserAction]:
    return service.actions(project_id, run_id)


@router.post("/actions/{action_id}/approve", response_model=ActionRead)
def approve_action(
    action_id: UUID, data: ActionApproval, service: DiscoveryServiceDep
) -> UserAction:
    return service.approve(action_id, data)


@router.post("/actions/{action_id}/dismiss", response_model=ActionRead)
def dismiss_action(action_id: UUID, service: DiscoveryServiceDep) -> UserAction:
    return service.dismiss(action_id)


@router.get("/projects/{project_id}/evidence", response_model=list[EvidenceRead])
def list_evidence(
    project_id: UUID, service: DiscoveryServiceDep, run_id: UUID | None = None
) -> Sequence[Evidence]:
    return service.evidence_list(project_id, run_id)


@router.get("/evidence/{evidence_id}/content")
def evidence_content(
    evidence_id: UUID, service: DiscoveryServiceDep, artifacts: ArtifactsDep
) -> FileResponse:
    try:
        path = artifacts.path(service.evidence(evidence_id).artifact_uri)
    except FileNotFoundError as error:
        raise NotFoundError("Il file dell'evidenza non è più disponibile") from error
    return FileResponse(
        path,
        media_type=_MEDIA_TYPES.get(path.suffix, "text/plain; charset=utf-8"),
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )
