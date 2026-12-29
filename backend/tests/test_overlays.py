"""Finestre che coprono la pagina: si chiudono senza mai accettare nulla."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import suppress

import pytest

from app.services.browser.capture import Interaction
from app.services.browser.overlays import closing_button
from app.services.crawler.crawl4ai_adapter import (
    Crawl4AIAdapter,
    CrawlError,
    CrawlSession,
    Visit,
)
from app.services.crawler.policy import CrawlPolicy
from app.services.crawler.resolver import OriginResolver
from tests.spa import ORIGIN, PORT

COVER = "position:fixed;inset:0;background:#fffc;z-index:9"
CLOSE = "this.closest('[data-w]').remove()"


def window(attributes: str, content: str) -> str:
    return f'<div data-w {attributes} style="{COVER}">{content}</div>'


def button(label: str, action: str = CLOSE, attributes: str = "") -> str:
    return f'<button type="button" {attributes} onclick="{action}">{label}</button>'


WELCOME = window(
    'role="dialog"', "<h2>Benvenuto</h2>" + button("Entra", attributes='aria-label="Close Welcome"')
)
COOKIES = window(
    'class="cookie-banner"',
    "<h2>Usiamo i cookie</h2>"
    + button("Accetta tutti", "fetch('/accettato')")
    + button("Rifiuta tutti"),
)
ONLY_ACCEPT = window(
    'class="cookie-banner"', "<h2>Usiamo i cookie</h2>" + button("OK", "fetch('/accettato')")
)
ESCAPE = window('role="dialog" id="e"', "<h2>Novità</h2>") + (
    "<script>onkeydown = (k) => k.key === 'Escape' && e.remove()</script>"
)
LOGIN = window(
    'role="dialog"', '<h2>Accedi</h2><input type="password">' + button("Chiudi", "fetch('/chiuso')")
)
LIVE = (
    button("Salva", "beat('ordine')", 'id="save"')
    + """<script>
  const send = (url, body) => fetch(url, { method: "POST", body }).catch(() => {});
  const beat = (body) => send("/battito", body);
  let n = 0;
  const poll = () => send(`/socket.io/?EIO=4&transport=polling&t=${n}`, `${n++}`);
  setInterval(() => { beat("vivo"); poll(); }, 200);
</script>"""
)
WAITING = (
    button("Carica", "load()", 'id="load"')
    + """<script>
  for (let n = 0; n < 8; n++) fetch(`/socket.io/?EIO=4&transport=polling&t=${n}`).catch(() => {});
  const load = () => fetch("/dati").then(() => { t.textContent = "Caricato: sì"; });
</script>"""
)
# Scrive di continuo e, con un canale che sopravvive alla pagina, anche alla chiusura.
RESTLESS = """<script>
  const send = (options) => fetch("/scrittura", { method: "POST", body: "x", ...options })
    .catch(() => {});
  setTimeout(() => setInterval(() => {
    send(); send({ keepalive: true }); navigator.sendBeacon("/scrittura", "x");
  }, 100), 300);
  addEventListener("pagehide", () => {
    navigator.sendBeacon("/scrittura", "fine"); send({ keepalive: true });
  });
</script>"""
PAGES = {
    "/restless": RESTLESS,
    "/waiting": WAITING,
    "/live": LIVE,
    "/welcome": WELCOME,
    "/cookies": COOKIES,
    "/both": COOKIES + WELCOME,
    "/escape": ESCAPE,
    "/accept": ONLY_ACCEPT,
    "/login": LOGIN,
}


@pytest.fixture
async def requests() -> AsyncIterator[list[str]]:
    seen: list[str] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with suppress(ConnectionError, asyncio.IncompleteReadError):
            path = (await reader.readuntil(b"\r\n\r\n")).decode().split(" ")[1]
            seen.append(path)
            if path.startswith("/socket.io/"):
                await asyncio.sleep(30)  # come una lettura in attesa di messaggi
            total = button("Mostra totale", "t.textContent = 'Totale: 3'", 'id="show"')
            body = f'<h1>Ordini</h1>{total}<p id="t"></p>{PAGES.get(path, "")}'
            content = (
                f'<!doctype html><html lang="it"><meta charset="utf-8">'
                f'<link rel="icon" href="data:,"><body>{body}</body></html>'
            ).encode()
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n"
                + f"Content-Length: {len(content)}\r\n\r\n".encode()
                + content
            )
            await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", PORT)
    yield seen
    server.close()


@pytest.fixture
async def session() -> AsyncIterator[CrawlSession]:
    adapter = Crawl4AIAdapter(CrawlPolicy([ORIGIN]), OriginResolver([ORIGIN]))
    async with adapter.session() as current:
        yield current


async def press(session: CrawlSession, path: str, selector: str = "#show") -> Visit:
    return await session.visit(ORIGIN + path, Interaction(kind="click", selector=selector))


@pytest.mark.browser
async def test_windows_are_closed_without_accepting(
    session: CrawlSession, requests: list[str]
) -> None:
    expected = {
        "/nothing": [],
        "/welcome": ["Benvenuto"],
        "/cookies": ["Usiamo i cookie"],
        "/both": ["Benvenuto", "Usiamo i cookie"],
        "/escape": ["Novità"],
    }
    for path, titles in expected.items():
        visit = await press(session, path)
        assert visit.page.facts == {"Totale": "3"}, path
        assert sorted(visit.dismissed) == titles, path
    assert "/accettato" not in requests


@pytest.mark.browser
async def test_consent_and_forms_are_left_alone(session: CrawlSession, requests: list[str]) -> None:
    for path in ("/accept", "/login"):
        with pytest.raises(CrawlError, match="coperto da un altro elemento"):
            await press(session, path)
    assert not {"/accettato", "/chiuso"} & set(requests)


@pytest.mark.browser
async def test_background_writes_are_not_an_effect_of_the_button(
    session: CrawlSession, requests: list[str]
) -> None:
    async def writes(selector: str) -> list[str]:
        visit = await press(session, "/live", selector)
        assert any("/battito" in r.url for r in visit.blocked_requests)
        assert any("/socket.io/" in r.url for r in visit.blocked_requests)
        return [r.url.removeprefix(ORIGIN) for r in visit.blocked_requests if not r.background]

    assert await writes("#show") == []
    # Stesso indirizzo ma contenuto diverso: è il pulsante a scrivere.
    assert await writes("#save") == ["/battito"]
    assert not [path for path in requests if "battito" in path or "socket.io" in path]


@pytest.mark.browser
async def test_nothing_is_written_while_the_page_closes(
    session: CrawlSession, requests: list[str]
) -> None:
    for _ in range(2):
        visit = await session.visit(f"{ORIGIN}/restless")
        assert visit.blocked_requests
    await asyncio.sleep(0.5)
    assert requests.count("/scrittura") == 0


@pytest.mark.browser
async def test_waiting_channel_does_not_use_up_the_connections(
    session: CrawlSession, requests: list[str]
) -> None:
    """Il browser apre poche connessioni per sito: letture in attesa bloccherebbero le altre."""
    visit = await press(session, "/waiting", "#load")
    assert visit.page.facts == {"Caricato": "sì"}
    assert "WebSocket" in visit.blocked_channels
    assert not [path for path in requests if "socket.io" in path]


@pytest.mark.parametrize(
    ("text", "labels", "expected"),
    [
        ("Usiamo i cookie", ["Accept all", "Manage", "Reject all"], 2),
        ("Usiamo i cookie", ["Accetta", "Personalizza"], None),
        ("Our privacy policy", ["Got it"], None),
        ("Termini e condizioni", ["Continua", "Annulla"], 1),
        ("Manutenzione stasera", ["Ho capito"], 0),
        ("Novità", ["Scopri", "\u00d7"], 1),
        ("Eliminare il conto?", ["Elimina"], None),
    ],
)
def test_which_button_closes(text: str, labels: list[str], expected: int | None) -> None:
    assert closing_button(text, [(label, "") for label in labels]) == expected
