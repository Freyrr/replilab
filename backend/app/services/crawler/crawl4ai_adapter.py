"""Unico punto di accesso a Crawl4AI. Vincoli e limiti: docs/ADR/007 e 008."""

import asyncio
import json
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from typing import Any
from urllib.parse import parse_qs, urlsplit

from crawl4ai import AsyncWebCrawler, BrowserConfig, CacheMode, CrawlerRunConfig
from playwright.async_api import BrowserContext, Error, Page, Request, Response, Route
from playwright.async_api import TimeoutError as PageTimeout
from pydantic import BaseModel

from app.services.browser.capture import (
    Interaction,
    PageCapture,
    capture_page,
    password_step,
    prepare,
    press,
    submit_password,
)
from app.services.browser.isolation import ISOLATION_SCRIPT, blocked_channels
from app.services.browser.network import NetworkRecorder, Observation
from app.services.browser.overlays import is_covered, uncover
from app.services.browser.steps import Walk, replay, walk
from app.services.crawler.policy import CrawlPolicy, PolicyViolation
from app.services.crawler.resolver import OriginResolver, ResolvedOrigin

StorageState = dict[str, Any]
_TAB_STORAGE = "replilabTabStorage"
_HTML = {"", "text/html", "application/xhtml+xml"}
_QUIET, _MAX_SETTLE = 0.5, 10.0
_SIZE = "() => document.getElementsByTagName('*').length"


async def _read_tab_storage(page: Page) -> dict[str, dict[str, str]]:
    try:
        origin, values = await page.evaluate("() => [location.origin, {...sessionStorage}]")
    except Error:
        return {}
    return {origin: values} if values else {}


def _restore_script(storage: dict[str, dict[str, str]]) -> str:
    return """((saved) => {
  try {
    if (sessionStorage.length) return;
    for (const [key, value] of Object.entries(saved[location.origin] ?? {}))
      sessionStorage.setItem(key, value);
  } catch {}
})(DATA)""".replace("DATA", json.dumps(storage))


class CrawlError(Exception):
    """La pagina non è stata acquisita."""


class NotAPage(CrawlError):
    """Un documento (JSON, testo, archivio, feed) e non una pagina dell'applicazione."""


class PageChanged(CrawlError):
    """La pagina non è più quella su cui l'interazione era stata decisa."""

    def __init__(self, page: PageCapture) -> None:
        super().__init__("La pagina è cambiata: l'azione non è stata eseguita")
        self.page = page


class BlockedRequest(BaseModel):
    method: str
    url: str
    navigation: bool = False
    # La pagina la faceva già da sola: non è un effetto del pulsante.
    background: bool = False
    # POST fatta dagli script mentre si apre una pagina o una riga: può servire solo a leggere.
    on_open: bool = False


def _is_polling(url: str) -> bool:
    """Canale in tempo reale di Socket.IO quando il WebSocket non è disponibile.

    Va bloccato anche in lettura: senza le scritture si ricollega di continuo, e le
    risposte in attesa occupano tutte le connessioni del browser verso il sito.
    """
    query = parse_qs(urlsplit(url).query)
    return "EIO" in query and query.get("transport") == ["polling"]


class Visit(BaseModel):
    requested_url: str
    status_code: int
    page: PageCapture
    before: PageCapture | None = None
    links: list[str]
    blocked_requests: list[BlockedRequest]
    blocked_channels: list[str] = []
    observations: list[Observation]
    storage_state: StorageState
    # Vero se dopo il nome utente è comparsa la password ed è stata inviata.
    password_sent: bool = False
    walk: Walk | None = None
    # Titoli delle finestre chiuse perché coprivano il pulsante.
    dismissed: list[str] = []


def _bracketed(host: str) -> str:
    return f"[{host}]" if ":" in host else host


def host_rules(origins: list[ResolvedOrigin]) -> str:
    """Vincola ogni host e porta autorizzati all'IP verificato; il resto non si risolve.

    Vale anche per i redirect, che le route di Playwright non intercettano, e
    impedisce che il DNS cambi risposta tra la verifica e la navigazione.
    """
    pins = [
        f"MAP {_bracketed(o.host)}:{o.port} {_bracketed(str(o.address))}:{o.port}" for o in origins
    ]
    return ", ".join([*pins, "MAP * ~NOTFOUND"])


def _is_top_navigation(request: Request) -> bool:
    if not request.is_navigation_request():
        return False
    try:
        return request.frame.parent_frame is None
    except Error:
        return True  # finestra appena aperta: il frame non è ancora disponibile


class CrawlSession:
    def __init__(
        self,
        crawler: AsyncWebCrawler,
        policy: CrawlPolicy,
        timeout_ms: int,
        tab_storage: dict[str, dict[str, str]],
    ) -> None:
        self._crawler = crawler
        self._policy = policy
        self._timeout_ms = timeout_ms
        # sessionStorage per origine: Playwright non lo include nello stato salvato.
        self._tab_storage = tab_storage

    async def visit(
        self,
        url: str,
        interaction: Interaction | None = None,
        still_valid: Callable[[PageCapture], bool] = lambda _: True,
    ) -> Visit:
        """Apre la pagina, esegue l'eventuale interazione e acquisisce il risultato.

        `still_valid` decide sulla pagina appena aperta: se la rifiuta, nulla viene premuto.
        """
        self._policy.check_page(url)
        blocked: list[BlockedRequest] = []
        recorder = NetworkRecorder(self._policy)
        statuses: list[int] = []
        document_type = ""
        captured: list[PageCapture] = []
        states: list[StorageState] = []
        writes_allowed = landed = False
        changed: list[PageCapture] = []
        channels: set[str] = set()
        walked: Walk | None = None
        password_sent = sent = covered = pressed = False
        unprompted: set[tuple[str, str, bytes | None]] = set()
        dismissed: list[str] = []
        active: set[Request] = set()
        last_change = time.monotonic()

        async def guard(route: Route) -> None:
            request = route.request
            navigation = _is_top_navigation(request)
            # L'approvazione vale per l'invio, non per gli script della pagina d'arrivo. Le
            # navigazioni restano: un sito di accesso può rimandare indietro con un modulo.
            method = "GET" if writes_allowed and (navigation or not landed) else request.method
            allows = self._policy.allows_page if navigation else self._policy.allows_resource
            polling = not navigation and _is_polling(request.url)
            if polling:
                channels.add("WebSocket")
            scripted = not navigation and request.resource_type in {"fetch", "xhr"}
            declared = scripted and self._policy.is_declared_read(method, request.url)
            if not polling and (declared or allows(method, request.url)):
                await route.continue_()
            else:
                same = (request.method, urlsplit(request.url).path, request.post_data_buffer)
                if not pressed:
                    unprompted.add(same)
                blocked.append(
                    BlockedRequest(
                        method=request.method,
                        url=request.url,
                        navigation=navigation,
                        background=not navigation and (same in unprompted or polling),
                        on_open=(interaction is None or (interaction.opens_row and pressed))
                        and scripted
                        and not polling
                        and request.method == "POST",
                    )
                )
                await route.abort("blockedbyclient")

        def on_response(response: Response) -> None:
            nonlocal document_type, landed
            request = response.request
            if (
                request.is_navigation_request()
                and response.frame.parent_frame is None
                and not 300 <= response.status < 400
            ):
                statuses.append(response.status)
                landed = True
                kind = response.headers.get("content-type", "")
                document_type = kind.split(";")[0].strip().lower()
            recorder.on_response(response)

        def on_request(request: Request) -> None:
            nonlocal last_change
            active.add(request)
            last_change = time.monotonic()

        def on_request_end(request: Request) -> None:
            nonlocal last_change
            active.discard(request)
            last_change = time.monotonic()

        async def open_context(page: Page, context: BrowserContext, **_: Any) -> Page:
            if self._tab_storage:
                await page.add_init_script(_restore_script(self._tab_storage))
            await context.add_init_script(ISOLATION_SCRIPT)
            await context.route("**/*", guard)
            page.on("response", on_response)
            page.on("request", on_request)
            page.on("requestfinished", on_request_end)
            page.on("requestfailed", on_request_end)
            return page

        async def settle(page: Page, pressed: bool = False) -> None:
            """Attende mezzo secondo senza richieste né elementi nuovi nella pagina: un gestionale
            può costruire la schermata anche quando la rete tace."""
            nonlocal last_change
            if pressed:
                # Si conta dal clic: la pagina può cambiare qualche istante dopo.
                last_change = time.monotonic()
            deadline = time.monotonic() + _MAX_SETTLE
            size = -1
            while (left := deadline - time.monotonic()) > 0:
                try:
                    # Se la pagina è occupata la risposta tarda: è un'attesa utile.
                    found = await asyncio.wait_for(page.evaluate(_SIZE), left)
                except (Error, TimeoutError):
                    found = -1  # sta navigando
                if found != size:
                    if size != -1:
                        last_change = time.monotonic()
                    size = found
                if not active and time.monotonic() - last_change >= _QUIET:
                    return
                await page.wait_for_timeout(100)

        async def leave(page: Page) -> None:
            """Ferma gli script finché il filtro è attivo: alla chiusura non c'è più."""
            with suppress(Error):
                await page.goto("about:blank", timeout=self._timeout_ms)

        async def answered(page: Page, sending: Awaitable[None]) -> None:
            """Se il server ha risposto è lenta la pagina, non incerto l'esito dell'invio."""
            before = len(statuses)
            try:
                await sending
            except PageTimeout:
                if len(statuses) == before:
                    raise
                # Uno script lento in testa lascia la pagina senza contenuto da leggere.
                await page.wait_for_load_state("domcontentloaded")

        async def acquire(page: Page, context: BrowserContext) -> Page:
            nonlocal writes_allowed, landed, password_sent, sent, covered, pressed, walked
            if interaction is None and document_type not in _HTML:
                return page
            await settle(page)
            captured.append(await capture_page(page))
            channels.update(await blocked_channels(page))
            opener = interaction.opener if interaction else None
            if opener and captured[0].has_button(opener):
                dismissed.extend(await uncover(page, opener.selector))
                await press(page, opener.selector, self._timeout_ms)
                await settle(page)
                captured[0] = await capture_page(page)
            if interaction is not None and not still_valid(captured[0]):
                changed.append(captured[0])
            elif interaction is not None and interaction.walk:
                dismissed.extend(await uncover(page, interaction.selector))
                pressed = True
                walked = await walk(
                    page,
                    interaction.selector,
                    lambda: settle(page, pressed=True),
                    lambda: sum(not request.background for request in blocked),
                )
                captured.append(await capture_page(page))
            elif interaction is not None:
                if interaction.steps:
                    dismissed.extend(await uncover(page, interaction.steps[0].button.selector))
                    await replay(
                        page,
                        interaction.steps,
                        interaction.selector,
                        interaction.last_label,
                        lambda: settle(page, pressed=True),
                    )
                # Prima di permettere scritture: chiudere una finestra non deve inviarne.
                dismissed.extend(await uncover(page, interaction.selector))
                covered = await is_covered(page, interaction.selector)
                writes_allowed, landed = interaction.allow_writes, False
                recorder.sensitive = interaction.sensitive
                await prepare(page, interaction)
                covered = False
                sent, pressed = interaction.allow_writes, True
                await answered(page, press(page, interaction.selector, self._timeout_ms))
                await settle(page, pressed=True)
                if interaction.next_password is not None:
                    form = await password_step(page)
                    # La password va solo all'applicazione o al suo sito di accesso.
                    if form and self._policy.allows_page("GET", form.action):
                        writes_allowed = False
                        dismissed.extend(await uncover(page, form.submits[0].selector))
                        writes_allowed, landed = interaction.allow_writes, False
                        await answered(
                            page,
                            submit_password(
                                page, form, interaction.next_password, self._timeout_ms
                            ),
                        )
                        await settle(page, pressed=True)
                        password_sent = True
                writes_allowed = False
                captured.append(await capture_page(page))
                channels.update(await blocked_channels(page))
            state: StorageState = dict(await context.storage_state())
            state[_TAB_STORAGE] = await _read_tab_storage(page)
            states.append(state)
            return page

        async def on_ready(page: Page, context: BrowserContext, **_: Any) -> Page:
            try:
                return await acquire(page, context)
            except BaseException:
                await leave(page)
                raise

        async def on_done(page: Page, **_: Any) -> Page:
            await leave(page)
            return page

        strategy = self._crawler.crawler_strategy
        strategy.set_hook("on_page_context_created", open_context)
        strategy.set_hook("before_retrieve_html", on_ready)
        strategy.set_hook("before_return_html", on_done)
        run = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS,
            page_timeout=self._timeout_ms,
            wait_until="load",
            verbose=False,
        )
        result = await self._crawler.arun(url=url, config=run)

        if changed:
            raise PageChanged(changed[0])
        if not states and interaction is None and document_type not in _HTML:
            raise NotAPage(f"Documento {document_type}, non una pagina")
        # Crawl4AI considera falliti anche i 403 e le pagine quasi vuote: qui conta
        # solo se l'acquisizione è arrivata in fondo.
        if not states and "ERR_NAME_NOT_RESOLVED" in (result.error_message or ""):
            raise CrawlError(
                "La pagina rimanda a un indirizzo non autorizzato (ERR_NAME_NOT_RESOLVED). "
                "Se serve per accedere, aggiungilo al progetto come sito di accesso"
            )
        if covered and not states:
            raise CrawlError("Pulsante coperto da un altro elemento: non è stato premuto")
        if sent and not states:
            raise CrawlError(
                "Richiesta inviata, ma l'esito non è noto: controlla nell'applicazione prima di "
                f"riprovare. {result.error_message or ''}".strip()
            )
        if not states or not statuses:
            raise CrawlError(result.error_message or "Acquisizione non riuscita")
        page = captured[-1]
        self._policy.check_page(page.url)
        found = {link.url for link in page.components.links}
        if interaction is None:
            groups = (result.links or {}).values()
            found |= {link["href"] for group in groups for link in group if link.get("href")}
        return Visit(
            requested_url=url,
            status_code=statuses[-1],
            page=page,
            before=captured[0] if interaction else None,
            links=sorted(found),
            blocked_requests=blocked,
            blocked_channels=sorted(channels),
            observations=await recorder.collect(),
            storage_state=states[0],
            password_sent=password_sent,
            dismissed=dismissed,
            walk=walked,
        )


class Crawl4AIAdapter:
    def __init__(
        self, policy: CrawlPolicy, resolver: OriginResolver, page_timeout_ms: int = 15_000
    ) -> None:
        self._policy = policy
        self._resolver = resolver
        self._page_timeout_ms = page_timeout_ms
        # Servizi collegati che non superano la verifica di rete: restano bloccati.
        self.unreachable: set[str] = set()

    def _resolve(self) -> list[ResolvedOrigin]:
        found = [self._resolver.resolve(origin) for origin in self._policy.origins]
        for origin in self._policy.related:
            try:
                found.append(self._resolver.resolve(origin))
            except PolicyViolation:
                self.unreachable.add(origin)
        return found

    @asynccontextmanager
    async def session(
        self, storage_state: StorageState | None = None
    ) -> AsyncIterator[CrawlSession]:
        origins = await asyncio.to_thread(self._resolve)
        state = dict(storage_state or {})
        tab_storage = state.pop(_TAB_STORAGE, {})
        browser = BrowserConfig(
            headless=True,
            verbose=False,
            viewport_width=1280,
            viewport_height=800,
            storage_state=state or None,
            extra_args=[f"--host-resolver-rules={host_rules(origins)}"],
        )
        async with AsyncWebCrawler(config=browser) as crawler:
            yield CrawlSession(crawler, self._policy, self._page_timeout_ms, tab_storage)

    async def fetch(self, url: str) -> Visit:
        self._policy.check(url)
        async with self.session() as session:
            return await session.visit(url)
