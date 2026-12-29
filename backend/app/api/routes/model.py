from collections.abc import Sequence
from typing import Any, Literal
from uuid import UUID

import yaml
from fastapi import APIRouter, Response, status
from fastapi.responses import FileResponse, PlainTextResponse

from app.api.dependencies import ArtifactsDep, ModelServiceDep
from app.core.errors import NotFoundError
from app.persistence.models import BlueprintVersion, Finding, Relation, Review
from app.schemas.findings import (
    FindingKind,
    FindingRead,
    RelationRead,
    ReviewCreate,
    ReviewRead,
)
from app.schemas.reconstruction import BlueprintRead, ComparisonCreate, ComparisonRead

router = APIRouter(tags=["model"])


@router.get("/projects/{project_id}/findings", response_model=list[FindingRead])
def list_findings(
    project_id: UUID, service: ModelServiceDep, kind: FindingKind | None = None
) -> Sequence[Finding]:
    return service.findings(project_id, kind)


@router.get("/projects/{project_id}/features", response_model=list[FindingRead])
def list_features(project_id: UUID, service: ModelServiceDep) -> Sequence[Finding]:
    return service.findings(project_id, "feature")


@router.get("/projects/{project_id}/entities", response_model=list[FindingRead])
def list_entities(project_id: UUID, service: ModelServiceDep) -> Sequence[Finding]:
    return service.findings(project_id, "entity")


@router.get("/projects/{project_id}/workflows", response_model=list[FindingRead])
def list_workflows(project_id: UUID, service: ModelServiceDep) -> Sequence[Finding]:
    return service.findings(project_id, "workflow")


@router.get("/projects/{project_id}/api-catalog", response_model=list[FindingRead])
def list_endpoints(project_id: UUID, service: ModelServiceDep) -> Sequence[Finding]:
    return service.findings(project_id, "api_endpoint")


@router.get("/projects/{project_id}/relations", response_model=list[RelationRead])
def list_relations(project_id: UUID, service: ModelServiceDep) -> Sequence[Relation]:
    return service.relations(project_id)


@router.get("/projects/{project_id}/coverage")
def get_coverage(project_id: UUID, service: ModelServiceDep) -> dict[str, Any]:
    return service.coverage(project_id)


@router.get("/projects/{project_id}/openapi.yaml")
def get_openapi(project_id: UUID, service: ModelServiceDep) -> Response:
    document = yaml.safe_dump(service.openapi(project_id), allow_unicode=True, sort_keys=False)
    return Response(document, media_type="application/yaml")


@router.get("/projects/{project_id}/er-diagram.mmd", response_class=PlainTextResponse)
def get_er_diagram(project_id: UUID, service: ModelServiceDep) -> str:
    return service.er_diagram(project_id)


@router.get("/projects/{project_id}/ontology/{name}.ttl")
def get_ontology(
    project_id: UUID,
    name: Literal["domain", "application", "shapes"],
    service: ModelServiceDep,
) -> Response:
    return Response(service.ontology(project_id, name), media_type="text/turtle")


@router.get("/workflows/{finding_id}/diagram.bpmn")
def get_bpmn(finding_id: UUID, service: ModelServiceDep) -> Response:
    return Response(service.workflow_diagram(finding_id, bpmn=True), media_type="application/xml")


@router.get("/workflows/{finding_id}/diagram.mmd", response_class=PlainTextResponse)
def get_state_diagram(finding_id: UUID, service: ModelServiceDep) -> str:
    return service.workflow_diagram(finding_id, bpmn=False)


@router.post("/reviews", response_model=FindingRead, status_code=status.HTTP_201_CREATED)
def create_review(data: ReviewCreate, service: ModelServiceDep) -> Finding:
    return service.review(data)


@router.get("/projects/{project_id}/reviews", response_model=list[ReviewRead])
def list_reviews(project_id: UUID, service: ModelServiceDep) -> Sequence[Review]:
    return service.reviews(project_id)


@router.post(
    "/projects/{project_id}/blueprints",
    response_model=BlueprintRead,
    status_code=status.HTTP_201_CREATED,
)
def create_blueprint(project_id: UUID, service: ModelServiceDep) -> BlueprintVersion:
    return service.create_blueprint(project_id)


@router.get("/projects/{project_id}/blueprints", response_model=list[BlueprintRead])
def list_blueprints(project_id: UUID, service: ModelServiceDep) -> Sequence[BlueprintVersion]:
    return service.blueprints(project_id)


@router.get("/blueprints/{blueprint_id}/export")
def export_blueprint(
    blueprint_id: UUID, service: ModelServiceDep, artifacts: ArtifactsDep
) -> FileResponse:
    blueprint = service.blueprint(blueprint_id)
    try:
        path = artifacts.path(blueprint.artifact_uri)
    except FileNotFoundError as error:
        raise NotFoundError("Il file del Blueprint non è più disponibile") from error
    return FileResponse(
        path, media_type="application/zip", filename=f"blueprint-v{blueprint.number}.zip"
    )


@router.post("/projects/{project_id}/comparisons", status_code=status.HTTP_201_CREATED)
def create_comparison(
    project_id: UUID, data: ComparisonCreate, service: ModelServiceDep
) -> ComparisonRead:
    return service.compare(project_id, data)


@router.get("/projects/{project_id}/comparisons")
def list_comparisons(project_id: UUID, service: ModelServiceDep) -> list[ComparisonRead]:
    return service.comparisons(project_id)
