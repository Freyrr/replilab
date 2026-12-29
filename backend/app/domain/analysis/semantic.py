"""Entità e relazioni ricavate dalle strutture dati osservate."""

import re
from collections import defaultdict
from typing import Any
from uuid import UUID

from app.core.json_schema import Schema, merge_schemas
from app.domain.analysis.api import endpoint_key
from app.domain.analysis.snapshot import Snapshot, entity_name, page_evidence, resource_of
from app.persistence.models import Page
from app.schemas.findings import (
    AnalysisResult,
    EntityAttribute,
    EntityAttributes,
    FindingDraft,
    RelationDraft,
)
from app.services.crawler.urls import split_origin

_REFERENCE = re.compile(r"^(.+?)(?:_id|Id|ID|_uuid)$")


def _types(schema: Schema) -> list[str]:
    kind = schema.get("type", [])
    return [kind] if isinstance(kind, str) else list(kind)


def is_identifier(name: str) -> bool:
    return name.lower() in ("id", "uuid", "_id")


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


def collect_entities(snapshot: Snapshot) -> dict[str, EntityEvidence]:
    entities: dict[str, EntityEvidence] = {}
    for item in snapshot.observations:
        if not 200 <= item.status_code < 300:
            continue
        rpc = _rpc_result(item.response_schema, item.response_sample)
        unwrapped, sample, named = (
            (*rpc, _rpc_resource(item.template))
            if rpc
            else _unwrap(item.response_schema, item.response_sample)
        )
        if rpc and not named:
            continue  # il percorso non dice di che cosa parla la chiamata
        record = _record(unwrapped, sample)
        if record is None:
            continue
        schema, samples, from_list = record
        properties = schema.get("properties", {})
        # Senza un identificativo è un riepilogo o un DTO, non un'entità.
        if not any(is_identifier(name) for name in properties):
            continue
        resource = named or entity_resource(item.template, from_list)
        if not resource:
            continue
        entity = entities.setdefault(entity_name(resource), EntityEvidence())
        entity.schema = merge_schemas(entity.schema, schema)
        entity.samples += samples
        entity.evidence.append(item.evidence_id)
        key = endpoint_key(item)
        for name in properties:
            entity.sources[name].add(key)
        changes = item.method not in ("GET", "HEAD") and not item.declared_read
        writes, ids = entity.endpoints.get(key, (changes, []))
        entity.endpoints[key] = (writes, [*ids, item.evidence_id])

    _add_referenced(snapshot, entities)
    _add_listed(snapshot, entities)
    for action in snapshot.actions:
        fields = [f for f in action.fields if f["type"] != "hidden"]
        if action.method != "POST" or not fields or "{id}" in action.endpoint:
            continue
        name = entity_name(resource_of(action.endpoint))
        if name not in entities:
            continue
        for field in fields:
            entities[name].form_fields[field["name"]] = (field["required"], action.endpoint)
        if page := snapshot.page(action.page_id):
            entities[name].evidence += page_evidence(page)
    return entities


def _add_referenced(snapshot: Snapshot, entities: dict[str, EntityEvidence]) -> None:
    """Un riferimento a un'entità senza API vale se ne esistono le pagine di dettaglio."""
    for entity in list(entities.values()):
        for field, schema in entity.schema.get("properties", {}).items():
            match = _REFERENCE.match(field)
            target = entity_name(match.group(1)) if match else ""
            if not target or target in entities:
                continue
            pages = [
                page
                for page in snapshot.usable_pages
                if "{id}" in page.template and entity_name(resource_of(page.template)) == target
            ]
            if pages:
                entities[target] = found = EntityEvidence()
                found.evidence = [item for page in pages[:5] for item in page_evidence(page)]
                # Stesso tipo del riferimento: le due colonne devono corrispondere.
                found.id_types = [kind for kind in _types(schema) if kind != "null"] or ["string"]
                found.pages = sorted({page.template for page in pages})


def _add_listed(snapshot: Snapshot, entities: dict[str, EntityEvidence]) -> None:
    """Pagine generate dal server: si deduce un'entità dall'elenco con un dettaglio, o da due
    dettagli diversi dello stesso tipo."""
    lists = {page.template for page in snapshot.usable_pages}
    details: dict[str, list[Page]] = defaultdict(list)
    for page in snapshot.usable_pages:
        last = page.template.rpartition("/")[2]
        if last == "{id}":
            details[page.template].append(page)
    for template, pages in details.items():
        name = entity_name(resource_of(template))
        known = template.rpartition("/")[0] in lists or len({page.url for page in pages}) > 1
        if name and known and name not in entities:
            entities[name] = found = EntityEvidence()
            found.evidence = [item for page in pages[:5] for item in page_evidence(page)]
            found.pages = sorted({page.template for page in pages})
            numeric = all(p.url.partition("?")[0].rpartition("/")[2].isdigit() for p in pages)
            found.id_types = ["integer" if numeric else "string"]


def analyze_semantic(snapshot: Snapshot) -> AnalysisResult:
    entities = collect_entities(snapshot)
    findings: list[FindingDraft] = []
    relations: list[RelationDraft] = []
    for name, entity in sorted(entities.items()):
        required = set(entity.schema.get("required", []))
        attributes = [
            EntityAttribute(
                name=field,
                types=_types(schema),
                required=field in required,
                identifier=is_identifier(field),
                status="observed",
                sources=sorted(entity.sources[field]),
            )
            for field, schema in entity.schema.get("properties", {}).items()
        ]
        if entity.pages:
            attributes.append(
                EntityAttribute(
                    name="id",
                    types=entity.id_types,
                    required=True,
                    identifier=True,
                    status="inferred",
                    sources=entity.pages,
                )
            )
        known = {attribute.name for attribute in attributes}
        attributes += [
            EntityAttribute(
                name=field,
                types=["string"],
                required=needed,
                identifier=False,
                status="inferred",
                sources=[f"form {endpoint}"],
            )
            for field, (needed, endpoint) in sorted(entity.form_fields.items())
            if field not in known
        ]
        findings.append(
            FindingDraft(
                key=f"entity:{name}",
                name=name,
                description=(
                    (
                        "Ricavata dalle pagine di dettaglio, senza API osservate. "
                        if entity.pages
                        else "Ricavata dalle risposte JSON osservate. "
                    )
                    + "Non descrive le tabelle del database, che non sono visibili."
                ),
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
    for field in entity.schema.get("properties", {}):
        match = _REFERENCE.match(field)
        target = entity_name(match.group(1)) if match else ""
        if target not in entities:
            continue
        pairs = {(str(r.get("id")), r[field]) for r in entity.samples if r.get(field) is not None}
        values = [value for _, value in pairs]
        shared = len(values) != len(set(values))
        found.append(
            RelationDraft(
                type="ENTITY_RELATES_TO_ENTITY",
                source=("entity", f"entity:{name}"),
                target=("entity", f"entity:{target}"),
                status="inferred",
                evidence=entity.evidence,
                attributes={
                    "field": field,
                    "source_cardinality": "many" if shared else "unknown",
                    "source_cardinality_status": "observed" if shared else "unknown",
                    "target_cardinality": "one",
                    "target_cardinality_status": "inferred",
                    "reason": f"Il campo {field} ha il nome di un riferimento a {target}"
                    + (
                        f"; più {name} hanno lo stesso valore."
                        if shared
                        else "; non sono stati visti valori condivisi."
                    ),
                },
            )
        )
    return found
