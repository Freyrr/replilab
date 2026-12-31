"""Entità e relazioni ricavate dalle strutture dati osservate."""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import unquote
from uuid import UUID

from app.core.declared_models import DeclaredField, DeclaredModel
from app.core.json_schema import Schema, infer_schema, merge_schemas
from app.core.logging import REDACTED
from app.domain.analysis.api import endpoint_key
from app.domain.analysis.records import (
    asked_type,
    identifier_of,
    is_identifier,
    split_table,
    typed_records,
)
from app.domain.analysis.snapshot import (
    Snapshot,
    entity_name,
    folder_of,
    generic_script,
    page_evidence,
    resource_of,
)
from app.persistence.models import ApiObservation, Page
from app.schemas.findings import (
    AnalysisResult,
    DraftStatus,
    EntityAttribute,
    EntityAttributes,
    FindingDraft,
    RelationDraft,
)
from app.services.crawler.urls import is_card, is_script, record_id, split_origin

_REFERENCE = re.compile(r"^(.+?)(?:_id|Id|ID|_uuid)$")
_REFERENCES = re.compile(r"^(.+?)(?:_ids|Ids|IDs|_uuids)$")
_LISTINGS = {"list", "index", "browse", "search"}
# Nome dato da Replilab a un campo che non ne ha uno.
_UNNAMED = re.compile(r"^(campo|elemento)-\d+$")
# Righe di un ordine con il loro prodotto e la sua categoria: oltre non serve scendere.
_MAX_NESTING = 4
# Con meno campi in comune due record diversi si somigliano per caso.
_MIN_SHAPE = 3
_DECLARED_TYPES = {
    "string": "string",
    "choice": "string",
    "integer": "integer",
    "number": "number",
    "boolean": "boolean",
    "object": "object",
}


def _types(schema: Schema) -> list[str]:
    kind = schema.get("type", [])
    return [kind] if isinstance(kind, str) else list(kind)


# Involucri che non dicono che cosa contengono: il nome viene dal percorso.
_ENVELOPES = {"data", "result", "item", "payload", "response", "content", "record", "value"}


def _unwrap(schema: Schema | None, sample: Any) -> tuple[Schema | None, Any, str]:
    """Apre un oggetto incartato, es. {"user": {"id": 1}}, e dice come si chiama."""
    if not schema or schema.get("type") != "object":
        return schema, sample, ""
    properties = schema.get("properties", {})
    if any(
        is_identifier(name) or value.get("type") == "array" for name, value in properties.items()
    ):
        return schema, sample, ""
    inner = [
        (name, value)
        for name, value in properties.items()
        if value.get("type") == "object" and any(map(is_identifier, value.get("properties", {})))
    ]
    if len(inner) != 1:
        return schema, sample, ""
    name, value = inner[0]
    nested = sample.get(name) if isinstance(sample, dict) else None
    return value, nested, "" if name.lower() in _ENVELOPES else name


def _collections(schema: Schema | None, sample: Any) -> list[tuple[str, Schema, list[Any]]]:
    """Più elenchi nella stessa risposta, es. {"orders": [...], "customers": [...]}."""
    properties = (schema or {}).get("properties", {})
    if any(map(is_identifier, properties)):
        return []
    found = []
    for name, value in properties.items():
        items = value.get("items", {})
        if name.lower() not in _ENVELOPES and any(map(is_identifier, items.get("properties", {}))):
            rows = sample.get(name) if isinstance(sample, dict) else None
            found.append((name, items, rows if isinstance(rows, list) else []))
    return found if len(found) > 1 else []


def _rpc_result(schema: Schema | None, sample: Any) -> tuple[Schema, Any] | None:
    """Contenuto di una risposta JSON-RPC: il suo `id` è della chiamata, non di un'entità."""
    properties = (schema or {}).get("properties", {})
    if "jsonrpc" not in properties:
        return None
    return properties.get("result", {}), sample.get("result") if isinstance(sample, dict) else None


def _rpc_resource(template: str) -> str:
    """`/call_kw/sale.order/read` -> `sale_order`: il modello, non il metodo chiamato."""
    named = [part for part in split_origin(template)[1].split("/") if "." in part.strip(".")]
    return named[-1].replace(".", "_") if named else ""


def _record(schema: Schema | None, sample: Any) -> tuple[Schema, list[dict[str, Any]], bool] | None:
    """Schema del singolo oggetto, esempi e se arriva da un elenco."""
    if not schema:
        return None
    if schema.get("type") == "array":
        items = schema.get("items", {})
        rows = [row for row in sample or [] if isinstance(row, dict)]
        return (items, rows, True) if items.get("type") == "object" else None
    if schema.get("type") != "object":
        return None
    lists = [
        (name, value)
        for name, value in schema.get("properties", {}).items()
        if value.get("type") == "array" and value.get("items", {}).get("type") == "object"
    ]
    # Involucro di paginazione, es. {"items": [...], "total": 3}.
    if len(lists) == 1 and "id" not in schema["properties"]:
        name, value = lists[0]
        return _record(value, (sample or {}).get(name))
    return schema, [sample] if isinstance(sample, dict) else [], False


_ACTION_SEGMENTS = {"filter", "find", "query", "search"}
_SCHEMA_SEGMENTS = {"api", "rest"}


def entity_resource(template: str, from_list: bool) -> str:
    if from_list:
        named = [s for s in template.split("/") if s and s != "{id}"]
        # `/rest/products/search` elenca prodotti: `search` è l'operazione, non la risorsa.
        if (
            len(named) >= 2
            and named[-1].lower() in _ACTION_SEGMENTS
            and named[-2].lower() not in _SCHEMA_SEGMENTS
        ):
            return named[-2]
        return named[-1] if named else ""
    return resource_of(template)


@dataclass
class Reference:
    """Un campo che rimanda a record di un'altra entità."""

    target: str
    many: bool = False
    # Vero se lo dichiara l'applicazione, non solo il nome del campo.
    declared: bool = False
    # Campo dell'altra entità che indica il ritorno.
    inverse: str = ""
    id_types: list[str] = field(default_factory=list)
    # Coppie (record, record collegato) viste negli esempi.
    pairs: set[tuple[str, str]] = field(default_factory=set)
    # Pagine che mostrano il collegamento, quando non viene dai dati.
    evidence: list[UUID] = field(default_factory=list)


class EntityEvidence:
    def __init__(self) -> None:
        self.schema: Schema = {}
        self.samples: list[dict[str, Any]] = []
        self.evidence: list[UUID] = []
        self.sources: dict[str, set[str]] = defaultdict(set)
        self.endpoints: dict[str, tuple[bool, list[UUID]]] = {}
        self.form_fields: dict[str, tuple[bool, str]] = {}
        self.pages: list[str] = []
        self.id_types: list[str] = ["string"]
        self.declared: dict[str, tuple[DeclaredField, str]] = {}
        self.declared_in: list[UUID] = []
        self.references: dict[str, Reference] = {}
        # Etichette delle pagine generate dal server: nome del campo -> etichetta, pagina.
        self.page_fields: dict[str, tuple[str, str]] = {}
        # Vero se risponde un indirizzo suo; falso se compare solo dentro altri record.
        self.direct = False
        self.identifier = ""

    def add(self, schema: Schema, samples: list[Any], evidence: UUID, key: str) -> None:
        if self.direct and self.schema:
            # Un riassunto del record non rende facoltativi i campi della risposta completa.
            required = self.schema.get("required", [])
            self.schema = merge_schemas(self.schema, schema) | {"required": required}
        else:
            self.schema = merge_schemas(self.schema, schema)
        self.samples += [row for row in samples if isinstance(row, dict)]
        self.evidence.append(evidence)
        properties = schema.get("properties", {})
        self.identifier = self.identifier or identifier_of(properties)
        for name in properties:
            self.sources[name].add(key)
        self.reached(key, False, evidence)

    def reached(self, key: str, writes: bool, evidence: UUID) -> None:
        known, ids = self.endpoints.get(key, (writes, []))
        self.endpoints[key] = (known, [*ids, evidence] if evidence not in ids else ids)

    @property
    def id_type(self) -> list[str]:
        for name, schema in self.schema.get("properties", {}).items():
            if name == self.identifier:
                return [kind for kind in _types(schema) if kind != "null"]
        return self.id_types if self.pages else []


@dataclass
class _Seen:
    """Record di un'entità trovati in una risposta."""

    name: str
    schema: Schema
    samples: list[Any]
    evidence: UUID
    key: str
    depth: int = 0


def collect_entities(snapshot: Snapshot) -> dict[str, EntityEvidence]:
    entities: dict[str, EntityEvidence] = {}
    records: list[_Seen] = []
    # Entità del record che ogni pagina ha caricato, se è quello indicato dal suo indirizzo.
    cards: dict[UUID, set[str]] = defaultdict(set)
    for item in snapshot.observations:
        if not 200 <= item.status_code < 300:
            continue
        rpc = _rpc_result(item.response_schema, item.response_sample)
        _add_declared(item, entities)
        unwrapped, sample, named = (
            (*rpc, _rpc_resource(item.template))
            if rpc
            else _unwrap(item.response_schema, item.response_sample)
        )
        key = endpoint_key(item)
        changes = item.method not in ("GET", "HEAD") and not item.declared_read

        def seen(
            name: str,
            schema: Schema,
            rows: list[Any],
            *,
            key: str = key,
            writes: bool = changes,
            evidence: UUID = item.evidence_id,
        ) -> None:
            entity = entities.setdefault(name, EntityEvidence())
            entity.reached(key, writes, evidence)
            entity.add(schema, rows, evidence, key)
            records.append(_Seen(name, schema, rows, evidence, key))

        # Il record stesso dice di che tipo è.
        if typed := typed_records(item.response_schema, item.response_sample):
            for name, schema, rows in typed:
                seen(entity_name(name), schema, rows)
                _add_card(snapshot, item, cards, entity_name(name), rows)
            continue
        wanted = asked_type(item)
        if wanted and (rows := split_table(item.response_sample)):
            if {"name", "id"} & set(rows[0]):
                entities.setdefault(entity_name(wanted), EntityEvidence()).identifier = (
                    identifier_of(rows[0]) or "name"
                )
                seen(entity_name(wanted), infer_schema(rows)["items"], rows)
            continue
        named = named or (wanted if rpc else "")
        if several := _collections(unwrapped, sample):
            for name, schema, rows in several:
                seen(entity_name(name), schema, rows)
            continue
        if rpc and not named:
            continue  # il percorso non dice di che cosa parla la chiamata
        record = _record(unwrapped, sample)
        if record is None:
            continue
        schema, samples, from_list = record
        # Senza un identificativo è un riepilogo o un DTO, non un'entità.
        if not any(is_identifier(name) for name in schema.get("properties", {})):
            continue
        resource = named or entity_resource(item.template, from_list)
        if not resource:
            continue
        seen(entity_name(resource), schema, samples)
        _add_card(snapshot, item, cards, entity_name(resource), samples)
    for entity in entities.values():
        entity.direct = bool(entity.schema)

    _add_nested(records, entities)
    _add_unseen_declared(entities)
    _add_referenced(snapshot, entities)
    places = _Cards(snapshot)
    _add_listed(snapshot, entities, cards, places)
    _add_page_structure(snapshot, entities, places)
    for action in snapshot.actions:
        fields = [
            f for f in action.fields if f["type"] != "hidden" and not _UNNAMED.match(f["name"])
        ]
        if action.method != "POST" or not fields or "{id}" in action.endpoint:
            continue
        if generic_script(action.endpoint) in _LISTINGS:
            continue  # filtri e colonne di un elenco, non campi del record
        name = entity_name(resource_of(action.endpoint))
        if name not in entities:
            continue
        for asked in fields:
            entities[name].form_fields[asked["name"]] = (asked["required"], action.endpoint)
            match = _REFERENCE.match(asked["name"])
            if match and entity_name(match.group(1)) in entities:
                entities[name].references.setdefault(
                    asked["name"], Reference(entity_name(match.group(1)))
                )
        if page := snapshot.page(action.page_id):
            entities[name].evidence += page_evidence(page)
    return {name: entity for name, entity in entities.items() if entity.evidence}


def _add_card(
    snapshot: Snapshot,
    item: ApiObservation,
    cards: dict[UUID, set[str]],
    name: str,
    rows: list[Any],
) -> None:
    page = snapshot.page(item.page_id) if item.page_id else None
    if page and len(rows) == 1 and _identity(rows[0]) == unquote(record_id(page.url)):
        cards[page.id].add(name)


def _add_declared(item: ApiObservation, entities: dict[str, EntityEvidence]) -> None:
    for raw in item.declared_models or []:
        model = DeclaredModel.model_validate(raw)
        name = entity_name(model.name or _rpc_resource(item.template))
        if not name:
            continue
        entity = entities.setdefault(name, EntityEvidence())
        for declared in model.fields:
            entity.declared.setdefault(declared.name, (declared, endpoint_key(item)))
        entity.declared_in.append(item.evidence_id)


def _add_unseen_declared(entities: dict[str, EntityEvidence]) -> None:
    """Un modello descritto vale anche senza averne visto i record, se ha un'identità o dei
    riferimenti: altrimenti può essere la configurazione di un modulo."""
    for name, entity in list(entities.items()):
        fields = [declared for declared, _ in entity.declared.values()]
        linked = any(f.kind in ("one", "many") or is_identifier(f.name) for f in fields)
        if not entity.schema and not linked:
            del entities[name]
            continue
        entity.evidence += entity.declared_in
        for declared in fields:
            if declared.target and declared.name not in entity.references:
                entity.references[declared.name] = _declared_reference(declared)


def _declared_reference(declared: DeclaredField) -> Reference:
    return Reference(entity_name(declared.target), declared.kind == "many", True, declared.inverse)


def _identity(value: Any, key: str = "") -> str | None:
    """Identificativo del record collegato: `7`, `{"id": 7, …}` oppure `[7, "Azzurra"]`."""
    if isinstance(value, dict):
        value = value.get(key or identifier_of(value))
    elif _is_pair(value):
        value = value[0]
    if value is None or isinstance(value, bool | dict | list) or value in ("", REDACTED):
        return None
    return str(value)


def _is_pair(value: Any) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 2
        and type(value[0]) is int
        and isinstance(value[1], str)
    )


def record_label(value: Any) -> str | None:
    """Nome mostrato di un record collegato, es. la fase di una trattativa."""
    if _is_pair(value):
        return str(value[1])
    if isinstance(value, dict):
        names = (value.get(key) for key in ("display_name", "name", "label", "title"))
        return next((name for name in names if isinstance(name, str) and name), None)
    return value if isinstance(value, str) and value else None


def _add_nested(records: list[_Seen], entities: dict[str, EntityEvidence]) -> None:
    """Segue i record inclusi in altri record: cliente di un ordine, righe, etichette."""
    direct = {name: set(e.schema.get("properties", {})) for name, e in entities.items() if e.direct}
    queue = list(records)
    while queue:
        seen = queue.pop(0)
        owner = entities[seen.name]
        for name, schema in seen.schema.get("properties", {}).items():
            declared = owner.declared[name][0] if name in owner.declared else None
            values = [
                (_identity(row, owner.identifier), row.get(name))
                for row in seen.samples
                if isinstance(row, dict)
            ]
            filled = [(row, value) for row, value in values if value not in (None, False, "", [])]
            single = schema.get("properties", {})
            items = schema.get("items", {})
            nested: Schema | None = None
            if identifier_of(single):
                many, nested, id_types = False, schema, _id_types(single)
            elif identifier_of(items.get("properties", {})):
                many, nested, id_types = True, items, _id_types(items["properties"])
            elif (
                filled
                and all(_is_pair(value) for _, value in filled)
                and (declared.kind == "one" if declared else _REFERENCE.match(name))
            ):
                many, id_types = False, ["integer"]
            elif "array" in _types(schema) and not items.get("properties"):
                many, id_types = True, [kind for kind in _types(items) if kind != "null"]
                if not (declared and declared.target) and not _REFERENCES.match(name):
                    continue
            elif (declared and declared.target) or _REFERENCE.match(name):
                many = False
                id_types = [kind for kind in _types(schema) if kind not in ("null", "boolean")]
            else:
                continue
            if declared and declared.target:
                target = entity_name(declared.target)
            else:
                match = (_REFERENCES if many else _REFERENCE).match(name)
                target = entity_name(match.group(1) if match else name)
                if nested and target not in direct:
                    target = _same_shape(nested, direct) or target
            if not target:
                continue
            reference = owner.references.setdefault(
                name,
                Reference(target, many, bool(declared and declared.target)),
            )
            reference.id_types = reference.id_types or id_types
            if declared:
                reference.inverse = declared.inverse
            linked: list[Any] = []
            for row, value in filled:
                found = value if many and isinstance(value, list) else [value]
                linked += found
                for item in found:
                    if row is not None and (other := _identity(item)) is not None:
                        reference.pairs.add((row, other))
            if nested and seen.depth < _MAX_NESTING:
                entity = entities.setdefault(target, EntityEvidence())
                inner = {
                    "type": "object",
                    "properties": nested["properties"],
                    "required": nested.get("required", []),
                }
                entity.add(inner, linked, seen.evidence, seen.key)
                queue.append(_Seen(target, inner, linked, seen.evidence, seen.key, seen.depth + 1))


def _id_types(properties: dict[str, Schema]) -> list[str]:
    return [kind for kind in _types(properties[identifier_of(properties)]) if kind != "null"]


def _same_shape(nested: Schema, direct: dict[str, set[str]]) -> str:
    """`owner` con gli stessi campi di un utente è un utente, se il confronto è univoco."""
    fields = set(nested["properties"])
    if len(fields) < _MIN_SHAPE:
        return ""
    matches = [name for name, known in direct.items() if fields <= known]
    return matches[0] if len(matches) == 1 else ""


def _add_referenced(snapshot: Snapshot, entities: dict[str, EntityEvidence]) -> None:
    """Un riferimento a un'entità senza API vale se ne esistono le pagine di dettaglio."""
    for entity in list(entities.values()):
        for reference in entity.references.values():
            target = reference.target
            if target in entities:
                continue
            pages = [
                page
                for page in snapshot.usable_pages
                if is_card(page.template) and entity_name(resource_of(page.template)) == target
            ]
            if pages:
                entities[target] = found = EntityEvidence()
                found.evidence = [item for page in pages[:5] for item in page_evidence(page)]
                # Stesso tipo del riferimento: le due colonne devono corrispondere.
                found.id_types = reference.id_types or ["string"]
                found.pages = sorted({page.template for page in pages})


class _Cards:
    """Entità delle schede, comprese quelle divise in linguette."""

    def __init__(self, snapshot: Snapshot) -> None:
        links = {page.template for page in snapshot.usable_pages}
        for page in snapshot.usable_pages:
            tables = page.components.get("tables", [])
            places = [column for table in tables for column in table["columns"]]
            links |= {p.get("link", "") for p in [*places, *page.components.get("details", [])]}
        cards = {link for link in links if is_card(link)}
        self._folders = {folder_of(link) for link in cards if generic_script(link)}

    def entity(self, link: str) -> str:
        """Vuoto se non è una scheda."""
        if not is_card(link):
            return ""
        folder = folder_of(link)
        if is_script(link) and folder in self._folders:
            # `/orders/notes.php?id=3` è una linguetta di `/orders/card.php?id=3`.
            return entity_name(folder.rpartition("/")[2])
        return entity_name(resource_of(link))


def _add_listed(
    snapshot: Snapshot,
    entities: dict[str, EntityEvidence],
    cards: dict[UUID, set[str]],
    places: _Cards,
) -> None:
    """Pagine generate dal server: si deduce un'entità dall'elenco con un dettaglio, o da due
    dettagli diversi dello stesso tipo."""
    lists = {page.template for page in snapshot.usable_pages}
    # `/orders/list.php` elenca ciò che `/orders/card.php?id=3` mostra.
    named = {
        resource_of(template) for template in lists if is_script(template) and "?" not in template
    }
    details: dict[str, list[Page]] = defaultdict(list)
    for page in snapshot.usable_pages:
        if is_card(page.template):
            details[page.template].append(page)
    for template, pages in details.items():
        if any(len(cards.get(page.id, ())) == 1 for page in pages):
            continue  # l'API dice già che cos'è: il percorso le darebbe un secondo nome
        name = places.entity(template)
        known = (
            template.rpartition("/")[0] in lists
            or resource_of(template) in named
            or len({record_id(page.url) for page in pages}) > 1
        )
        if name and known and name not in entities:
            entities[name] = found = EntityEvidence()
            found.evidence = [item for page in pages[:5] for item in page_evidence(page)]
            found.pages = sorted({page.template for page in pages})
            numeric = all(record_id(page.url).isdigit() for page in pages)
            found.id_types = ["integer" if numeric else "string"]


def _field_name(label: str) -> str:
    return re.sub(r"\W+", "_", label).strip("_").lower()


def _add_page_structure(
    snapshot: Snapshot, entities: dict[str, EntityEvidence], cards: _Cards
) -> None:
    """Pagine generate dal server: colonne ed etichette sono campi, i link sono riferimenti."""
    for page in snapshot.usable_pages:
        own = cards.entity(page.template) or entity_name(resource_of(page.template))
        detail = is_card(page.template)
        for table in page.components.get("tables", []):
            columns = table["columns"]
            targets = [cards.entity(column.get("link", "")) for column in columns]
            linked = [target for target in targets if target]
            if not linked:
                continue
            # Il primo link di una riga apre la riga stessa, salvo che la pagina dica altro.
            name = own if own in linked and not detail else linked[0]
            _add_fields(entities, cards, page, name, columns)
            if detail and own in entities and name != own:
                label = table.get("caption") or name
                entities[own].references.setdefault(
                    _field_name(label), Reference(name, True, evidence=page_evidence(page))
                )
        if detail and own in entities:
            _add_fields(entities, cards, page, own, page.components.get("details", []))


def _add_fields(
    entities: dict[str, EntityEvidence],
    cards: _Cards,
    page: Page,
    name: str,
    places: list[dict[str, Any]],
) -> None:
    evidence = page_evidence(page)

    def known(target: str, template: str) -> EntityEvidence:
        if target not in entities:
            entities[target] = found = EntityEvidence()
            found.evidence, found.pages = list(evidence), [template]
        return entities[target]

    for place in places:
        link = place.get("link", "")
        target = cards.entity(link)
        entity = known(name, link if target == name else page.template)
        field_name = _field_name(place["label"])
        if not field_name or is_identifier(field_name):
            continue
        if entity.pages:
            entity.page_fields.setdefault(field_name, (place["label"], page.template))
        if target and target != name:
            known(target, link)
            if all(reference.target != target for reference in entity.references.values()):
                entity.references[field_name] = Reference(target, evidence=evidence)


def _attributes(entity: EntityEvidence) -> list[EntityAttribute]:
    required = set(entity.schema.get("required", []))
    found: dict[str, EntityAttribute] = {}

    def add(name: str, types: list[str], needed: bool, status: DraftStatus, source: str) -> None:
        if name in found:
            return
        reference = entity.references.get(name)
        found[name] = EntityAttribute(
            name=name,
            types=types,
            required=needed,
            identifier=name == (entity.identifier or "id") or is_identifier(name),
            status=status,
            sources=[source] if source else sorted(entity.sources[name]),
            references=reference.target if reference else "",
            many=reference.many if reference else False,
        )

    for name, schema in entity.schema.get("properties", {}).items():
        if name == REDACTED:
            continue  # il nome era un dato personale, non un campo
        add(name, _types(schema), name in required, "observed", "")
    if entity.pages:
        for template in entity.pages[:1]:
            add("id", entity.id_types, True, "inferred", template)
        found["id"].sources = entity.pages
    for name, (declared, endpoint) in entity.declared.items():
        needed = declared.required or name == entity.identifier or is_identifier(name)
        add(name, [], needed, "inferred", f"model {endpoint}")
        attribute = found[name]
        # Negli esempi un campo vuoto può valere `false`, e ogni campo sembra obbligatorio.
        attribute.required = needed
        attribute.label, attribute.values = declared.label, declared.values
        empty = {"null"} if {"null", "boolean"} & set(attribute.types) else set()
        if kind := _DECLARED_TYPES.get(declared.kind):
            attribute.types = [kind, *sorted(empty - {kind})] if kind != "boolean" else [kind]
        elif declared.kind == "one":
            attribute.types = [kind for kind in attribute.types if kind != "boolean"]
        else:
            attribute.types = ["array"]
    for name, (needed, endpoint) in sorted(entity.form_fields.items()):
        add(name, ["string"], needed, "inferred", f"form {endpoint}")
    for name, (label, template) in entity.page_fields.items():
        add(name, ["string"], False, "inferred", f"page {template}")
        found[name].label = found[name].label or label
    return list(found.values())


def _origin(entity: EntityEvidence) -> str:
    if entity.direct:
        return "Ricavata dalle risposte JSON osservate. "
    if entity.schema:
        return "Ricavata dai record inclusi in altre risposte JSON. "
    if entity.declared:
        return "Descritta dall'applicazione; nessun suo record è stato osservato. "
    return "Ricavata dalle pagine di dettaglio, senza API osservate. "


def analyze_semantic(snapshot: Snapshot) -> AnalysisResult:
    entities = collect_entities(snapshot)
    findings: list[FindingDraft] = []
    relations: list[RelationDraft] = []
    for name, entity in sorted(entities.items()):
        attributes = _attributes(entity)
        for attribute in attributes:
            # Di un campo mai visto pieno, il tipo è quello dell'identificativo a cui rimanda.
            if attribute.references in entities and not attribute.types:
                attribute.types = entities[attribute.references].id_type
        findings.append(
            FindingDraft(
                key=f"entity:{name}",
                name=name,
                description=_origin(entity)
                + "Non descrive le tabelle del database, che non sono visibili.",
                status="inferred",
                evidence=entity.evidence,
                attributes=EntityAttributes(resource=name, attributes=attributes),
            )
        )
        for endpoint, (writes, evidence) in sorted(entity.endpoints.items()):
            relations.append(
                RelationDraft(
                    type="ENDPOINT_WRITES_ENTITY" if writes else "ENDPOINT_READS_ENTITY",
                    source=("api_endpoint", endpoint),
                    target=("entity", f"entity:{name}"),
                    status="inferred",
                    evidence=evidence,
                )
            )
        relations += _references(name, entity, entities)
    return AnalysisResult(findings=findings, relations=relations)


def _references(
    name: str, entity: EntityEvidence, entities: dict[str, EntityEvidence]
) -> list[RelationDraft]:
    found = []
    for field_name, reference in entity.references.items():
        target = reference.target
        if target not in entities:
            continue
        if reference.many and reference.inverse in entities[target].references:
            continue  # lo stesso legame è già descritto dal campo di ritorno
        others = [other for _, other in reference.pairs]
        shared = len(others) != len(set(others))
        rows = [row for row, _ in reference.pairs]
        several = len(rows) != len(set(rows))
        if reference.evidence:
            reason = f"Nelle pagine il campo {field_name} porta alla scheda di {target}"
            if reference.many:
                reason = f"La scheda di {name} elenca record di {target}"
        elif reference.declared:
            reason = f"L'applicazione dichiara che il campo {field_name} rimanda a {target}"
        elif field_name in entity.schema.get("properties", {}) and not _REFERENCE.match(field_name):
            reason = f"Il campo {field_name} contiene record di {target}"
        else:
            reason = f"Il campo {field_name} ha il nome di un riferimento a {target}"
        reason += (
            f"; più {name} hanno lo stesso valore."
            if shared
            else "; non sono stati visti valori condivisi."
        )
        found.append(
            RelationDraft(
                type="ENTITY_RELATES_TO_ENTITY",
                source=("entity", f"entity:{name}"),
                target=("entity", f"entity:{target}"),
                status="inferred",
                evidence=reference.evidence or entity.evidence,
                attributes={
                    "field": field_name,
                    "source_cardinality": "many" if shared else "unknown",
                    "source_cardinality_status": "observed" if shared else "unknown",
                    "target_cardinality": "many" if reference.many else "one",
                    "target_cardinality_status": "observed" if several else "inferred",
                    "declared": reference.declared,
                    "reason": reason,
                },
            )
        )
    return found
