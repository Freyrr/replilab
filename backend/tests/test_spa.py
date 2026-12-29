"""Discovery di un'applicazione a pagina singola, con percorsi normali e con `#`."""

import asyncio
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text

from tests.lab import API, Lab
from tests.spa import ORIGIN, PASSWORD, PORT, TOKEN, USERNAME, Spa

pytestmark = pytest.mark.browser


@pytest.fixture
async def spa() -> AsyncIterator[Spa]:
    application = Spa()
    server = await asyncio.start_server(application.handle, "127.0.0.1", PORT)
    yield application
    server.close()


@pytest.mark.parametrize("home", ["/app", "/hash"])
async def test_single_page_application(lab: Lab, spa: Spa, home: str) -> None:
    def url(path: str) -> str:
        return f"{ORIGIN}{home}#{path}" if home == "/hash" else f"{ORIGIN}{home}{path}"

    target = lab.add_target(ORIGIN + home)
    run_id = lab.start("admin", target)
    await lab.work()
    request = lab.run(run_id)["human_request"]
    assert request, lab.run(run_id)
    assert [field["label"] for field in request["fields"]] == ["Utente", "Password"]

    async def answer(password: str) -> None:
        names = [field["name"] for field in request["fields"]]
        values = dict(zip(names, (USERNAME, password), strict=True))
        lab.post(f"/discovery-runs/{run_id}/human-input", {"values": values})
        await lab.work()

    await answer("sbagliata")
    assert "non riuscito" in lab.run(run_id)["human_request"]["message"]
    await answer(PASSWORD)
    finished = lab.run(run_id)
    assert finished["status"].startswith("completed"), finished

    pages = {p["url"]: p for p in lab.get(f"/projects/{lab.project}/pages")}
    assert {url("/products"), url("/products/1"), url("/products/2")} <= set(pages), set(pages)
    assert pages[url("/products/1")]["heading"] == "Vite"
    template = pages[url("/products/1")]["template"]
    assert template == pages[url("/products/2")]["template"]
    assert template.endswith("/products/{id}")
    assert {e["name"] for e in lab.get(f"/projects/{lab.project}/entities")} == {"Product"}
    assert spa.writes == []

    # Il pulsante apre una finestra con un modulo: va trovato, ma non inviato.
    lab.enable_writes()
    save = lab.action("Salva")
    assert save["status"] == "candidate"
    assert [(f["label"], f["required"], f["max_length"]) for f in save["fields"]] == [
        ("Nome", True, 40)
    ]
    values = {save["fields"][0]["name"]: "Rondella"}

    # Sessione scaduta: il pulsante che apre la finestra non c'è, si richiede l'accesso.
    spa.expire_sessions()
    lab.post(f"/actions/{save['id']}/approve", {"values": values})
    await lab.work()
    assert "scaduta" in lab.run(run_id)["human_request"]["message"]
    assert lab.action("Salva")["status"] == "candidate"
    assert spa.writes == []
    await answer(PASSWORD)

    lab.post(f"/actions/{save['id']}/approve", {"values": values})
    await lab.work()
    done = lab.action("Salva")
    assert done["status"] == "done", done
    assert spa.writes == ["/api/products"]
    assert done["result"]["url"] == url("/products/3")
    catalog = {e["name"] for e in lab.get(f"/projects/{lab.project}/api-catalog")}
    assert "POST /api/products" in catalog

    with lab.engine.connect() as connection:
        dump = str(
            [
                connection.execute(text(f"SELECT to_jsonb(t) FROM {table} t")).all()  # noqa: S608
                for table in ("discovery_runs", "evidence", "api_observations", "user_actions")
            ]
        )
    assert TOKEN not in dump
    assert PASSWORD not in dump
    exported = lab.post(f"/projects/{lab.project}/blueprints")
    assert exported["valid"], exported["problems"]
    assert lab.client.get(f"{API}/blueprints/{exported['id']}/export").status_code == 200
