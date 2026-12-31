"""Riduce i dati acquisiti a ciò che serve: struttura, più campioni oscurati."""

import re
from typing import Any

from app.core.logging import REDACTED

_SENSITIVE_NAME = re.compile(
    r"(?i)(password|passwd|secret|token|api[_-]?key|session|authorization|cookie|csrf|otp|iban"
    r"|card|cvv|ssn|tax_?code|codice_?fiscale|phone|telefono|address|indirizzo|birth)"
)
# `%40`: negli indirizzi la chiocciola è codificata.
_EMAIL = re.compile(r"[\w.+-]+(?:@|%40)[\w-]+(?:\.[\w-]+)+")
_LONG_TOKEN = re.compile(r"\b(?=\w*\d)[\w-]{32,}\b")
_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
MAX_ITEMS = 20
MAX_TEXT = 200


def is_sensitive_name(name: str) -> bool:
    return bool(_SENSITIVE_NAME.search(name))


def redact_text(text: str) -> str:
    for pattern in (_EMAIL, _CARD, _LONG_TOKEN):
        text = pattern.sub(REDACTED, text)
    return text


def redact_emails(url: str) -> str:
    """Per gli indirizzi: gli identificativi lunghi servono, le email no."""
    return _EMAIL.sub(REDACTED, url)


def has_personal_data(text: str) -> bool:
    return REDACTED in text or bool(_EMAIL.search(text))


def redact_json(value: Any, depth: int = 0) -> Any:
    if depth > 8:
        return REDACTED
    if isinstance(value, dict):
        return {
            # Anche il nome può essere un dato: {"utente@example.com": {...}}.
            redact_text(str(k)): REDACTED
            if is_sensitive_name(str(k))
            else redact_json(v, depth + 1)
            for k, v in list(value.items())[:100]
        }
    if isinstance(value, list):
        return [redact_json(item, depth + 1) for item in value[:MAX_ITEMS]]
    if isinstance(value, str):
        return redact_text(value[:MAX_TEXT])
    return value


def redact_labels(value: Any) -> Any:
    """Oscura le scritte dei componenti; selettori e valori servono per ritrovarli."""
    if isinstance(value, dict):
        shown = {"label", "caption", "record"}
        return {
            key: redact_text(item)
            if key in shown and isinstance(item, str)
            else [redact_text(text) for text in item]
            if key == "option_labels"
            else redact_labels(item)
            for key, item in value.items()
        }
    return [redact_labels(item) for item in value] if isinstance(value, list) else value


def _strip_input_value(match: re.Match[str]) -> str:
    return re.sub(r"""(?i)\svalue\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""", "", match.group(0))


def redact_html(html: str) -> str:
    """Toglie i valori dai campi: possono contenere token CSRF o dati personali."""
    return redact_text(
        re.sub(
            r"""(?is)<input\b(?=[^>]*type=["']?(?:hidden|password|email|tel))[^>]*>""",
            _strip_input_value,
            html,
        )
    )
