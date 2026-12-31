"""Regole sugli URL: normalizzazione, modelli di percorso, link da non seguire."""

import re
from urllib.parse import parse_qsl, unquote, urlencode, urljoin, urlsplit

from app.core.redaction import has_personal_data
from app.services.crawler.policy import PolicyViolation, format_origin, parse_origin

_TRACKING = re.compile(r"(?i)^(utm_.*|gclid|fbclid|msclkid|mc_eid)$")
_SECRET_PARAM = re.compile(r"(?i)(token|session|sid$|secret|password|api[_-]?key|signature)")
_DESTRUCTIVE = re.compile(
    r"(?i)(?:^|[/_.?=&-])(log-?out|sign-?out|logoff|delete|remove|destroy|unsubscribe|cancel"
    r"|elimina|cancella|rimuovi|esci|disiscri\w*)(?:$|[/_.?=&#-])"
)
_CLIENT_ROUTE = re.compile(r"!?/")
_IDENTIFIER = re.compile(r"(?i)^(\d+|[0-9a-f]{8}-[0-9a-f-]{27}|[0-9a-f]{16,}|(?=\w*\d)\w{20,})$")
# Codice di un documento o di un articolo: `SAL-ORD-2026-00005`, `SKU004`.
_DOCUMENT_CODE = re.compile(r"^[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-?\d{3,}$")
# Un nome con spazi è quello di un record: `/customer/Ditta%20Rossi`.
_SPACED = re.compile(r"(?i)[^%]%20[^%]")


# Un link con un token anti-falsificazione dichiara di avere effetti: chi legge non ne ha bisogno.
_ANTI_FORGERY = re.compile(r"(?i)^(_?token|_?csrf[\w-]*|authenticity_token|sesskey|_wpnonce)$")
# `card.php?id=3`: il percorso è lo stesso per tutti i record, li distingue il parametro.
_RECORD_KEY = re.compile(r"(?i)^(_?id|uuid|pk|rowid|record)$")
# `socid=3` da solo può essere un filtro: vale se lo script mostra una scheda.
_RECORD_KEYS = re.compile(r"(?i)^\w+?_?(id|uuid)$")
_CARD_SCRIPT = re.compile(
    r"(?i)^(?:card|view|detail|details|show|display|fiche|scheda|record|item|profile|edit)"
    r"(?:\.\w+)?$"
)
# Nelle applicazioni a script dice quale pagina si apre.
_ACTION_KEY = re.compile(r"(?i)^(action|act|do|op|task)$")
_WORD = re.compile(r"^[A-Za-z][\w-]{0,40}$")
_SCRIPT = re.compile(r"(?i)\.(php\d?|aspx?|jspx?|do|cfm|cgi|pl)$")


def normalize_url(url: str, base: str | None = None) -> str | None:
    """Forma canonica per confrontare gli URL, o None se non è navigabile."""
    try:
        absolute = urljoin(base, url) if base else url
        origin = format_origin(parse_origin(absolute))
        parts = urlsplit(absolute)
    except (PolicyViolation, ValueError):
        return None
    url = origin + (parts.path or "/") + _clean_query(parts.query)
    if _CLIENT_ROUTE.match(parts.fragment):
        # Applicazioni a pagina singola: qui il frammento è un percorso, non un'ancora.
        route, _, query_string = parts.fragment.partition("?")
        url += f"#{route}{_clean_query(query_string)}"
    return url


def _clean_query(value: str) -> str:
    query = sorted(
        (key, value)
        for key, value in parse_qsl(value, keep_blank_values=True)
        if not _TRACKING.match(key)
        and not _SECRET_PARAM.search(key)
        and not has_personal_data(value)
    )
    return f"?{urlencode(query)}" if query else ""


def is_destructive(url: str) -> bool:
    """Un link GET può avere effetti: nel dubbio non viene seguito."""
    parts = urlsplit(url)
    return bool(_DESTRUCTIVE.search(unquote(f"{parts.path}?{parts.query}#{parts.fragment}")))


def has_action_token(link: str) -> bool:
    """Va chiesto al link originale: la forma normalizzata perde il token."""
    return any(_ANTI_FORGERY.match(key) for key, _ in parse_qsl(urlsplit(link).query))


def path_template(url: str) -> str:
    """`/orders/12` diventa `/orders/{id}`, `/card.php?id=3` diventa `/card.php?id={id}`."""
    parts = urlsplit(url)
    path = parts.path or "/"
    if _CLIENT_ROUTE.match(parts.fragment):
        path += "#" + parts.fragment.partition("?")[0]
        return _path_only(path)
    return _path_only(path) + _query_template(path, parts.query)


def _identifies(value: str) -> bool:
    return bool(_IDENTIFIER.match(value) or _DOCUMENT_CODE.match(value))


def _path_only(path: str) -> str:
    parts = path.split("/")
    # Il primo tratto è una sezione del sito, anche se ha spazi nel nome.
    return "/".join(
        "{id}" if _identifies(part) or (place > 1 and _SPACED.search(part)) else part
        for place, part in enumerate(parts)
    )


def _record_parameter(path: str, query: list[tuple[str, str]]) -> tuple[str, str] | None:
    """Parametro che indica quale record si apre."""
    named = [(key, value) for key, value in query if _identifies(value)]
    if found := next((pair for pair in named if _RECORD_KEY.match(pair[0])), None):
        return found
    if not _CARD_SCRIPT.match(path.rpartition("/")[2]):
        return None
    return next((pair for pair in named if _RECORD_KEYS.match(pair[0])), None)


def _query_template(path: str, value: str) -> str:
    query = parse_qsl(value)
    found = []
    if record := _record_parameter(path, query):
        found.append(f"{record[0]}={{id}}")
    if _SCRIPT.search(path):
        found += [f"{k}={v}" for k, v in query if _ACTION_KEY.match(k) and _WORD.match(v)][:1]
    return f"?{'&'.join(found)}" if found else ""


def is_script(template: str) -> bool:
    return bool(_SCRIPT.search(template.partition("?")[0]))


def is_card(template: str) -> bool:
    """Vero se il modello indica la scheda di un solo record."""
    return template.endswith(("/{id}", "={id}"))


def record_id(url: str) -> str:
    """Identificativo del record di una scheda."""
    parts = urlsplit(url)
    record = _record_parameter(parts.path, parse_qsl(parts.query))
    return record[1] if record else parts.path.rpartition("/")[2]


def split_origin(template: str) -> tuple[str, str]:
    """I modelli dei servizi collegati iniziano con l'origine: `https://api.x/orders`."""
    if "://" not in template:
        return "", template
    scheme, _, rest = template.partition("://")
    host, _, path = rest.partition("/")
    return f"{scheme}://{host}", f"/{path}"
