"""Esecuzione di una run: ogni passo legge e salva lo stato, quindi è riprendibile."""

import asyncio
import json
import logging
import re
import time
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from importlib.metadata import version
from typing import Any, NoReturn
from urllib.parse import parse_qs, unquote, urlsplit
from uuid import UUID

from app.core.config import APP_VERSION, get_settings
from app.core.redaction import has_personal_data, redact_emails
from app.persistence.models import (
    ApiObservation,
    CrawlItem,
    DiscoveryRun,
    Evidence,
    Page,
    UserAction,
)
from app.persistence.repositories.discovery import DiscoveryRepository
from app.schemas.components import Button, Components, Form, Step
from app.schemas.discovery import NEXT_PASSWORD, HumanInput, HumanRequest, RequestedField, RunLimits
from app.services.artifacts import ArtifactStore
from app.services.browser.capture import Interaction, PageCapture, StepInput
from app.services.browser.network import Observation
from app.services.crawler.crawl4ai_adapter import (
    Crawl4AIAdapter,
    CrawlError,
    CrawlSession,
    NotAPage,
    PageChanged,
    Visit,
)
from app.services.crawler.policy import CrawlPolicy, PolicyViolation, format_origin, parse_origin
from app.services.crawler.resolver import OriginResolver
from app.services.crawler.urls import has_action_token, is_destructive, normalize_url, path_template
from app.services.llm.naming import PROMPT_VERSION
from app.services.secrets import SecretBox

logger = logging.getLogger(__name__)

# Analizza il progetto e restituisce gli avvisi da mostrare tra le lacune.
Synthesize = Callable[[UUID, UUID], Awaitable[list[str]]]

# Un pulsante con queste parole non viene mai premuto senza approvazione.
_RISKY_LABEL = re.compile(
    r"(?i)\b(elimin|cancell|rimuov|svuot|pag[ao]|acquist|ordin[ao]\b|invi|pubblic|salv|crea|conferm"
    r"|esci|disconnett|delete|remove|destroy|pay|buy|purchase|checkout|send|submit|publish|save"
    r"|create|confirm|log ?out|sign ?out|unsubscribe|reset)"
)


_COUNTED_GAP = re.compile(r"^\d+ (pagine|azioni) |: \d+ pagine non visitate$")
_NEEDS_LOGIN = "Richiede accesso"
_EXPIRED = "Sessione scaduta"
_REDIRECTED = "Reindirizzata a "
_REVIEW = "Da rivedere dopo l'accesso"
_BLOCKED_ORIGIN = "Contenuti bloccati da"
_BLOCKED_READS = (
    "Richieste POST bloccate all'apertura delle pagine: se servono solo a leggere, "
    "approvale nella pagina del progetto e ripeti la discovery"
)


class _Stop(Exception):
    """La run deve fermarsi qui; lo stato finale è già salvato."""


class RunExecutor:
    def __init__(
        self,
        repository: DiscoveryRepository,
        run: DiscoveryRun,
        resolver: OriginResolver,
        artifacts: ArtifactStore,
        secrets: SecretBox,
        synthesize: Synthesize,
    ) -> None:
        self._repository = repository
        self._run = run
        self._artifacts = artifacts
        self._secrets = secrets
        self._synthesize = synthesize
        self._limits = RunLimits.model_validate(run.limits)
        self._policy = CrawlPolicy(
            [run.target_origin],
            repository.origins(run.project_id, "resource"),
            repository.origins(run.project_id, "login"),
        )
        self._adapter = Crawl4AIAdapter(self._policy, resolver)
        self._resumed_at = time.monotonic()

    async def execute(self) -> None:
        self._run.versions = {
            "replilab": APP_VERSION,
            **{name: version(name) for name in ("crawl4ai", "playwright", "langgraph")},
            "llm_model": get_settings().llm_model or None,
            "prompt": PROMPT_VERSION if get_settings().llm_model else None,
        }
        try:
            while not await self._advance():
                pass
        except _Stop:
            pass
        except (CrawlError, PolicyViolation) as error:
            self._finish("failed", str(error))
        except Exception as error:
            logger.exception("Discovery interrotta", extra={"run_id": str(self._run.id)})
            self._finish("failed", f"Errore interno: {type(error).__name__}")

    async def _advance(self) -> bool:
        """Lavora con una sessione del browser. True quando la run è conclusa."""
        self._checkpoint()
        if self._run.human_input is not None:
            await self._use_human_input()
            return False
        state = self._secrets.open(self._run.session_state) if self._run.session_state else None
        async with self._adapter.session(state) as session:
            for origin in sorted(self._adapter.unreachable):
                self._gap(f"Servizio collegato non raggiungibile o non ammesso: {origin}")
            while item := self._repository.next_item(self._run.id):
                self._checkpoint()
                if self._login_comes_first():
                    break
                await self._visit_item(session, item)
                await self._pace()
            if await self._ask_for_login(session):
                raise _Stop
            await self._open_rows(session)
            if self._repository.next_item(self._run.id):
                return False
            while page := self._repository.unexplored_page(self._run.id):
                self._checkpoint()
                await self._explore(session, page)
                if self._repository.next_item(self._run.id):
                    break
            if self._repository.next_item(self._run.id):
                return False
            if action := self._repository.approved_action(self._run.id):
                self._checkpoint()
                await self._execute_approved(session, action)
                return False
        self._run.status = "synthesizing"
        self._save_time()
        self._repository.commit()
        if self._run.target_purpose == "source":
            warnings = await self._synthesize(self._run.project_id, self._run.id)
            self._run.gaps = [g for g in self._run.gaps if not g.startswith("Suggerimenti")]
            for warning in warnings:
                self._gap(warning)
            self._repository.commit()
        self._conclude()
        return True

    # Controllo della run
    def _save_time(self) -> None:
        now = time.monotonic()
        self._run.active_seconds += now - self._resumed_at
        self._resumed_at = now

    def _checkpoint(self) -> None:
        self._save_time()
        self._repository.commit()
        self._repository.refresh(self._run)
        # A ogni passo: una revoca vale subito, anche a run avviata.
        self._policy.declare_reads(self._repository.declared_reads(self._run.project_id))
        if self._run.stop_request == "cancel":
            self._run.session_state = self._run.human_input = None
            self._finish("cancelled")
            raise _Stop
        if self._run.stop_request == "pause":
            self._run.status, self._run.stop_request = "paused", None
            self._repository.commit()
            raise _Stop
        if self._run.active_seconds > self._limits.max_minutes * 60:
            skipped = 0
            while item := self._repository.next_item(self._run.id):
                item.status, item.detail = "skipped", "Durata massima raggiunta"
                skipped += 1
                self._repository.commit()
            if skipped:
                self._gap(f"Durata massima raggiunta: {skipped} pagine non visitate")
            if self._repository.unexplored_page(self._run.id):
                self._gap("Durata massima raggiunta: interazioni non completate")
                while page := self._repository.unexplored_page(self._run.id):
                    page.explored = True
                    self._repository.commit()

    def _finish(self, status: str, error: str | None = None) -> None:
        self._save_time()
        self._run.status, self._run.error = status, error
        self._run.stop_request = None
        self._run.finished_at = datetime.now(UTC)
        self._repository.commit()

    def _gap(self, text: str) -> None:
        if text not in self._run.gaps:
            self._run.gaps = [*self._run.gaps, text]

    def _conclude(self) -> None:
        self._repository.refresh(self._run)
        if self._run.stop_request == "cancel":
            self._run.session_state = None
            self._finish("cancelled")
            return
        # I conteggi cambiano a ogni ripresa: si riscrivono, non si accumulano.
        self._run.gaps = [gap for gap in self._run.gaps if not _COUNTED_GAP.search(gap)]
        items = self._repository.items(self._run.id)
        reasons = Counter(i.detail for i in items if i.status == "skipped" and i.detail)
        for reason, count in reasons.items():
            self._gap(f"{reason}: {count} pagine non visitate")
        if failed := sum(item.status == "failed" for item in items):
            self._gap(f"{failed} pagine non acquisite per errore")
        waiting = [
            a
            for a in self._repository.actions(self._run.project_id, self._run.id)
            if a.status in ("candidate", "blocked")
        ]
        if waiting:
            self._gap(f"{len(waiting)} azioni con possibili effetti non eseguite")
        if not self._repository.pages(self._run.project_id, self._run.id):
            detail = next((item.detail for item in items if item.status == "failed"), None)
            self._finish("failed", detail or "Nessuna pagina acquisita")
            return
        self._finish("completed_with_gaps" if self._run.gaps else "completed")

    def _login_form_page(self) -> tuple[Page, Form] | None:
        for page in self._repository.pages(self._run.project_id, self._run.id):
            form = Components.model_validate(page.components).login_form
            if form and form.submits:
                return page, form
        return None

    def _login_comes_first(self) -> bool:
        """Metà delle pagine resta per chi è entrato: di solito l'applicazione è lì."""
        if self._run.login_skipped or self._run.session_state is not None:
            return False
        pages = self._repository.pages(self._run.project_id, self._run.id)
        enough = len({page.url for page in pages}) * 2 >= self._limits.max_pages
        return enough and self._login_form_page() is not None

    async def _pace(self) -> None:
        await asyncio.sleep(self._limits.delay_ms / 1000)

    # Pagine
    async def _visit_item(self, session: CrawlSession, item: CrawlItem) -> None:
        pages = self._repository.pages(self._run.project_id, self._run.id)
        review = item.detail == _REVIEW
        if not review and len({page.url for page in pages}) >= self._limits.max_pages:
            item.status, item.detail = "skipped", "Numero massimo di pagine raggiunto"
            return
        same = len({page.url for page in pages if page.template == path_template(item.url)})
        # `?sort=nome` e `?page=2` mostrano la stessa pagina: ne bastano pochi esempi.
        if (
            not review
            and ("{id}" in path_template(item.url) or "?" in item.url)
            and same >= self._limits.max_per_template
        ):
            item.status, item.detail = "skipped", "Esempi sufficienti dello stesso tipo di pagina"
            return
        try:
            visit = await session.visit(item.url)
        except NotAPage:
            item.status, item.detail = "skipped", "Documenti, non pagine"
            return
        except (CrawlError, PolicyViolation) as error:
            if review:  # resta valida la versione già vista
                item.status, item.detail = "done", None
                self._gap(f"Non rivista dopo l'accesso: {path_template(item.url)}")
                return
            item.status, item.detail = "failed", str(error)[:500]
            return
        self._note_blocked(visit)
        final = normalize_url(visit.page.url)
        expired_before = item.detail == _EXPIRED
        item.detail = f"{_REDIRECTED}{final}" if final and final != item.url else None
        if visit.page.challenge:
            item.status, item.detail = "skipped", "Verifica anti-bot: non viene aggirata"
            self._store_page(visit, item.depth)
            return
        if self._policy.is_login_site(visit.page.url):
            # Pagina di un altro sito: non si salva, serve solo a sapere che occorre entrare.
            if self._run.session_state is not None and not expired_before:
                item.detail = _EXPIRED
                if form := _usable(visit.page.login_form):
                    self._session_expired(item.url, form)
            if self._run.session_state is not None:
                self._gap(f"Non accessibile neanche dopo l'accesso: {path_template(item.url)}")
            origin = format_origin(parse_origin(visit.page.url))
            item.status, item.detail = "skipped", f"{_NEEDS_LOGIN}: {origin}"
            item.login_required = True
            return
        if visit.page.login_form and final != item.url and self._run.session_state is not None:
            if not expired_before and visit.page.login_form.submits:
                item.detail = _EXPIRED  # resta in coda per dopo il nuovo accesso
                self._session_expired(visit.page.url, visit.page.login_form)
            self._gap(f"Non accessibile neanche dopo l'accesso: {path_template(item.url)}")
        if visit.page.login_form and final != item.url:
            item.detail, item.login_required = f"{_NEEDS_LOGIN}: {final}", True
        page = self._store_page(visit, item.depth)
        if final == item.url:
            page.login_required = item.login_required
        if review:
            # Da qui in poi si preme con la sessione: contano solo i comandi visti con quella.
            for other in pages:
                if other.url in (item.url, final) and not other.authenticated:
                    other.explored = True
        if visit.page.documentation:
            page.explored = True
            self._gap(f"Documentazione dell'API in {page.template}: le sue voci non sono seguite")
        else:
            self._enqueue_links(visit.links, visit.page.url, item.depth + 1)
        item.status = "done"

    def _note_blocked(self, visit: Visit) -> None:
        for channel in visit.blocked_channels:
            self._gap(f"{channel} bloccato per sicurezza: contenuti in tempo reale non osservati")
        for request in visit.blocked_requests:
            if request.on_open and self._policy.allows_resource("GET", request.url):
                opened = visit.before
                place = (opened or visit.page).url
                self._note_possible_read(request.url, place, from_row=opened is not None)
            if request.navigation or self._policy.allows_resource("GET", request.url):
                continue
            try:
                origin = format_origin(parse_origin(request.url))
            except PolicyViolation:
                continue
            if sum(gap.startswith(_BLOCKED_ORIGIN) for gap in self._run.gaps) < 10:
                self._gap(
                    f"{_BLOCKED_ORIGIN} {origin}. Se l'applicazione ne ha bisogno, "
                    "autorizzalo come servizio collegato"
                )

    def _note_possible_read(self, url: str, page_url: str, from_row: bool) -> None:
        """Alcune applicazioni leggono con POST: decide una persona, mai Replilab."""
        if self._policy.is_login_site(url):
            return
        self._gap(_BLOCKED_READS)
        # Con dei parametri lo stesso percorso può fare altro: non si può dichiarare.
        if "?" not in url and len(url) <= 2000 and not has_personal_data(unquote(url)):
            place = redact_emails(normalize_url(page_url) or page_url)
            self._repository.note_read_request(self._run.project_id, url, place, from_row)

    def _template(self, url: str) -> str:
        """Percorso del modello; per i servizi collegati comprende l'origine."""
        origin = format_origin(parse_origin(url))
        return ("" if origin == self._run.target_origin else origin) + path_template(url)

    def _enqueue_links(self, links: list[str], base: str, depth: int) -> None:
        if depth > self._limits.max_depth:
            if any(self._in_scope(normalize_url(link, base)) for link in links):
                self._gap("Profondità massima raggiunta: alcuni link non sono stati seguiti")
            return
        found: dict[str, tuple[str, str | None]] = {}
        for link in links:
            url = normalize_url(link, base)
            if url is None or not self._in_scope(url) or has_personal_data(unquote(url)):
                continue
            if is_destructive(url) or has_action_token(link):
                found[url] = ("skipped", "Link con possibili effetti")
            else:
                found.setdefault(url, ("pending", None))
        self._repository.enqueue(self._run.id, found, depth)

    def _in_scope(self, url: str | None) -> bool:
        return url is not None and self._policy.allows_request("GET", url)

    def _store_page(self, visit: Visit, depth: int) -> Page:
        capture = visit.page
        url = normalize_url(capture.url) or capture.url
        page = self._repository.page_by_url(self._run.id, url)
        signed_in = self._run.session_state is not None
        if page is None or (signed_in and not page.authenticated and self._offers_more(capture)):
            page = self._repository.add(
                Page(
                    project_id=self._run.project_id,
                    run_id=self._run.id,
                    url=url,
                    template=path_template(url),
                    title=capture.title,
                    heading=capture.heading,
                    status_code=visit.status_code,
                    depth=depth,
                    authenticated=signed_in,
                    components=capture.components.model_dump(),
                    facts=capture.facts,
                    style=capture.style,
                )
            )
            self._store_capture(capture, page_id=page.id)
            self._register_forms(page, capture)
        self._store_observations(visit.observations, page_id=page.id)
        return page

    def _offers_more(self, capture: PageCapture) -> bool:
        """Comandi non ancora visti con la sessione: altrimenti la pagina non dice altro."""
        known: set[tuple[str, str]] = set()
        for page in self._repository.pages(self._run.project_id, self._run.id):
            if page.authenticated:
                known |= _controls(Components.model_validate(page.components))
        return not _controls(capture.components) <= known

    def _store_capture(
        self, capture: PageCapture, page_id: UUID | None = None, action_id: UUID | None = None
    ) -> list[Evidence]:
        excerpt = capture.heading or capture.title
        return [
            self._evidence(kind, content, extension, capture.url, excerpt, page_id, action_id)
            for kind, content, extension in (
                ("screenshot", capture.screenshot, "png"),
                ("dom_snapshot", capture.dom.encode(), "txt"),
                ("accessibility_snapshot", capture.accessibility.encode(), "txt"),
            )
        ]

    def _evidence(
        self,
        kind: str,
        content: bytes,
        extension: str,
        source_url: str,
        excerpt: str,
        page_id: UUID | None = None,
        action_id: UUID | None = None,
        details: dict[str, Any] | None = None,
    ) -> Evidence:
        uri, digest = self._artifacts.save(self._run.project_id, content, extension)
        return self._repository.add(
            Evidence(
                project_id=self._run.project_id,
                run_id=self._run.id,
                page_id=page_id,
                action_id=action_id,
                evidence_type=kind,
                source_url=redact_emails(source_url),
                artifact_uri=uri,
                content_hash=digest,
                excerpt=excerpt,
                details=details or {},
                capture_method="crawl4ai+playwright",
                sensitivity_level="restricted" if self._run.session_state else "internal",
            )
        )

    def _store_observations(
        self,
        observations: list[Observation],
        page_id: UUID | None = None,
        action_id: UUID | None = None,
    ) -> list[Evidence]:
        stored = []
        for item in observations:
            url = item.origin + item.path
            path = item.path if item.origin == self._run.target_origin else url
            evidence = self._evidence(
                "http_response",
                json.dumps(item.model_dump(), ensure_ascii=False, indent=2).encode(),
                "json",
                url,
                f"{item.method} {path} {item.status_code}",
                page_id,
                action_id,
            )
            self._repository.add(
                ApiObservation(
                    project_id=self._run.project_id,
                    run_id=self._run.id,
                    page_id=page_id,
                    action_id=action_id,
                    evidence_id=evidence.id,
                    template=self._template(url),
                    **item.model_dump(exclude={"origin"}) | {"path": path},
                )
            )
            stored.append(evidence)
        return stored

    # Accesso assistito
    async def _ask_for_login(self, session: CrawlSession) -> bool:
        if self._run.login_skipped or self._run.session_state is not None:
            return False
        if found := self._login_form_page():
            page, login = found
            self._request_input("login", page.url, login, "Accedi per esplorare l'area riservata.")
            return True
        for item in self._repository.items(self._run.id):
            if item.status != "skipped" or not (item.detail or "").startswith(_NEEDS_LOGIN):
                continue
            # Si riparte dall'applicazione: gli indirizzi del sito di accesso valgono una volta.
            try:
                visit = await session.visit(item.url)
            except (CrawlError, PolicyViolation) as error:
                self._gap(f"Sito di accesso non raggiunto: {str(error)[:200]}")
                self._run.login_skipped = True
                break
            if form := _usable(visit.page.login_form):
                self._request_input(
                    "login", item.url, form, "Accedi per esplorare l'area riservata."
                )
                return True
            self._gap("Il sito di accesso non mostra un modulo riconoscibile")
            self._run.login_skipped = True
            break
        return False

    def _session_expired(self, url: str, form: Form) -> NoReturn:
        """L'area riservata rimanda al login: serve di nuovo la persona."""
        self._run.session_state = None
        self._request_input("login", url, form, "La sessione è scaduta. Accedi di nuovo.")
        raise _Stop

    def _request_input(self, kind: str, url: str, form: Form, message: str) -> None:
        if self._policy.is_login_site(form.action):
            message += f" I dati vanno a {format_origin(parse_origin(form.action))}."
        fields = [
            RequestedField(name=f.name, type=f.type, label=f.label or f.name)
            for f in form.fields
            if f.type not in ("hidden", "checkbox") and f.visible and not f.custom
        ]
        if kind == "login" and not form.asks_password and form.asks_username:
            message += " La password sarà inserita nella pagina successiva dello stesso sito."
            fields.append(RequestedField(name=NEXT_PASSWORD, type="password", label="Password"))
        request = HumanRequest.model_validate(
            {
                "kind": kind,
                "message": message,
                "page_url": url,
                "form_selector": form.selector,
                "submit_selector": form.submits[0].selector,
                "form_action": form.action,
                "fields": fields,
            }
        )
        self._wait_for(request)

    def _wait_for(self, request: HumanRequest) -> None:
        self._run.human_request = request.model_dump()
        self._run.status = "waiting_for_human"
        self._save_time()
        self._repository.commit()

    async def _use_human_input(self) -> None:
        sealed, stored = self._run.human_input, self._run.human_request
        # I dati inseriti si usano una volta sola: si cancellano prima dell'uso.
        self._run.human_input = self._run.human_request = None
        self._repository.commit()
        if sealed is None or stored is None:
            return
        answer = HumanInput.model_validate(self._secrets.open(sealed))
        request = HumanRequest.model_validate(stored)
        if answer.skip:
            self._run.login_skipped = True
            self._run.session_state = None
            self._gap("Accesso non effettuato: area riservata non esplorata")
            return
        if not self._policy.allows_page("GET", request.form_action):
            raise PolicyViolation("Il modulo di accesso invia i dati fuori dal target autorizzato")
        next_password = answer.values.pop(NEXT_PASSWORD, None)
        state = self._secrets.open(self._run.session_state) if self._run.session_state else None
        async with self._adapter.session(state) as session:
            visit = await session.visit(
                request.page_url,
                Interaction(
                    kind="submit",
                    selector=request.submit_selector,
                    form_selector=request.form_selector,
                    values=answer.values,
                    allow_writes=True,
                    sensitive=True,
                    next_password=next_password,
                ),
                # Le credenziali vanno solo al modulo mostrato all'utente.
                lambda page: any(
                    form.selector == request.form_selector
                    and _destination(form.action) == _destination(request.form_action)
                    for form in page.components.forms
                ),
            )
        page = visit.page
        if page.challenge:
            self._run.login_skipped = True
            self._gap("Accesso bloccato da una verifica anti-bot, che non viene aggirata")
            return
        if page.one_time_code_form and page.one_time_code_form.submits:
            self._run.session_state = self._secrets.seal(visit.storage_state)
            self._request_input(
                "one_time_code", page.url, page.one_time_code_form, "Inserisci il codice richiesto."
            )
            raise _Stop
        two_steps = next_password is not None
        if two_steps and (page.login_form or not visit.password_sent or visit.status_code >= 400):
            # Si riparte dal nome utente: la pagina della password da sola non basta.
            self._run.session_state = None
            reason = (
                "Accesso non riuscito. Controlla i dati."
                if visit.password_sent
                else "Dopo il nome utente non è comparsa la richiesta della password. "
                "Controlla il nome utente."
            )
            self._wait_for(request.model_copy(update={"message": reason}))
            raise _Stop
        if page.login_form or visit.status_code >= 400:
            form = page.login_form
            self._run.session_state = None
            if form and form.submits:
                self._request_input(
                    "login", request.page_url, form, "Accesso non riuscito. Controlla i dati."
                )
                raise _Stop
            raise CrawlError("Accesso non riuscito")
        if self._policy.is_login_site(page.url):
            self._run.session_state = None
            raise CrawlError(
                "Il sito di accesso non è tornato all'applicazione: forse chiede un'altra conferma"
            )
        self._run.session_state = self._secrets.seal(visit.storage_state)
        self._store_observations(visit.observations)
        self._requeue_after_login(page.url)

    def _requeue_after_login(self, landing: str) -> None:
        for item in self._repository.items(self._run.id):
            if item.detail and item.detail.startswith(_NEEDS_LOGIN):
                item.status, item.detail = "pending", None
        if {"code", "state"} <= set(parse_qs(urlsplit(landing).query)):
            landing = landing.partition("?")[0]  # codice usa e getta del sito di accesso
        pages = self._repository.pages(self._run.project_id, self._run.id)
        public = set()
        for page in pages:
            if Components.model_validate(page.components).login_form is None:
                public.add(page.url)
            else:
                page.explored = True  # con la sessione la pagina di accesso non serve più
        if not any(page.authenticated for page in pages):
            # Le pagine pubbliche possono offrire altri comandi a chi è entrato.
            for item in self._repository.items(self._run.id):
                # L'indirizzo iniziale può portare altrove: conta la pagina a cui arriva.
                landed = (item.detail or "").removeprefix(_REDIRECTED)
                if item.status == "done" and (item.url in public or landed in public):
                    item.status, item.detail = "pending", _REVIEW
        # Anche la pagina d'arrivo può mostrare nuovi link.
        self._enqueue_links([landing], landing, 1)

    # Interazioni
    def _register_forms(
        self,
        page: Page,
        capture: PageCapture,
        opener: UserAction | None = None,
        walked: bool = False,
    ) -> None:
        # I moduli a passaggi si percorrono prima: da soli mostrano campi non ancora visibili.
        waiting = set() if walked else {w.selector for w in _wizards(capture.components)}
        for form in capture.components.forms:
            if form.is_login:
                continue  # l'accesso passa solo dalla richiesta all'utente
            if form.selector in waiting:
                continue
            names = ",".join(sorted(field.name for field in form.fields))
            for submit in form.submits:
                template = path_template(form.action)
                # Nascosto e senza destinazione propria: è un comando della cornice, non della
                # pagina, e si ritrova uguale ovunque.
                common = not form.visible and template == page.template
                place = f"(cornice) {submit.label}" if common else template
                key = f"{form.method} {place} [{names}] {submit.name}={submit.value}"
                self._add_action(
                    page,
                    key,
                    kind="submit",
                    label=submit.label or f"Invia {urlsplit(form.action).path}",
                    selector=submit.selector,
                    form_selector=form.selector,
                    method=form.method,
                    endpoint=template,
                    fields=[field.model_dump() for field in form.fields],
                    submit={"name": submit.name, "value": submit.value}
                    | (
                        {"opener": {"selector": opener.selector, "label": opener.label}}
                        if opener
                        else {}
                    ),
                )

    def _add_action(self, page: Page, key: str, **values: Any) -> UserAction | None:
        actions = self._repository.actions(self._run.project_id, self._run.id)
        if any(action.key == key for action in actions):
            return None
        return self._repository.add(
            UserAction(
                project_id=self._run.project_id,
                run_id=self._run.id,
                page_id=page.id,
                page_url=page.url,
                key=key,
                **values,
            )
        )

    async def _explore(self, session: CrawlSession, page: Page) -> None:
        """Preme i pulsanti innocui; le richieste di scrittura restano bloccate."""
        shared = self._shared_buttons()
        components = Components.model_validate(page.components)
        wizards = _wizards(components)
        for wizard in wizards:
            self._checkpoint()
            await self._walk(session, page, wizard)
        skipped = {wizard.button.selector for wizard in wizards}
        for button in components.buttons:
            if button.row or button.selector in skipped:
                continue
            if (button.selector, button.label) in shared and self._tried(button):
                continue
            action = self._add_click(page, button)
            if action is None or _RISKY_LABEL.search(button.label):
                continue
            if not self._may_press():
                break
            self._checkpoint()
            revealed = await self._execute(session, action, {}, allow_writes=False)
            # Un solo livello: le voci del menu aperto, non quelle dei loro sottomenu.
            for item in revealed:
                if _RISKY_LABEL.search(item.label) or not self._may_press():
                    continue
                self._checkpoint()
                await self._execute(session, item, {}, allow_writes=False)
            if self._repository.next_item(self._run.id):
                # Prima le pagine appena scoperte e le loro righe: un menu lungo non deve
                # consumare tutte le interazioni. Al ritorno si riparte dal pulsante dopo.
                self._repository.commit()
                return
        page.explored = True
        self._repository.commit()

    def _add_click(
        self, page: Page, button: Button, opener: UserAction | None = None
    ) -> UserAction | None:
        name = button.label or button.selector
        place = f"riga: {button.record}" if button.record else name
        key = f"click {page.template} {place}" + (f" (da {opener.key})" if opener else "")
        details: dict[str, Any] = {"row": True} if button.row else {}
        if button.record or (opener and opener.submit.get("record")):
            details["record"] = button.record or name
        if opener:
            details["opener"] = {"selector": opener.selector, "label": opener.label}
        return self._add_action(
            page,
            key,
            kind="click",
            label=name,
            selector=button.selector,
            method="",
            endpoint="",
            submit=details,
        )

    def _clicks(self) -> list[UserAction]:
        actions = self._repository.actions(self._run.project_id, self._run.id)
        return [a for a in actions if a.kind == "click" and a.executed_at is not None]

    def _may_press(self) -> bool:
        if len(self._clicks()) < self._limits.max_interactions:
            return True
        self._gap("Numero massimo di interazioni raggiunto")
        return False

    async def _open_rows(self, session: CrawlSession) -> None:
        """Apre le prime righe degli elenchi: portano ai singoli record, come farebbe un link."""
        pages = [
            page
            for page in self._repository.pages(self._run.project_id, self._run.id)
            if not page.explored and (page.authenticated or self._run.session_state is None)
        ]
        rows = [
            [button for button in Components.model_validate(page.components).buttons if button.row]
            for page in pages
        ]
        # La prima riga di ogni elenco, poi la seconda: nessun elenco consuma tutti i tentativi.
        for turn in range(max(map(len, rows), default=0)):
            for page, buttons in zip(pages, rows, strict=True):
                if turn >= len(buttons):
                    continue
                opened = sum(bool(a.submit.get("row")) for a in self._clicks())
                if opened * 2 >= max(self._limits.max_interactions, 1) or not self._may_press():
                    return
                if action := self._add_click(page, buttons[turn]):
                    self._checkpoint()
                    await self._execute(session, action, {}, allow_writes=False)

    async def _walk(self, session: CrawlSession, page: Page, wizard: Step) -> None:
        """Percorre un modulo a passaggi con valori finti; inviarlo resta da approvare."""
        try:
            visit = await session.visit(
                page.url,
                Interaction(kind="click", selector=wizard.button.selector, walk=True),
                lambda found: any(w.button == wizard.button for w in found.components.wizards),
            )
        except (PageChanged, CrawlError, PolicyViolation):
            self._gap(f"Modulo a passaggi non percorso in {page.template}")
            return
        self._note_blocked(visit)
        if visit.walk is None or visit.before is None:
            return
        steps = visit.walk.steps
        for walked in steps[1:]:
            self._store_capture(walked.capture, page.id)
        if visit.walk.stopped or len(steps) < 2:
            self._gap(
                f"Modulo a passaggi in {page.template} fermo al passaggio {len(steps)}: "
                f"{visit.walk.stopped or 'non riconosciuto'}"
            )
            self._register_forms(page, visit.before, walked=True)
            return
        fields = [
            field.model_dump() | {"name": f"{number}/{field.name}", "step_number": number}
            for number, walked in enumerate(steps, 1)
            for field in walked.step.fields
        ]
        last = steps[-1].step
        form = next(
            (f for f in steps[-1].capture.components.forms if f.selector == last.selector), None
        )
        self._add_action(
            page,
            f"passaggi {page.template} {wizard.button.selector} {last.button.label}",
            kind="submit",
            label=last.button.label,
            selector=last.button.selector,
            form_selector=last.selector,
            method=form.method if form else "",
            endpoint=path_template(form.action) if form and form.method else "",
            fields=fields,
            submit={
                "name": "",
                "value": "",
                "steps": [
                    {"selector": s.step.selector, "button": s.step.button.model_dump()}
                    for s in steps[:-1]
                ],
            },
        )

    def _shared_buttons(self) -> set[tuple[str, str]]:
        """Pulsanti dell'intestazione o del menu: gli stessi in quasi tutte le pagine."""
        pages = self._repository.pages(self._run.project_id, self._run.id)
        templates: dict[tuple[str, str], set[str]] = defaultdict(set)
        for page in pages:
            for button in Components.model_validate(page.components).buttons:
                if button.row or button.record:
                    continue
                templates[button.selector, button.label].add(page.template)
        most = max(2, len({page.template for page in pages}) / 2)
        return {key for key, found in templates.items() if len(found) > most}

    def _tried(self, button: Button) -> bool:
        return any(
            action.kind == "click"
            and action.selector == button.selector
            and action.label == (button.label or button.selector)
            for action in self._repository.actions(self._run.project_id, self._run.id)
        )

    async def _execute_approved(self, session: CrawlSession, action: UserAction) -> None:
        values = self._secrets.open(action.input) if action.input else {}
        project = self._repository.project(self._run.project_id)
        if project is None or not project.writes_enabled:
            action.status, action.input = "candidate", None
            self._repository.commit()
            return
        await self._execute(session, action, values, allow_writes=True)

    async def _execute(
        self, session: CrawlSession, action: UserAction, values: dict[str, str], allow_writes: bool
    ) -> list[UserAction]:
        """Esegue l'azione e restituisce le voci di menu che ha fatto comparire."""
        action.status, action.input = "running", None
        self._repository.commit()
        action.executed_at = datetime.now(UTC)
        steps = [
            StepInput(**step, values=_step_values(values, number))
            for number, step in enumerate(action.submit.get("steps", []), 1)
        ]
        try:
            visit = await session.visit(
                action.page_url,
                Interaction(
                    kind="submit" if action.kind == "submit" else "click",
                    selector=action.selector,
                    form_selector=action.form_selector,
                    values=_step_values(values, len(steps) + 1) if steps else values,
                    steps=steps,
                    last_label=action.label,
                    opens_row=bool(action.submit.get("row")),
                    opener=action.submit.get("opener"),
                    allow_writes=allow_writes,
                    sensitive=any(field["type"] == "password" for field in action.fields or []),
                ),
                lambda page: _same_control(page, action),
            )
        except PageChanged as error:
            action.status, action.result = "failed", {"error": str(error)}
            form = error.page.login_form
            if form and form.submits and self._run.session_state is not None:
                action.status, action.result = "candidate", {"error": _EXPIRED}
                action.executed_at = None
                self._session_expired(error.page.url, form)
            self._repository.commit()
            return []
        except (CrawlError, PolicyViolation) as error:
            action.status, action.result = "failed", {"error": str(error)[:500]}
            self._repository.commit()
            return []
        self._note_blocked(visit)
        if self._policy.is_login_site(visit.page.url):
            action.status, action.result = "failed", {"error": "Porta al sito di accesso"}
            self._repository.commit()
            return []
        evidence = self._store_capture(visit.page, action.page_id, action.id)
        evidence += self._store_observations(visit.observations, action.page_id, action.id)
        evidence.append(
            self._evidence(
                "user_interaction",
                json.dumps(
                    {
                        "action": action.key,
                        "fields": sorted(values),
                        "approved": allow_writes,
                        "dismissed": visit.dismissed,
                    },
                    ensure_ascii=False,
                ).encode(),
                "json",
                action.page_url,
                action.label,
                action.page_id,
                action.id,
            )
        )
        # Gli invii verso origini non autorizzate, come le statistiche, non contano:
        # restano bloccati anche dopo un'approvazione.
        writes = [
            r
            for r in visit.blocked_requests
            if r.method not in ("GET", "HEAD")
            and not r.background
            and self._policy.allows_resource("GET", r.url)
        ]
        if writes and not allow_writes:
            # Il pulsante scrive: da qui in poi serve un'approvazione.
            action.status = "blocked"
            action.method, action.endpoint = writes[0].method, self._template(writes[0].url)
        else:
            action.status = "done"
        url = normalize_url(visit.page.url) or visit.page.url
        action.result = {
            "url": url,
            "template": path_template(url),
            "status_code": visit.status_code,
            "heading": visit.page.heading,
            "facts_before": visit.before.facts if visit.before else {},
            "facts_after": visit.page.facts,
            "evidence": [str(item.id) for item in evidence],
        }
        self._enqueue_links([url, *visit.links], visit.page.url, 1)
        revealed: list[UserAction] = []
        if action.kind == "click" and url == action.page_url:
            # Il pulsante può aver aperto una finestra con un modulo o un menu prima assenti.
            if page := self._repository.page(action.page_id):
                self._register_forms(page, visit.page, opener=action)
                self._learn_options(page, visit.page)
                if not action.submit.get("opener"):
                    revealed = self._register_popup(page, visit, action)
        self._repository.commit()
        return revealed

    def _learn_options(self, page: Page, capture: PageCapture) -> None:
        """Le tendine in JavaScript mostrano i valori solo da aperte."""
        shown = {
            (form.selector, field.name): field.model_dump()
            for form in capture.components.forms
            for field in form.fields
            if field.options
        }
        for action in self._repository.actions(self._run.project_id, self._run.id):
            if action.page_id != page.id or action.kind != "submit":
                continue
            fields = [
                shown.get((action.form_selector or "", field["name"]), field)
                if not field["options"]
                else field
                for field in action.fields
            ]
            if fields != action.fields:
                action.fields = fields

    def _register_popup(self, page: Page, visit: Visit, opener: UserAction) -> list[UserAction]:
        before = _controls(visit.before.components) if visit.before else set()
        items = [
            button
            for button in visit.page.components.buttons
            if button.popup and (button.selector, button.label) not in before
        ]
        added = [self._add_click(page, item, opener) for item in items[:15]]
        return [action for action in added if action]


def _wizards(components: Components) -> list[Step]:
    """Al massimo due per pagina; l'accesso in più passaggi ha già il suo percorso."""
    return [wizard for wizard in components.wizards if not wizard.is_login][:2]


def _step_values(values: dict[str, str], number: int) -> dict[str, str]:
    prefix = f"{number}/"
    return {k.removeprefix(prefix): v for k, v in values.items() if k.startswith(prefix)}


def _controls(components: Components) -> set[tuple[str, str]]:
    found = {(button.selector, button.label) for button in components.buttons}
    return found | {
        (form.selector, ",".join(f.name for f in form.fields)) for form in components.forms
    }


def _usable(form: Form | None) -> Form | None:
    return form if form and form.submits else None


def _destination(action: str) -> str:
    """Dove vanno i dati, senza i parametri che un sito di accesso cambia ogni volta."""
    return action.partition("?")[0]


def _same_control(page: PageCapture, action: UserAction) -> bool:
    """L'approvazione vale per quel pulsante di quella pagina, non per la sua posizione."""
    if normalize_url(page.url) != action.page_url:
        return False
    if steps := action.submit.get("steps"):
        first = Button.model_validate(steps[0]["button"])
        return any(wizard.button == first for wizard in page.components.wizards)
    if action.kind == "click":
        return page.has_button(Button(selector=action.selector, label=action.label))
    return any(
        submit.selector == action.selector
        and submit.name == action.submit["name"]
        and submit.value == action.submit["value"]
        and (not submit.label or submit.label == action.label)
        and form.selector == action.form_selector
        and form.method == action.method
        and path_template(form.action) == action.endpoint
        for form in page.components.forms
        for submit in form.submits
    )
