"""Record che dicono da sé di che tipo sono, ed elenchi con le colonne separate dai valori."""

from collections.abc import Iterable
from typing import Any

from app.core.declared_models import declared_models
from app.core.json_schema import Schema, infer_schema, merge_schemas
from app.persistence.models import ApiObservation

# Campo che contiene il nome del modello, es. {"doctype": "Sales Order", "name": "SO-1"}.
_TYPE_KEYS = ("doctype", "__typename")
# Parametri con cui la richiesta dice quale modello vuole.
_ASKED = ("doctype", "model", "entity")
_COLUMNS, _VALUES = ("keys", "columns", "fields"), ("values", "rows", "data")
_MAX_DEPTH = 4

Records = tuple[str, Schema, list[dict[str, Any]]]


def is_identifier(name: str) -> bool:
    return name.lower() in ("id", "uuid", "_id")


def identifier_of(names: Iterable[str]) -> str:
    """Il campo che identifica il record; `name` vale solo se il record dichiara il suo tipo."""
    known = list(names)
    if found := next(filter(is_identifier, known), ""):
        return found
    return "name" if "name" in known and any(key in known for key in _TYPE_KEYS) else ""


def _type_of(value: Any) -> str:
    if not isinstance(value, dict) or not identifier_of(value):
        return ""
    return next((v for key in _TYPE_KEYS if isinstance(v := value.get(key), str) and v), "")


def typed_records(schema: Schema | None, sample: Any) -> list[Records]:
    """Cerca i record che dichiarano il proprio tipo; quelli annidati si seguono dopo."""
    found: dict[tuple[str, str], tuple[Schema, dict[str, Any]]] = {}

    def add(name: str, known: Schema, row: dict[str, Any]) -> None:
        # La descrizione di un modello non è un record dell'applicazione.
        if declared_models(row):
            return
        # Dello stesso record può arrivare anche una scheda di servizio: vale il più completo.
        key = (name, str(row[identifier_of(row)]))
        if key not in found or len(found[key][1]) < len(row):
            found[key] = (known, row)

    def visit(known: Schema, value: Any, depth: int) -> None:
        if depth > _MAX_DEPTH:
            return
        if isinstance(value, dict):
            if name := _type_of(value):
                add(name, known, value)
                return
            for key, item in value.items():
                visit(known.get("properties", {}).get(key, {}), item, depth + 1)
        elif isinstance(value, list):
            # Lo schema dell'elenco vale per il record solo se sono tutti dello stesso tipo.
            same = len({_type_of(item) for item in value}) == 1
            for item in value:
                visit(known.get("items", {}) if same else infer_schema(item), item, depth + 1)

    visit(schema or {}, sample, 0)
    grouped: dict[str, tuple[Schema, list[dict[str, Any]]]] = {}
    for (name, _), (known, row) in found.items():
        merged, rows = grouped.get(name, ({}, []))
        grouped[name] = (merge_schemas(merged, known), [*rows, row])
    return [(name, known, rows) for name, (known, rows) in grouped.items()]


def asked_type(item: ApiObservation) -> str:
    """Modello chiesto dalla richiesta, quando la risposta non lo ripete."""
    sent = item.request_sample
    inner = sent.get("params") if isinstance(sent, dict) else None
    for source in (item.query, sent, inner):
        if isinstance(source, dict):
            for key in _ASKED:
                if isinstance(value := source.get(key), str) and value:
                    return value
    return ""


def split_table(sample: Any) -> list[dict[str, Any]]:
    """Righe di `{"keys": ["name", "total"], "values": [["SO-1", 10]]}`, anche in un involucro."""
    if not isinstance(sample, dict):
        return []
    columns: list[Any] = next(
        (sample[key] for key in _COLUMNS if isinstance(sample.get(key), list)), []
    )
    rows: list[Any] = next(
        (sample[key] for key in _VALUES if isinstance(sample.get(key), list)), []
    )
    if columns and rows and all(isinstance(column, str) for column in columns):
        if all(isinstance(row, list) and len(row) == len(columns) for row in rows):
            return [dict(zip(columns, row, strict=True)) for row in rows]
        return []
    inner = [value for value in sample.values() if isinstance(value, dict)]
    return split_table(inner[0]) if len(sample) == 1 and inner else []
