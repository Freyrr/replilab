"""Ricerca, filtri, ordinamento e paginazione degli elenchi osservati.

Si registrano solo i nomi dei parametri: i valori possono contenere dati personali.
"""

import re
from collections import defaultdict
from collections.abc import Iterable
from typing import Any, Literal
from urllib.parse import parse_qsl, urlsplit
from uuid import UUID

from app.domain.analysis.snapshot import Snapshot, page_evidence
from app.persistence.models import Page
from app.schemas.findings import FeatureAttributes, FindingDraft
from app.services.crawler.urls import normalize_url, path_template

Control = Literal["search", "filter", "sort", "pagination"]
_PARAMETERS: tuple[tuple[Control, re.Pattern[str]], ...] = (
    (
        "pagination",
        re.compile(
            r"(?i)^(p|pg|page|pagina|page[_-]?(num|number|no|index|size)|per[_-]?page|limit|offset"
            r"|skip|take|start|cursor|after|before|size)$"
        ),
    ),
    (
        "sort",
        re.compile(
            r"(?i)^(sort|order|dir|direction|ordina\w*|(sort|order)[_-]?(by|dir|direction|field|column|key))$"
        ),
    ),
    ("search", re.compile(r"(?i)^(q|s|query|search\w*|cerca|ricerca|keywords?|term|text)$")),
)
_NEXT = re.compile(
    r"(?i)^(next|next page|successiv[ao]|prossima|pagina successiva|load more|show more"
    r"|carica altri\w*|mostra altri\w*|[\u203a»→>])\s*[\u203a»→>]?$"
)
NAMES: dict[Control, str] = {
    "search": "Ricerca",
    "filter": "Filtri",
    "sort": "Ordinamento",
    "pagination": "Paginazione",
}


def control_of(name: str) -> Control:
    # `page[size]` e `filter[status]`: conta la parte che dice a cosa serve.
    base = re.split(r"[\[.]", name)[0]
    return next((kind for kind, pattern in _PARAMETERS if pattern.match(base)), "filter")


def _query(url: str) -> Iterable[str]:
    parts = urlsplit(url)
    for query in (parts.query, parts.fragment.partition("?")[2]):
        for name, _ in parse_qsl(query, keep_blank_values=True):
            yield name


def page_controls(page: Page) -> dict[tuple[str, Control], set[str]]:
    """Comandi offerti dalla pagina: percorso dell'elenco, tipo e parametri usati.

    Una ricerca nell'intestazione di ogni pagina vale così una volta sola.
    """
    found: dict[tuple[str, Control], set[str]] = defaultdict(set)
    components: dict[str, Any] = page.components
    for link in components.get("links", []):
        url = normalize_url(link["url"], page.url)
        # Un link con parametri verso un'altra pagina non è un comando di questo elenco.
        if url is not None and path_template(url) == page.template and _same_site(url, page.url):
            for name in _query(url):
                found[page.template, control_of(name)].add(name)
    for form in components.get("forms", []):
        if form["method"] != "GET" or not _same_site(form["action"], page.url):
            continue
        for field in form["fields"]:
            if field["type"] in ("hidden", "password"):
                continue
            kind = "search" if field["type"] == "search" else control_of(field["name"])
            found[path_template(form["action"]), kind].add(field["name"])
    # Un'intestazione ordinabile o un pulsante bastano, anche senza un parametro noto.
    if any(c["sortable"] for table in components.get("tables", []) for c in table["columns"]):
        found.setdefault((page.template, "sort"), set())
    labels = [b["label"] for b in components.get("buttons", [])]
    if any(_NEXT.match(label) for label in labels):
        found.setdefault((page.template, "pagination"), set())
    return dict(found)


def _same_site(left: str, right: str) -> bool:
    return urlsplit(left)[:2] == urlsplit(right)[:2]


def analyze_lists(snapshot: Snapshot) -> list[FindingDraft]:
    parameters: dict[tuple[str, Control], set[str]] = defaultdict(set)
    evidence: dict[tuple[str, Control], list[UUID]] = defaultdict(list)
    roles: dict[tuple[str, Control], set[str]] = defaultdict(set)
    pages = {page.id: page for page in snapshot.usable_pages}
    for page in pages.values():
        for key, names in page_controls(page).items():
            parameters[key] |= names
            evidence[key] += page_evidence(page)
            roles[key].add(snapshot.page_role(page))
    # Le applicazioni a pagina singola passano i parametri solo alle API.
    for item in snapshot.observations:
        source = pages.get(item.page_id) if item.page_id else None
        if source is None or item.method != "GET" or item.status_code >= 400:
            continue
        for name in item.query:
            kind = control_of(name)
            # Un parametro qualsiasi di un'API non è per forza un filtro visibile.
            if kind == "filter":
                continue
            key = (source.template, kind)
            parameters[key].add(name)
            evidence[key].append(item.evidence_id)
            roles[key].add(snapshot.page_role(source))
    return [
        FindingDraft(
            key=f"list:{template}:{kind}",
            name=f"{NAMES[kind]} in {template}",
            description=(
                "Parametri osservati: " + ", ".join(sorted(names)) + "."
                if names
                else "Comando presente nella pagina; il parametro usato non è noto."
            ),
            # «Next» da solo può essere anche il passo di una procedura guidata.
            status="inferred" if kind == "pagination" and not names else "observed",
            evidence=evidence[template, kind],
            attributes=FeatureAttributes(
                category="list",
                template=template,
                method="GET",
                fields=sorted(names),
                roles=sorted(roles[template, kind]),
            ),
        )
        for (template, kind), names in sorted(parameters.items())
    ]
