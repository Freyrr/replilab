"""Applicazioni che leggono con POST: si vede qualcosa solo se una persona lo permette."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import suppress

import pytest

from app.services.browser.capture import Interaction
from app.services.crawler.crawl4ai_adapter import Crawl4AIAdapter
from app.services.crawler.policy import CrawlPolicy
from app.services.crawler.resolver import OriginResolver
from tests.lab import API, SPA, Json, Lab

pytestmark = pytest.mark.browser

PAGE = """<!doctype html><html lang="it"><title>Ordini</title><link rel="icon" href="data:,">
<main id="root"></main><button id="archive">Archivia</button><script>
const post = (path) => fetch(path, { method: "POST", body: "{}" }).then((r) => r.json());
const show = async () => {
  const found = await post("/api/orders/search");
  root.innerHTML = "<h1>Ordini</h1><p>" + found.length + " ordini</p>";
};
show().catch(() => {});
post("/api/visits?page=ordini").catch(() => {});
archive.onclick = () => post("/api/archive").catch(() => {});
</script></html>"""
READ = "/api/orders/search"


class Site:
    def __init__(self) -> None:
        self.posts: list[str] = []

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with suppress(ConnectionError, asyncio.IncompleteReadError):
            method, target, _ = (await reader.readuntil(b"\r\n\r\n")).decode().split(" ", 2)
            body, kind = PAGE, "text/html"
            if method == "GET" and target == "/entra":
                body = '<form method="post" action="/entra"><button>Entra</button></form>'
            if method == "POST":
                self.posts.append(target)
            if method == "POST" and target != "/entra":
                body, kind = json.dumps([{"id": 1, "state": "bozza"}]), "application/json"
            writer.write(
                f"HTTP/1.1 200 OK\r\nContent-Type: {kind}\r\nConnection: close\r\n"
                f"Content-Length: {len(body)}\r\n\r\n{body}".encode()
            )
            await writer.drain()
        writer.close()


@pytest.fixture
async def site() -> AsyncIterator[Site]:
    current = Site()
    server = await asyncio.start_server(current.handle, "127.0.0.1", 8765)
    yield current
    server.close()


async def explore(lab: Lab, target: str) -> tuple[Json, Json]:
    run_id = lab.start("", target)
    await lab.work()
    run = lab.run(run_id)
    assert run["status"] in ("completed", "completed_with_gaps"), run
    pages = lab.get(f"/projects/{lab.project}/pages")
    return run, next(page for page in pages if page["run_id"] == run_id)


async def test_post_reads_need_a_person(lab: Lab, site: Site) -> None:
    target = lab.add_target(SPA)
    reads = f"/projects/{lab.project}/read-requests"
    run, page = await explore(lab, target)
    assert (site.posts, page["heading"]) == ([], "")
    assert any("Richieste POST bloccate" in gap for gap in run["gaps"]), run["gaps"]
    # Non si propone ciò che parte da un pulsante né un indirizzo con parametri.
    (found,) = lab.get(reads)
    assert (found["url"], found["approved"], found["history"]) == (SPA + READ, False, [])

    path = f"{reads}/{found['id']}"
    for body in ({}, {"read_only_confirmed": False}):
        assert lab.client.post(f"{API}{path}/approve", json=body).status_code == 422
    assert lab.post(f"{path}/approve", {"read_only_confirmed": True})["approved"]

    _, page = await explore(lab, target)
    assert page["heading"] == "Ordini"
    assert set(site.posts) == {READ}
    actions = {a["label"]: a["status"] for a in lab.get(f"/projects/{lab.project}/actions")}
    assert actions["Archivia"] == "blocked"
    assert {e["name"] for e in lab.get(f"/projects/{lab.project}/entities")} == {"Order"}

    site.posts.clear()
    revoked = lab.post(f"{path}/revoke")
    assert [step["approved"] for step in revoked["history"]] == [True, False]
    assert all(step["by"] and step["at"] for step in revoked["history"])
    _, page = await explore(lab, target)
    assert (site.posts, page["heading"]) == ([], "")


async def test_approved_submit_does_not_cover_the_landing_page(site: Site) -> None:
    """L'invio è uno: la pagina che si apre dopo non può scrivere a sua volta."""
    send = Interaction(kind="submit", selector="button", form_selector="form", allow_writes=True)
    async with Crawl4AIAdapter(CrawlPolicy([SPA]), OriginResolver([SPA])).session() as session:
        visit = await session.visit(f"{SPA}/entra", send)
    assert visit.page.title == "Ordini"
    assert site.posts == ["/entra"]


async def test_other_projects_cannot_decide(lab: Lab, site: Site) -> None:
    await explore(lab, lab.add_target(SPA))
    (found,) = lab.get(f"/projects/{lab.project}/read-requests")
    other = lab.post("/projects", {"name": "Altro"})["id"]
    answer = lab.client.post(
        f"{API}/projects/{other}/read-requests/{found['id']}/approve",
        json={"read_only_confirmed": True},
    )
    assert answer.status_code == 404
    assert lab.get(f"/projects/{other}/read-requests") == []
