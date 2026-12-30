"""Lingua dei testi: catalogo completo, dati del sito intatti, scelta tramite cookie."""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as package
from app.core.i18n import LANGUAGE_COOKIE, PLACEHOLDER, language, localize, tr, tr_name
from app.core.i18n_en import MESSAGES
from app.main import app

# Le chiamate che producono un messaggio per la persona, e la posizione del testo.
_CALLS = {
    "NotFoundError": 0,
    "ConflictError": 0,
    "RejectedError": 0,
    "PolicyViolation": 0,
    "CrawlError": 0,
    "PageChanged": 0,
    "_gap": 0,
    "HTTPException": 1,
}
_KEYWORDS = {"stopped", "description", "name", "steps", "preconditions", "postconditions"}
_FOLDERS = ("api", "domain", "services/browser", "services/crawler", "orchestration")


@pytest.fixture
def english() -> Iterator[None]:
    token = language.set("en")
    yield
    language.reset(token)


def _text(node: ast.expr, constants: dict[str, str]) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        text = ""
        for part in node.values:
            if isinstance(part, ast.Constant):
                text += str(part.value)
            elif isinstance(part, ast.FormattedValue) and isinstance(part.value, ast.Name):
                text += constants.get(part.value.id, "3")
            else:
                text += "3"
        return text
    return None


def _messages() -> Iterator[tuple[str, str]]:
    root = Path(package.__path__[0])
    for path in (p for folder in _FOLDERS for p in (root / folder).rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        constants = {
            target.id: node.value.value
            for node in tree.body
            if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
            for target in node.targets
            if isinstance(target, ast.Name)
        }
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            function = node.func
            name = function.attr if isinstance(function, ast.Attribute) else ""
            name = function.id if isinstance(function, ast.Name) else name
            candidates = [k.value for k in node.keywords if k.arg in _KEYWORDS]
            if name in _CALLS and len(node.args) > _CALLS[name]:
                candidates.append(node.args[_CALLS[name]])
            for candidate in candidates:
                text = _text(candidate, constants)
                # Una parola sola, o senza spazi, è un nome tecnico e non un messaggio.
                if text and re.search(r"[a-zà-ù]{3,} |  ?[a-zà-ù]{3,}", text):
                    yield f"{path.name}:{candidate.lineno}", text


def test_every_message_has_a_translation(english: None) -> None:
    found = list(_messages())
    assert len(found) > 60
    assert [item for item in found if tr(item[1]) == item[1]] == []


def test_translations_keep_the_same_values() -> None:
    for source, target in MESSAGES.items():
        names = sorted(match[1] for match in PLACEHOLDER.finditer(source))
        assert names == sorted(match[1] for match in PLACEHOLDER.finditer(target)), source


def test_nested_messages(english: None) -> None:
    assert tr("Sorgente: Richiede accesso: https://a.test: 3 pagine non visitate") == (
        "Source: Requires sign-in: https://a.test: 3 pages not visited"
    )
    assert tr("Sorgente: WebSocket bloccato per sicurezza: contenuti in tempo reale non osservati")
    assert tr("Ruoli diversi: «nessuno» e «capo»") == "Different roles: “none” and “capo”"


def test_names_with_brackets(english: None) -> None:
    assert tr("## TC1 Esci (admin) (Demo) (dedotto)") == "## TC1 Esci (admin) (Demo) (inferred)"
    assert tr("- **F1** Voci [a] [osservato; evidenze: nessuna evidenza]") == (
        "- **F1** Voci [a] [observed; evidence: no evidence]"
    )


def test_site_content_is_left_alone(english: None) -> None:
    assert tr("Ordini in corso") == "Ordini in corso"
    # Titoli di pagina uguali a un nostro messaggio.
    assert tr_name("Accesso effettuato") == "Accesso effettuato"
    assert tr_name("Dettaglio di ordini") == "Details of ordini"
    data = {"error": "Sessione scaduta", "facts": {"stato": "Sessione scaduta"}}
    assert localize(data, frozenset({"error"})) == {
        "error": "Session expired",
        "facts": {"stato": "Sessione scaduta"},
    }


@pytest.mark.integration
def test_errors_are_translated(temporary_database: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.persistence.database import get_session
    from app.persistence.models import Base

    engine = create_engine(temporary_database)
    Base.metadata.create_all(engine)

    def session() -> Iterator[Session]:
        with Session(engine) as current:
            yield current

    app.dependency_overrides[get_session] = session
    try:
        client = TestClient(app, base_url="http://localhost")
        expected = {"": "Accesso richiesto", "en": "Sign-in required", "xx": "Accesso richiesto"}
        for value, text in expected.items():
            headers = {"Cookie": f"{LANGUAGE_COOKIE}={value}"}
            assert client.get("/api/v1/projects", headers=headers).json() == {"detail": text}
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
