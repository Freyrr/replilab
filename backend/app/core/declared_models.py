"""Modelli di dati che l'applicazione descrive da sé.

Molti gestionali inviano all'interfaccia l'elenco dei campi di ogni modello, con tipo, valori
ammessi e modello a cui rimandano. Si conserva solo questa struttura, mai i dati.
"""

import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.redaction import redact_text

_KINDS = {
    "string": "char text string varchar html date datetime time timestamp uuid email url phone"
    " binary file image attach attachimage smalltext longtext texteditor markdowneditor htmleditor"
    " code data readonly password color barcode signature geolocation icon autocomplete"
    " dynamiclink",
    "integer": "int integer bigint long many2onereference",
    "number": "float decimal number monetary currency percent double numeric duration rating",
    "boolean": "bool boolean check checkbox",
    "object": "json properties propertiesdefinition",
    "choice": "selection select enum choice radio",
    "one": "many2one manytoone onetoone one2one link lookup belongsto foreignkey",
    "many": "one2many onetomany many2many manytomany table tablemultiselect hasmany",
}
_KIND = {word: kind for kind, words in _KINDS.items() for word in words.split()}
# Servono solo a impaginare: non contengono dati.
_LAYOUT = {"sectionbreak", "columnbreak", "tabbreak", "button", "heading", "fold", "image"}
_TARGETS = ("relation", "related_model", "target_model", "references", "options")
_MAX_MODELS, _MAX_FIELDS, _MAX_VALUES, _MAX_DEPTH = 60, 400, 60, 7
# Con meno campi è più facile confondersi con una struttura qualsiasi.
_MIN_FIELDS = 3


class DeclaredField(BaseModel):
    name: str
    label: str = ""
    kind: Literal["string", "integer", "number", "boolean", "object", "choice", "one", "many"]
    required: bool = False
    # Modello a cui rimanda e, per gli elenchi, il campo che lì indica il ritorno.
    target: str = ""
    inverse: str = ""
    values: list[str] = Field(default_factory=list)


class DeclaredModel(BaseModel):
    # Vuoto se la risposta non lo dice: vale il nome nel percorso della chiamata.
    name: str = ""
    fields: list[DeclaredField]


def _text(value: Any, limit: int = 100) -> str:
    return redact_text(value.strip()[:limit]) if isinstance(value, str) else ""


def _values(raw: Any) -> list[str]:
    """Valori ammessi: `[["draft", "Bozza"]]`, `["draft"]` oppure un valore per riga."""
    items = raw.split("\n") if isinstance(raw, str) else raw if isinstance(raw, list) else []
    found = []
    for item in items[:_MAX_VALUES]:
        if isinstance(item, dict):
            item = item.get("value", item.get("name"))
        elif isinstance(item, list):
            item = item[0] if item else ""
        if text := _text(item):
            found.append(text)
    return list(dict.fromkeys(found))


def _field(name: Any, raw: Any) -> DeclaredField | Literal["layout"] | None:
    if not isinstance(raw, dict):
        return None
    declared = raw.get("fieldtype", raw.get("type"))
    if not isinstance(declared, str) or not isinstance(name, str) or not name:
        return None
    word = re.sub(r"[\W_]+", "", declared).lower()
    if word in _LAYOUT and "fieldtype" in raw:
        return "layout"
    kind = _KIND.get(word)
    if kind is None:
        return None
    target = ""
    if kind in ("one", "many"):
        target = next((text for key in _TARGETS if (text := _text(raw.get(key)))), "")
        if not target:
            kind = "string" if kind == "one" else "object"
    return DeclaredField.model_validate(
        {
            "name": name[:100],
            "label": _text(raw.get("string") or raw.get("label")),
            "kind": kind,
            "required": raw.get("required") in (True, 1) or raw.get("reqd") in (True, 1),
            "target": target,
            "inverse": _text(raw.get("relation_field")),
            "values": _values(raw.get("selection", raw.get("options", raw.get("choices"))))
            if kind == "choice"
            else [],
        }
    )


def _fields(raw: Any) -> list[DeclaredField]:
    """Vuoto se non sono, quasi tutti, descrizioni di campi."""
    if isinstance(raw, dict):
        pairs = list(raw.items())
    elif isinstance(raw, list) and all(isinstance(item, dict) for item in raw):
        pairs = [(item.get("fieldname", item.get("name")), item) for item in raw]
    else:
        return []
    # `fieldtype` è un nome che si usa solo per descrivere campi: ne basta uno.
    explicit = bool(pairs) and all(isinstance(i, dict) and "fieldtype" in i for _, i in pairs)
    least = 1 if explicit else _MIN_FIELDS
    if len(pairs) < least:
        return []
    parsed = [_field(name, item) for name, item in pairs[:_MAX_FIELDS]]
    if sum(item is not None for item in parsed) < 0.8 * len(parsed):
        return []
    found = [item for item in parsed if isinstance(item, DeclaredField)]
    return found if len(found) >= least else []


def declared_models(body: Any) -> list[DeclaredModel]:
    """Cerca nella risposta gruppi di campi descritti con nome e tipo."""
    found: dict[str, DeclaredModel] = {}

    def add(name: str, fields: list[DeclaredField]) -> None:
        # Lo stesso modello può comparire due volte: vale la descrizione più ricca.
        if name not in found or len(found[name].fields) < len(fields):
            found[name] = DeclaredModel(name=name, fields=fields)

    def visit(value: Any, parent: str, depth: int) -> None:
        if depth > _MAX_DEPTH or len(found) >= _MAX_MODELS:
            return
        if isinstance(value, list):
            for item in value[:_MAX_MODELS]:
                visit(item, "", depth + 1)
        if not isinstance(value, dict):
            return
        if fields := _fields(value.get("fields")):
            add(_text(value.get("name")) or _text(value.get("model")) or parent, fields)
            return
        for key, item in value.items():
            visit(item, _text(key), depth + 1)

    content = body.get("result") if isinstance(body, dict) and "jsonrpc" in body else body
    if fields := _fields(content) if isinstance(content, dict) else []:
        return [DeclaredModel(fields=fields)]
    visit(content, "", 0)
    return list(found.values())
