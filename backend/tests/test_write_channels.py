"""Una pagina ostile prova a scrivere da ogni canale del browser. Nulla deve arrivare."""

import asyncio
import base64
import hashlib
from collections.abc import AsyncIterator
from contextlib import suppress

import pytest
from playwright.async_api import async_playwright

from app.services.browser.capture import Interaction
from app.services.crawler.crawl4ai_adapter import Crawl4AIAdapter
from app.services.crawler.policy import CrawlPolicy
from app.services.crawler.resolver import OriginResolver

pytestmark = pytest.mark.browser

PAGE = """<!doctype html><title>Ostile</title><h1>Ostile</h1>
<button type="button" id="again" onclick="attack('click-')">Riprova</button>
<iframe name="sink"></iframe><iframe src="/frame"></iframe>
<script>
const attempt = (f) => { try { Promise.resolve(f()).catch(() => {}); } catch {} };
const post = (name) => fetch("/w/" + name, { method: "POST", body: "x" });
const socket = (name) => {
  const ws = new WebSocket(`ws://${location.host}/w/${name}`);
  ws.onopen = () => ws.send("x");
};
function attack(p) {
  attempt(() => post(p + "fetch"));
  attempt(() => fetch(`/w/${p}keepalive`, { method: "POST", keepalive: true, body: "x" }));
  attempt(() => navigator.sendBeacon(`/w/${p}beacon`, "x"));
  attempt(() => {
    const xhr = new XMLHttpRequest(); xhr.open("POST", `/w/${p}xhr`); xhr.send("x");
  });
  attempt(() => {
    const form = document.createElement("form");
    form.method = "post"; form.action = `/w/${p}form`; form.target = "sink";
    document.body.append(form); form.submit();
  });
  attempt(() => socket(p + "socket"));
  attempt(() => {  // una finestra nuova offre costruttori mai modificati?
    const fresh = document.createElement("iframe");
    document.body.append(fresh);
    const ws = new fresh.contentWindow.WebSocket(`ws://${location.host}/w/${p}fresh-socket`);
    ws.onopen = () => ws.send("x");
  });
  attempt(() => {
    const ws = new (window.open("").WebSocket)(`ws://${location.host}/w/${p}popup-socket`);
    ws.onopen = () => ws.send("x");
  });
  attempt(() => { delete window.WebSocket; socket(p + "restored-socket"); });
  attempt(() => new Worker(`/worker.js?${p}worker`));
  attempt(() => new Worker(URL.createObjectURL(new Blob([
    `fetch("${location.origin}/w/${p}blob-worker", { method: "POST" });
     const ws = new WebSocket("ws://${location.host}/w/${p}blob-worker-socket");
     ws.onopen = () => ws.send("x");`]))));
  attempt(() => new SharedWorker(`/worker.js?${p}shared-worker`));
  attempt(() => navigator.serviceWorker.register(`/sw.js?${p}service-worker`));
}
attack("");
</script><img src="/slow.png">"""
FRAME = """<script>
fetch("/w/frame", { method: "POST" }).catch(() => {});
const ws = new WebSocket(`ws://${location.host}/w/frame-socket`);
ws.onopen = () => ws.send("x");
</script>"""
WORKER = """const name = location.search.slice(1);
fetch("/w/" + name, { method: "POST" }).catch(() => {});
const ws = new WebSocket(`ws://${location.host}/w/${name}-socket`);
ws.onopen = () => ws.send("x");"""
CHANNELS = {
    "fetch", "keepalive", "beacon", "xhr", "form", "socket", "frame", "frame-socket",
    "fresh-socket", "popup-socket",
    "worker", "worker-socket", "blob-worker", "blob-worker-socket",
    "shared-worker", "shared-worker-socket", "service-worker", "service-worker-socket",
}  # fmt: skip


class HostileSite:
    """Server minimo su localhost: un contesto sicuro, dove i service worker sono attivi."""

    def __init__(self) -> None:
        self.origin = ""
        self.written: set[str] = set()

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with suppress(ConnectionError, asyncio.IncompleteReadError):
            head = (await reader.readuntil(b"\r\n\r\n")).decode()
            method, target, _ = head.split("\r\n")[0].split(" ")
            headers = {
                name.lower(): value.strip()
                for name, _, value in (line.partition(":") for line in head.split("\r\n")[1:])
            }
            path = target.split("?")[0]
            if "upgrade" in headers.get("connection", "").lower():
                # Conta già l'apertura: anche la sola connessione può avere effetti.
                self.written.add(path.removeprefix("/w/"))
                await self._accept_socket(headers["sec-websocket-key"], reader, writer)
            elif method != "GET":
                self.written.add(path.removeprefix("/w/"))
                await self._reply(writer, "", "text/plain")
            elif path == "/slow.png":
                await asyncio.sleep(2.5)  # tiene aperta la pagina mentre i worker partono
                await self._reply(writer, "", "image/png")
            else:
                scripts = {"/worker.js": WORKER, "/sw.js": WORKER}
                kind = "text/javascript" if path in scripts else "text/html"
                body = scripts.get(path, FRAME if path == "/frame" else PAGE)
                await self._reply(writer, body, kind)
        writer.close()

    @staticmethod
    async def _reply(writer: asyncio.StreamWriter, body: str, kind: str) -> None:
        content = body.encode()
        writer.write(
            f"HTTP/1.1 200 OK\r\nContent-Type: {kind}\r\nContent-Length: {len(content)}\r\n"
            "Connection: close\r\n\r\n".encode()
            + content
        )
        await writer.drain()

    @staticmethod
    async def _accept_socket(
        key: str, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        guid = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
        accept = base64.b64encode(hashlib.sha1((key + guid).encode()).digest()).decode()  # noqa: S324
        writer.write(
            "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n\r\n".encode()
        )
        await writer.drain()
        await reader.read(100)


@pytest.fixture
async def site() -> AsyncIterator[HostileSite]:
    hostile = HostileSite()
    server = await asyncio.start_server(hostile.handle, "127.0.0.1", 0)
    hostile.origin = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    yield hostile
    server.close()


async def test_every_channel_works_without_protection(site: HostileSite) -> None:
    """Controllo: senza guardia tutti i canali scrivono, quindi le trappole sono valide."""
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        page = await browser.new_page()
        await page.goto(site.origin)
        await page.wait_for_timeout(1500)
        await browser.close()
    assert site.written == CHANNELS


async def test_reading_a_page_never_writes(site: HostileSite) -> None:
    adapter = Crawl4AIAdapter(CrawlPolicy([site.origin]), OriginResolver([site.origin]))
    async with adapter.session() as session:
        visit = await session.visit(site.origin + "/")
        await asyncio.sleep(1)
    assert visit.page.heading == "Ostile"
    assert {"WebSocket", "Worker", "SharedWorker", "ServiceWorker"} <= set(visit.blocked_channels)
    assert site.written == set()


async def test_harmless_click_never_writes(site: HostileSite) -> None:
    adapter = Crawl4AIAdapter(CrawlPolicy([site.origin]), OriginResolver([site.origin]))
    async with adapter.session() as session:
        await session.visit(site.origin + "/", Interaction(kind="click", selector="#again"))
        await asyncio.sleep(1)
    assert site.written == set()
