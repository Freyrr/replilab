"""Applicazione con pagine generate dal server: varianti, documenti e documentazione API."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import suppress

import pytest

from tests.lab import Lab
from tests.spa import ORIGIN, PORT

HTML = "text/html; charset=utf-8"
HEAD = '<!doctype html><title>Archivio</title><link rel="icon" href="data:,">'
# Il modulo nascosto della barra invia alla pagina corrente, qualunque sia.
BAR = "<nav><form method='post' hidden><button>Ferma il timer</button></form></nav>"
SORTS = "".join(f'<a href="/list?sort={n}">Ordine {n}</a> ' for n in range(9))
DOCS = "".join(f'<a href="#/order/operazione{n}">Operazione {n}</a> ' for n in range(60))
PAGES = {
    "/": (
        HTML,
        f'<h1>Archivio</h1><a href="/docs">API</a> <a href="/licenses.txt">Licenze</a> '
        f'<a href="/feed">Novità</a> <a href="/list">Elenco</a> {SORTS} <a href="/long">Storia</a>'
        '<a href="mailto:anna@example.test">Scrivi</a>'
        '<a href="/authors?q=autore%3Aanna%40example.test&page=1">Autore</a>'
        '<a href="/people/anna@example.test">Profilo</a>',
    ),
    "/list": (HTML, f"<h1>Elenco</h1>{SORTS}"),
    "/docs": (
        HTML,
        f"<h1>API</h1><div class='swagger-ui'>{DOCS}<a href='/spec.json'>Descrizione</a>"
        "<button type='button' onclick=\"fetch('/premuto')\">Prova</button></div>",
    ),
    "/long": (HTML, "<h1>Storia</h1><div style='height:60000px'>Fine</div>"),
    "/licenses.txt": ("text/plain", "Licenza"),
    "/feed": ("application/json", "[]"),
}


@pytest.fixture
async def requested() -> AsyncIterator[list[str]]:
    seen: list[str] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with suppress(ConnectionError, asyncio.IncompleteReadError):
            path = (await reader.readuntil(b"\r\n\r\n")).decode().split(" ", 2)[1]
            seen.append(path)
            kind, text = PAGES.get(path.partition("?")[0], (HTML, ""))
            if kind == HTML:
                text = f"{HEAD}{BAR}{text}"
            content = text.encode()
            writer.write(
                f"HTTP/1.1 200 OK\r\nContent-Type: {kind}\r\nConnection: close\r\n"
                f"Content-Length: {len(content)}\r\n\r\n".encode()
                + content
            )
            await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", PORT)
    yield seen
    server.close()


@pytest.mark.browser
async def test_the_page_limit_is_spent_on_the_application(lab: Lab, requested: list[str]) -> None:
    run_id = lab.start("Visitatore", lab.add_target(ORIGIN), max_per_template=2)
    await lab.work()
    run = lab.run(run_id)
    assert run["status"] == "completed_with_gaps", run
    pages = [p["url"].removeprefix(ORIGIN) for p in lab.get(f"/projects/{lab.project}/pages")]
    # L'elenco semplice c'è sempre; delle varianti bastano due esempi.
    assert {"/", "/list", "/docs", "/long"} <= set(pages)
    assert len([p for p in pages if p.startswith("/list?")]) <= 2
    # Le voci della documentazione non sono pagine e i suoi pulsanti non si premono.
    assert not [p for p in pages if "#" in p]
    assert not {"/spec.json", "/premuto"} & set(requested)
    assert run["progress"]["failed"] == 0
    labels = [a["label"] for a in lab.get(f"/projects/{lab.project}/actions")]
    assert labels == ["Ferma il timer"]
    gaps = " ".join(run["gaps"])
    assert "Documentazione dell'API in /docs" in gaps
    assert "Documenti, non pagine: 2 pagine non visitate" in gaps
    # Le email non restano neanche negli indirizzi, che perdono solo quel parametro.
    stored = [
        lab.get(f"/projects/{lab.project}/{kind}") for kind in ("pages", "actions", "evidence")
    ]
    assert "example.test" not in str(stored)
    assert "/authors?page=1" in pages


@pytest.mark.browser
async def test_half_of_the_pages_wait_for_the_login(
    lab: Lab, requested: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    links = "".join(f'<a href="/{a}">{a}</a> ' for a in ("login", "alfa", "beta"))
    monkeypatch.setitem(PAGES, "/", (HTML, f"<h1>Archivio</h1>{links}"))
    form = "<form method='post'><input name='user'><input type='password' name='p'>"
    monkeypatch.setitem(PAGES, "/login", (HTML, f"{form}<button>Entra</button></form>"))
    for name in ("alfa", "beta"):
        inner = "".join(f'<a href="/{name}/{n}x">{n}</a> ' for n in range(9))
        monkeypatch.setitem(PAGES, f"/{name}", (HTML, f"<h1>{name}</h1>{inner}"))

    run_id = lab.start("Visitatore", lab.add_target(ORIGIN), max_pages=12)
    await lab.work()
    assert lab.run(run_id)["status"] == "waiting_for_human"
    assert len(set(requested)) == 6
    # Chi non vuole entrare usa comunque tutto il limite, una sezione per volta.
    lab.post(f"/discovery-runs/{run_id}/human-input", {"skip": True})
    await lab.work()
    assert lab.run(run_id)["status"] == "completed_with_gaps"
    visited = [p["url"].removeprefix(ORIGIN) for p in lab.get(f"/projects/{lab.project}/pages")]
    assert len(visited) == 12
    assert sorted(sum(v.startswith(f"/{n}/") for v in visited) for n in ("alfa", "beta")) == [4, 4]
