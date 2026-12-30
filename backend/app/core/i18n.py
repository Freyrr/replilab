"""Lingua dei testi prodotti da Replilab.

I testi nascono e si salvano in italiano; si traducono solo in uscita, nella lingua della
richiesta. Così la lingua si cambia senza ripetere le analisi. Il worker non ha una richiesta e
scrive sempre in italiano. Ciò che viene dal sito analizzato non è nel catalogo e resta com'è.
"""

import re
from contextvars import ContextVar
from functools import lru_cache
from http.cookies import CookieError, SimpleCookie
from typing import Annotated, Any

from pydantic import AfterValidator
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.i18n_en import MESSAGES, NAMES

LANGUAGE_COOKIE = "replilab_lang"
DEFAULT_LANGUAGE = "it"
language: ContextVar[str] = ContextVar("language", default=DEFAULT_LANGUAGE)

# `{nome}` resta com'è, `{nome*}` si traduce a sua volta, `{nome#}` è un numero.
PLACEHOLDER = re.compile(r"\{(\w+)([*#]?)\}")
_SPLIT = re.compile(r"(\{\w+\})")


def _compile(source: str, target: str) -> tuple[re.Pattern[str], str, frozenset[str]]:
    pattern, end = "", 0
    for match in PLACEHOLDER.finditer(source):
        kind = r"\d+" if match[2] == "#" else ".*?"
        pattern += re.escape(source[end : match.start()]) + f"(?P<{match[1]}>{kind})"
        end = match.end()
    nested = frozenset(m[1] for m in PLACEHOLDER.finditer(source) if m[2] == "*")
    return re.compile(pattern + re.escape(source[end:]), re.DOTALL), target, nested


# Prima i modelli con più testo fisso: sono i più specifici.
def _patterns(messages: dict[str, str]) -> list[tuple[re.Pattern[str], str, frozenset[str]]]:
    ranked = sorted(messages.items(), key=lambda item: -len(PLACEHOLDER.sub("", item[0])))
    return [_compile(source, target) for source, target in ranked if "{" in source]


_ENGLISH, _ENGLISH_NAMES = _patterns(MESSAGES), _patterns(NAMES)


@lru_cache(maxsize=8192)
def _english(text: str, name: bool = False) -> str:
    if not name and text in MESSAGES:
        return MESSAGES[text]
    for pattern, target, nested in _ENGLISH_NAMES if name else _ENGLISH:
        if match := pattern.fullmatch(text):
            values: dict[str, str] = {}
            for key, value in match.groupdict().items():
                inner = _english(value) if key in nested and value != text else value
                values[key] = inner
            return "".join(
                values[part[1:-1]] if index % 2 else part
                for index, part in enumerate(_SPLIT.split(target))
            )
    return text


def tr(text: str) -> str:
    """Il testo nella lingua della richiesta, o invariato se non è nel catalogo."""
    return _english(text) if language.get() == "en" else text


def tr_name(text: str) -> str:
    """Come `tr`, ma solo per i nomi composti da Replilab: gli altri vengono dal sito."""
    return _english(text, name=True) if language.get() == "en" else text


# Per i campi delle risposte che contengono testi prodotti da Replilab.
Translated = Annotated[str, AfterValidator(tr)]
TranslatedName = Annotated[str, AfterValidator(tr_name)]


def tr_lines(text: str) -> str:
    return "\n".join(tr(line) for line in text.split("\n"))


def localize(value: Any, names: frozenset[str]) -> Any:
    """Traduce i testi che si trovano sotto le chiavi indicate, a ogni livello."""

    def walk(item: Any, wanted: bool) -> Any:
        if isinstance(item, dict):
            return {key: walk(child, key in names) for key, child in item.items()}
        if isinstance(item, list):
            return [walk(child, wanted) for child in item]
        return tr(item) if wanted and isinstance(item, str) else item

    return walk(value, False)


class LanguageMiddleware:
    """La lingua arriva da un cookie, così vale anche per i file scaricati con un link."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        chosen = DEFAULT_LANGUAGE
        for name, value in scope.get("headers", []):
            if name == b"cookie":
                try:
                    cookie = SimpleCookie(value.decode("latin-1")).get(LANGUAGE_COOKIE)
                except CookieError:
                    cookie = None
                if cookie is not None and cookie.value == "en":
                    chosen = "en"
        token = language.set(chosen)
        try:
            await self._app(scope, receive, send)
        finally:
            language.reset(token)
