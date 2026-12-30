"""Metriche di copertura separate: nessun punteggio unico di fedeltà."""

from collections import defaultdict
from typing import Any

from app.core.i18n import tr
from app.domain.analysis.snapshot import Snapshot
from app.persistence.models import CrawlItem
from app.services.crawler.urls import path_template
from app.services.export.model import Model


def _ratio(value: int, total: int) -> dict[str, Any]:
    return {
        "value": value,
        "total": total,
        "ratio": round(value / total, 3) if total else None,
    }


def coverage(snapshot: Snapshot, items: list[CrawlItem], model: Model) -> dict[str, Any]:
    urls = {item.url for item in items}
    visited = {item.url for item in items if item.status == "done"}
    known = {path_template(url) for url in urls}
    reached = {path_template(url) for url in visited}
    executed: dict[str, bool] = defaultdict(bool)
    for action in snapshot.actions:
        executed[action.key] |= action.status == "done"
    transitions = [t for _, workflow in model.workflows() for t in workflow.transitions]
    documented = [f for f in model.of("feature") if f.status in ("observed", "verified")]
    return {
        "page_coverage": _ratio(len(visited), len(urls)),
        "page_type_coverage": _ratio(len(reached), len(known)),
        "interaction_coverage": _ratio(sum(executed.values()), len(executed)),
        "feature_coverage": _ratio(len(documented), len(model.of("feature"))),
        "evidence_coverage": _ratio(
            sum(bool(f.evidence) for f in model.findings), len(model.findings)
        ),
        "api_observation_coverage": _ratio(
            sum(e.observations > 1 for _, e in model.endpoints()), len(model.endpoints())
        ),
        "workflow_coverage": _ratio(
            sum(t.status == "observed" for t in transitions), len(transitions)
        ),
        "review_coverage": _ratio(
            sum(f.status == "verified" for f in model.findings), len(model.findings)
        ),
        "not_explored": sorted(
            f"{item.url}: {tr(item.detail or item.status)}"
            for item in items
            if item.status not in ("done",) and item.url not in visited
        ),
        "gaps": sorted({tr(gap) for run in snapshot.runs for gap in run.gaps}),
    }
