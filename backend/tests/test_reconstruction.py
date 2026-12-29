"""Criterio di uscita della Fase 8: app ricostruita dal Blueprint e confrontata con l'originale."""

from typing import Any

import pytest

from tests.lab import Lab, reset_rebuild

pytestmark = pytest.mark.browser
REBUILD_PASSWORD = "rebuild-admin"


async def explore(lab: Lab, target: str = "", password: str = "") -> str:
    run_id = lab.start("admin", target)
    await lab.work()
    finished = await lab.login(run_id, "admin", password)
    assert finished["status"].startswith("completed"), finished
    return run_id


async def test_rebuilt_app_is_compared_with_the_original(lab: Lab) -> None:
    rebuild = lab.add_rebuild()
    source = await explore(lab)
    findings = len(lab.get(f"/projects/{lab.project}/findings"))

    async def compare(broken: bool) -> Any:
        reset_rebuild(broken)
        run_id = await explore(lab, rebuild, REBUILD_PASSWORD)
        body = {"source_run_id": source, "reconstruction_run_id": run_id}
        return lab.post(f"/projects/{lab.project}/comparisons", body)

    faithful = await compare(broken=False)
    failed = [check for check in faithful["checks"] if not check["passed"]]
    assert failed == []
    assert faithful["corrective_tasks"] == []
    assert {"page", "access", "form", "interaction", "api", "workflow"} <= set(
        faithful["metrics"]["functional_pass_rate"]
    )
    # Le discovery della ricostruzione non alterano il modello dell'originale.
    assert len(lab.get(f"/projects/{lab.project}/findings")) == findings

    broken = await compare(broken=True)
    subjects = {check["subject"] for check in broken["checks"] if not check["passed"]}
    assert "GET /api/orders (200): struttura" in subjects
    assert "/orders/new: modulo POST /orders, campo description" in subjects
    assert "Order: draft → cancelled" in subjects
    assert broken["corrective_tasks"]
