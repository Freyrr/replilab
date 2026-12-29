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


def path_template(url: str) -> str:
    """`/orders/12` diventa `/orders/{id}`."""
    parts = urlsplit(url)
    path = parts.path or "/"
    if _CLIENT_ROUTE.match(parts.fragment):
        path += "#" + parts.fragment.partition("?")[0]
    return "/".join("{id}" if _IDENTIFIER.match(s) else s for s in path.split("/"))


def split_origin(template: str) -> tuple[str, str]:
    """I modelli dei servizi collegati iniziano con l'origine: `https://api.x/orders`."""
    if "://" not in template:
        return "", template
    scheme, _, rest = template.partition("://")
    host, _, path = rest.partition("/")
    return f"{scheme}://{host}", f"/{path}"
