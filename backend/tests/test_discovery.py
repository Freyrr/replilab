"""Discovery completa: API, worker, PostgreSQL e Chromium contro l'app demo."""

import asyncio
from contextlib import closing

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from tests.lab import API, Lab, demo_client, reset_demo

pytestmark = pytest.mark.browser


async def test_public_discovery_waits_for_login_then_can_be_skipped(lab: Lab) -> None:
    run_id = lab.start()
    lab.post(f"/projects/{lab.project}/discovery-runs", {"target_id": lab.target}, (409,))
    await lab.work()

    waiting = lab.run(run_id)
    assert waiting["status"] == "waiting_for_human"
    assert [f["name"] for f in waiting["human_request"]["fields"]] == ["username", "password"]
    assert lab.paths() == {"/", "/about", "/login"}

    lab.post(f"/discovery-runs/{run_id}/human-input", {"skip": True})
    await lab.work()
    finished = lab.run(run_id)
    assert finished["status"] == "completed_with_gaps"
    assert any("Accesso non effettuato" in gap for gap in finished["gaps"])

    pages = lab.get(f"/projects/{lab.project}/pages")
    for page in pages:
        assert {e["evidence_type"] for e in page["evidence"]} >= {
            "screenshot",
            "dom_snapshot",
            "accessibility_snapshot",
        }
    shot = next(e for e in pages[0]["evidence"] if e["evidence_type"] == "screenshot")
    content = lab.client.get(f"{API}/evidence/{shot['id']}/content")
    assert content.content.startswith(b"\x89PNG")
    dom = next(e for e in pages[0]["evidence"] if e["evidence_type"] == "dom_snapshot")
    served = lab.client.get(f"{API}/evidence/{dom['id']}/content")
    assert served.headers["content-type"].startswith("text/plain")


async def test_assisted_login_explores_private_area_without_side_effects(lab: Lab) -> None:
    run_id = lab.start("admin")
    await lab.work()
    values = {"username": "admin", "password": "sbagliata"}
    lab.post(f"/discovery-runs/{run_id}/human-input", {"values": values})
    await lab.work()
    assert "non riuscito" in lab.run(run_id)["human_request"]["message"]

    finished = await lab.login(run_id, "admin")
    assert finished["status"] == "completed_with_gaps", finished
    assert finished["has_session"]
    assert {"/dashboard", "/orders", "/orders/new", "/orders/1", "/customers/2"} <= lab.paths()

    # Il pulsante innocuo è stato premuto; quello che scrive è stato fermato.
    assert lab.action("Mostra totale")["status"] == "done"
    blocked = lab.action("Elabora bozze")
    assert (blocked["status"], blocked["method"]) == ("blocked", "POST")
    assert blocked["endpoint"] == "/api/orders/process-drafts"
    assert lab.action("Crea")["status"] == "candidate"

    with lab.engine.connect() as connection:
        dump = str(
            [
                connection.execute(text(f"SELECT to_jsonb(t) FROM {table} t")).all()  # noqa: S608
                for table in ("discovery_runs", "evidence", "api_observations", "user_actions")
            ]
        )
    assert "demo-admin" not in dump
    assert "uno@example.test" not in dump


async def test_writes_need_project_setting_and_approval(lab: Lab) -> None:
    run_id = lab.start("admin")
    await lab.work()
    await lab.login(run_id, "admin")
    create = lab.action("Crea")
    values = {"customer_id": "2", "description": "Una panca"}
    lab.post(f"/actions/{create['id']}/approve", {"values": values}, (409,))
    lab.enable_writes()
    lab.post(f"/actions/{create['id']}/approve", {"values": {"customer_id": "2"}}, (422,))
    lab.post(f"/actions/{create['id']}/approve", {"values": {**values, "altro": "x"}}, (422,))

    lab.post(f"/actions/{create['id']}/approve", {"values": values})
    await lab.work()
    done = lab.action("Crea")
    assert done["status"] == "done", done["result"]
    assert done["result"]["template"] == "/orders/{id}"
    assert "/orders/4" in lab.paths()
    gaps = [gap for gap in lab.run(run_id)["gaps"] if "azioni con possibili effetti" in gap]
    assert len(gaps) == 1, gaps
    # Un'approvazione non si estende alle altre azioni.
    assert lab.action("Elabora bozze")["status"] == "blocked"


async def test_pause_resume_and_cancel(lab: Lab) -> None:
    run_id = lab.start()
    assert lab.post(f"/discovery-runs/{run_id}/pause")["status"] == "paused"
    lab.post(f"/discovery-runs/{run_id}/resume")

    with Session(lab.engine) as session:
        # Simula un worker fermato a metà: la run resta "running" con battito vecchio.
        session.execute(
            text("UPDATE discovery_runs SET status='running', heartbeat_at=now()-interval '5 min'")
        )
        session.commit()
    await lab.work()
    assert lab.run(run_id)["status"] == "waiting_for_human"
    urls = lab.get(f"/discovery-runs/{run_id}/urls")
    assert len({u["url"] for u in urls}) == len(urls)

    assert lab.post(f"/discovery-runs/{run_id}/cancel")["status"] == "cancelled"
    lab.post(f"/discovery-runs/{run_id}/resume", expected=(409,))


async def test_page_limit_is_reported_as_a_gap(lab: Lab) -> None:
    run_id = lab.start(max_pages=1)
    await lab.work()
    finished = lab.run(run_id)
    assert finished["status"] == "completed_with_gaps"
    assert any("Numero massimo di pagine" in gap for gap in finished["gaps"])
    assert lab.paths() == {"/"}


async def test_expired_session_asks_to_log_in_again(lab: Lab) -> None:
    run_id = lab.start("admin")
    await lab.work()
    await lab.login(run_id, "admin")
    lab.enable_writes()
    reset_demo()  # chiude le sessioni

    create = lab.action("Crea")
    values = {"customer_id": "2", "description": "Una panca"}
    lab.post(f"/actions/{create['id']}/approve", {"values": values})
    await lab.work()
    run = lab.run(run_id)
    assert run["status"] == "waiting_for_human"
    assert "scaduta" in run["human_request"]["message"]
    # L'approvazione è consumata: per riprovare serve decidere di nuovo.
    assert lab.action("Crea")["status"] == "candidate"
    assert (await lab.login(run_id, "admin"))["status"] == "completed_with_gaps"
    assert "/orders/4" not in lab.paths()


async def test_session_lost_during_crawl_is_never_silent(lab: Lab) -> None:
    run_id = lab.start("admin")
    await lab.work()
    values = {"username": "admin", "password": "demo-admin"}
    lab.post(f"/discovery-runs/{run_id}/human-input", {"values": values})
    lab.logout_after_login = True
    await lab.work()
    run = lab.run(run_id)
    assert run["status"] == "waiting_for_human"
    assert "scaduta" in run["human_request"]["message"]
    assert "/dashboard" not in lab.paths()
    await lab.login(run_id, "admin")
    assert {"/dashboard", "/orders/new", "/customers/2"} <= lab.paths()


async def test_approval_is_bound_to_the_button_not_to_its_position(lab: Lab) -> None:
    run_id = lab.start("admin")
    await lab.work()
    await lab.login(run_id, "admin")
    lab.enable_writes()
    # Conferma l'ordine 2 dall'esterno: al posto di "confirmed" ora c'è "shipped".
    with closing(demo_client("admin")) as other:
        await asyncio.to_thread(other.post, "/orders/2/status", data={"status": "confirmed"})
        lab.post(f"/actions/{lab.action('Passa a confirmed')['id']}/approve", {"values": {}})
        await lab.work()
        order = await asyncio.to_thread(other.get, "/api/orders/2")
    assert order.json()["status"] == "confirmed"
    action = lab.action("Passa a confirmed")
    assert action["status"] == "failed"
    assert "cambiata" in action["result"]["error"]


async def test_one_time_code_then_viewer_permissions(lab: Lab) -> None:
    run_id = lab.start("viewer")
    await lab.work()
    waiting = await lab.login(run_id, "mfa")
    assert waiting["status"] == "waiting_for_human", waiting
    request = waiting["human_request"]
    assert request["kind"] == "one_time_code"
    assert [field["name"] for field in request["fields"]] == ["otp"]

    async def send_code(code: str) -> None:
        lab.post(f"/discovery-runs/{run_id}/human-input", {"values": {"otp": code}})
        await lab.work()

    await send_code("000000")
    assert lab.run(run_id)["human_request"]["kind"] == "one_time_code"
    await send_code("246810")
    finished = lab.run(run_id)
    assert finished["status"].startswith("completed"), finished
    assert {"/dashboard", "/orders", "/customers/2"} <= lab.paths()

    with lab.engine.connect() as connection:
        dump = str(
            [
                connection.execute(text(f"SELECT to_jsonb(t) FROM {table} t")).all()  # noqa: S608
                for table in ("discovery_runs", "evidence", "api_observations", "user_actions")
            ]
        )
    assert "246810" not in dump
    assert "demo-mfa" not in dump

    # Il ruolo viewer non vede la creazione: nessun permesso inventato in un senso o nell'altro.
    access = {
        f["key"]: f["attributes"]["access"]
        for f in lab.get(f"/projects/{lab.project}/findings")
        if f["kind"] == "permission"
    }
    assert access["permission:viewer:view:/orders"] == "allowed"
    assert "/orders/new" not in lab.paths()
    assert not any("/orders/new" in key and value == "allowed" for key, value in access.items())
