"""Endpoint osservati. Nessuna richiesta viene eseguita o riprodotta."""

from collections import defaultdict

from app.core.json_schema import merge_schemas
from app.domain.analysis.functional import action_key
from app.domain.analysis.snapshot import Snapshot
from app.persistence.models import ApiObservation
from app.schemas.findings import (
    AnalysisResult,
    ApiEndpointAttributes,
    FindingDraft,
    RelationDraft,
)

_DECLARED = " Una persona lo ha dichiarato di sola lettura: Replilab non può verificarlo."


def endpoint_key(observation: ApiObservation) -> str:
    return f"{observation.method} {observation.template}"


def analyze_api(snapshot: Snapshot) -> AnalysisResult:
    grouped: dict[str, list[ApiObservation]] = defaultdict(list)
    for observation in snapshot.observations:
        grouped[endpoint_key(observation)].append(observation)

    findings: list[FindingDraft] = []
    relations: dict[tuple[str, str], RelationDraft] = {}
    actions = {action.id: action for action in snapshot.actions}
    for key, items in sorted(grouped.items()):
        request = None
        responses: dict[str, dict[str, object]] = {}
        for item in items:
            if item.request_schema:
                request = merge_schemas(request, item.request_schema)
            status = str(item.status_code)
            merged = merge_schemas(responses.get(status), item.response_schema)
            responses[status] = merged
        findings.append(
            FindingDraft(
                key=key,
                name=key,
                description=(
                    f"Osservato {len(items)} volte. Gli schemi derivano solo dagli esempi visti."
                    + (_DECLARED if any(item.declared_read for item in items) else "")
                ),
                status="observed",
                evidence=[item.evidence_id for item in items],
                attributes=ApiEndpointAttributes(
                    method=items[0].method,
                    template=items[0].template,
                    statuses=sorted({item.status_code for item in items}),
                    query=sorted({name for item in items for name in item.query}),
                    request_content_types=sorted(
                        {i.request_content_type for i in items if i.request_content_type}
                    ),
                    request_schema=request,
                    responses=responses,
                    credentials_sent=any(item.authenticated for item in items),
                    observations=len(items),
                ),
            )
        )
        for item in items:
            action = actions.get(item.action_id) if item.action_id else None
            page = snapshot.page(item.page_id) if item.page_id else None
            if action is not None:
                feature = action_key(action)
            elif page is not None and page.status_code < 400:
                feature = f"view:{page.template}"
            else:
                continue
            relation = relations.setdefault(
                (feature, key),
                RelationDraft(
                    type="FEATURE_USES_ENDPOINT",
                    source=("feature", feature),
                    target=("api_endpoint", key),
                    status="observed",
                    evidence=[item.evidence_id],
                ),
            )
            relation.evidence = list(dict.fromkeys([*relation.evidence, item.evidence_id]))[:20]
    return AnalysisResult(findings=findings, relations=list(relations.values()))
