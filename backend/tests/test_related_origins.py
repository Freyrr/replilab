"""Applicazione che carica script e dati da un'altra origine, con elementi cliccabili generici."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import suppress

import pytest

from app.schemas.discovery import RunRead
from tests.lab import API, RELATED, SPA, Json, Lab

pytestmark = pytest.mark.browser

TRACKER = "http://127.0.0.1:8767"
PAGE = f"""<!doctype html><title>Listino</title><div id="root"></div>
<script src="{RELATED}/lib.js"></script><script src="{TRACKER}/statistiche.js"></script>"""
SCRIPT = """
const root = document.getElementById("root");
const api = (path, options = {}) => fetch("RELATED/api" + path,
  { ...options, headers: { Authorization: "Bearer prova" } });
const track = () => fetch("TRACKER/evento", { method: "POST", body: "x" }).catch(() => {});
async function list(order) {
  const items = await (await api("/articles" + (order ? "?sort=" + order : ""))).json();
  root.innerHTML = `<h1>Listino</h1>
    <style>.link, .sort { cursor: pointer }</style>
    <div class="link" id="info"><span>Informazioni</span></div>
    <div class="link" id="archive">Archivia tutto</div>
    <table><caption>Articoli</caption><thead><tr>
      <th class="sort" aria-sort="none">Nome</th><th>Prezzo</th></tr></thead>
      <tbody>${items.map((i) => `<tr><td>${i.name}</td><td>${i.price}</td></tr>`).join("")}
      </tbody></table>`;
  root.querySelector(".sort").onclick = () => list("name");
  document.getElementById("info").onclick = () => {
    track();
    root.insertAdjacentHTML("beforeend", "<p>Versione: 7</p>");
  };
  document.getElementById("archive").onclick = () => api("/archive", { method: "POST" });
}
list();
""".replace("RELATED", RELATED).replace("TRACKER", TRACKER)
ARTICLES = [{"id": 1, "name": "Vite", "price": 2}, {"id": 2, "name": "Dado", "price": 1}]


class Site:
    def __init__(self) -> None:
        self.requests: list[tuple[str, str]] = []

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with suppress(ConnectionError, asyncio.IncompleteReadError):
            method, target, _ = (await reader.readuntil(b"\r\n\r\n")).decode().split(" ", 2)
            port = writer.get_extra_info("sockname")[1]
            self.requests.append((method, f"{port}{target}"))
            body, kind = PAGE, "text/html"
            if target == "/lib.js":
                body, kind = SCRIPT, "text/javascript"
            elif target.startswith("/api/"):
                body, kind = json.dumps(ARTICLES), "application/json"
            content = body.encode()
            writer.write(
                f"HTTP/1.1 200 OK\r\nContent-Type: {kind}\r\nConnection: close\r\n"
                "Access-Control-Allow-Origin: *\r\nAccess-Control-Allow-Headers: *\r\n"
                f"Content-Length: {len(content)}\r\n\r\n".encode()
                + content
            )
            await writer.drain()
        writer.close()


@pytest.fixture
async def site() -> AsyncIterator[Site]:
    current = Site()
    servers = [
        await asyncio.start_server(current.handle, "127.0.0.1", port) for port in (8765, 8766, 8767)
    ]
    yield current
    for server in servers:
        server.close()


async def explore(lab: Lab, target: str) -> Json:
    run_id = lab.start("", target)
    await lab.work()
    run = lab.run(run_id)
    assert RunRead.model_validate(run).status == "completed_with_gaps", run
    return run


async def test_blocked_origins_are_reported_then_authorized(lab: Lab, site: Site) -> None:
    target = lab.add_target(SPA)
    blocked = await explore(lab, target)
    assert any(RELATED in gap for gap in blocked["gaps"]), blocked["gaps"]
    assert all(path.startswith("8765") for _, path in site.requests), site.requests

    related = lab.add_target(RELATED, "resource")
    refused = lab.client.post(
        f"{API}/projects/{lab.project}/discovery-runs", json={"target_id": related}
    )
    assert refused.status_code == 422
    run = await explore(lab, target)
    assert not any(RELATED in gap for gap in run["gaps"]), run["gaps"]
    assert any(TRACKER in gap for gap in run["gaps"])
    assert not any(path.startswith("8767") for _, path in site.requests)
    assert {method for method, _ in site.requests} <= {"GET", "OPTIONS"}

    # La tabella e il suo ordinamento sono riconosciuti senza raccogliere i dati.
    page = next(p for p in lab.get(f"/projects/{lab.project}/pages") if p["run_id"] == run["id"])
    assert page["heading"] == "Listino"
    (table,) = page["components"]["tables"]
    assert (table["caption"], table["rows"]) == ("Articoli", 2)
    assert [(c["label"], c["sortable"]) for c in table["columns"]] == [
        ("Nome", True),
        ("Prezzo", False),
    ]
    assert ("GET", "8766/api/articles?sort=name") in site.requests

    # Elementi generici: innocuo eseguito, anche se invia statistiche; chi scrive è bloccato.
    actions = {a["label"]: a for a in lab.get(f"/projects/{lab.project}/actions")}
    assert actions["Informazioni"]["status"] == "done"
    assert actions["Archivia tutto"]["status"] == "blocked"
    assert actions["Archivia tutto"]["endpoint"] == f"{RELATED}/api/archive"

    catalog = {e["name"] for e in lab.get(f"/projects/{lab.project}/api-catalog")}
    assert f"GET {RELATED}/api/articles" in catalog
    assert {e["name"] for e in lab.get(f"/projects/{lab.project}/entities")} == {"Article"}
    contract = lab.client.get(f"{API}/projects/{lab.project}/openapi.yaml").text
    assert "  /api/articles:" in contract
    assert f"url: {RELATED}" in contract
    blueprint = lab.post(f"/projects/{lab.project}/blueprints")
    assert blueprint["valid"], blueprint["problems"]
