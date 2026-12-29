"""Confronta due discovery: applicazione sorgente e sua ricostruzione."""

import io
from collections.abc import Callable
from typing import Any
from uuid import UUID

from PIL import Image, ImageChops, ImageStat
from pydantic import BaseModel

from app.domain.analysis.lists import NAMES, page_controls
from app.domain.analysis.snapshot import Snapshot
from app.domain.analysis.workflow import analyze_workflows
from app.persistence.models import ApiObservation, Page
from app.schemas.findings import WorkflowAttributes
from app.services.crawler.urls import path_template, split_origin

VISUAL_THRESHOLD = 0.95


class Check(BaseModel):
    category: str
    subject: str
    passed: bool
    severity: str
    expected: str
    actual: str
    evidence: list[UUID] = []


class ComparisonResult(BaseModel):
    metrics: dict[str, Any]
    warnings: list[str]
    checks: list[Check]


def visual_similarity(left: bytes, right: bytes) -> float:
    """1 = identiche. Media delle differenze di colore, su immagini di pari larghezza."""
    images = []
    for content in (left, right):
        image = Image.open(io.BytesIO(content)).convert("RGB")
        height = min(2000, max(1, round(image.height * 320 / image.width)))
        images.append(image.resize((320, height)))
    common, tallest = (choose(image.height for image in images) for choose in (min, max))
    left_part, right_part = (image.crop((0, 0, 320, common)) for image in images)
    mean = ImageStat.Stat(ImageChops.difference(left_part, right_part)).mean
    # Le parti presenti in una sola immagine contano come del tutto diverse.
    return round((1 - sum(mean) / (3 * 255)) * common / tallest, 4)


def _forms(page: Page) -> dict[str, dict[str, Any]]:
    return {
        f"{form['method']} {path_template(form['action'])}": form
        for form in page.components.get("forms", [])
    }


def _constraints(form: dict[str, Any]) -> dict[str, str]:
    names = (
        "type",
        "required",
        "max_length",
        "min",
        "max",
        "pattern",
        "step",
        "multiple",
        "accept",
    )
    return {
        field["name"]: ", ".join(f"{name}={field[name]}" for name in names if field.get(name))
        for field in form["fields"]
    }


def _tables(page: Page) -> list[dict[str, bool]]:
    return [
        {column["label"]: column["sortable"] for column in table["columns"]}
        for table in page.components.get("tables", [])
    ]


def _column(sortable: bool | None) -> str:
    return "assente" if sortable is None else "ordinabile" if sortable else "non ordinabile"


def _screenshot(page: Page) -> tuple[UUID, str] | None:
    return next(
        (
            (item.id, item.artifact_uri)
            for item in page.evidence
            if item.evidence_type == "screenshot" and item.action_id is None
        ),
        None,
    )


class Comparator:
    def __init__(
        self, source: Snapshot, rebuilt: Snapshot, read_artifact: Callable[[str], bytes]
    ) -> None:
        self._source, self._rebuilt, self._read = source, rebuilt, read_artifact
        self._checks: list[Check] = []
        self._similarities: list[float] = []
        # Azioni presenti nella ricostruzione ma mai eseguite: non sono differenze.
        # L'origine non conta: la ricostruzione può avere le API su un altro indirizzo.
        executed = {(i.method, split_origin(i.template)[1]) for i in rebuilt.observations}
        self._not_executed = {
            (a.method, split_origin(a.endpoint)[1]) for a in rebuilt.actions if a.kind == "submit"
        } - executed
        self._unverified: list[str] = []

    def _check(
        self,
        category: str,
        subject: str,
        expected: object,
        actual: object,
        severity: str,
        evidence: list[UUID] | None = None,
        passed: bool | None = None,
    ) -> bool:
        ok = expected == actual if passed is None else passed
        self._checks.append(
            Check(
                category=category,
                subject=subject,
                passed=ok,
                severity=severity,
                expected=str(expected),
                actual=str(actual),
                evidence=evidence or [],
            )
        )
        return ok

    def run(self) -> ComparisonResult:
        self._compare_pages()
        self._compare_api()
        self._compare_workflows()
        by_category: dict[str, dict[str, Any]] = {}
        for check in self._checks:
            entry = by_category.setdefault(check.category, {"passed": 0, "total": 0})
            entry["total"] += 1
            entry["passed"] += check.passed
        for entry in by_category.values():
            entry["ratio"] = round(entry["passed"] / entry["total"], 3)
        return ComparisonResult(
            metrics={
                "functional_pass_rate": by_category,
                "visual_similarity": {
                    "average": round(sum(self._similarities) / len(self._similarities), 4)
                    if self._similarities
                    else None,
                    "minimum": min(self._similarities, default=None),
                    "pages": len(self._similarities),
                    "note": "Indicatore automatico: serve anche una revisione umana.",
                },
            },
            warnings=self._warnings(),
            checks=self._checks,
        )

    def _warnings(self) -> list[str]:
        source, rebuilt = self._source.runs[0], self._rebuilt.runs[0]
        warnings = []
        if source.role_label != rebuilt.role_label:
            warnings.append(
                f"Ruoli diversi: «{source.role_label or 'nessuno'}» e "
                f"«{rebuilt.role_label or 'nessuno'}»"
            )
        if self._source.is_authenticated(source.id) != self._rebuilt.is_authenticated(rebuilt.id):
            warnings.append("Solo una delle due discovery ha effettuato l'accesso")
        warnings += self._unverified
        warnings += [f"Sorgente: {gap}" for gap in source.gaps]
        warnings += [f"Ricostruzione: {gap}" for gap in rebuilt.gaps]
        return warnings

    def _compare_pages(self) -> None:
        rebuilt: dict[str, Page] = {}
        # La stessa pagina può esserci due volte: si confronta la versione dopo l'accesso.
        for page in sorted(self._rebuilt.pages, key=lambda page: not page.authenticated):
            rebuilt.setdefault(page.template, page)
        by_path = {
            self._path(page): page
            for page in sorted(self._rebuilt.pages, key=lambda page: page.authenticated)
        }
        seen = set()
        for page in sorted(self._source.pages, key=lambda page: not page.authenticated):
            if page.template in seen:
                continue
            seen.add(page.template)
            shot = _screenshot(page)
            evidence = [shot[0]] if shot else []
            other = by_path.get(self._path(page)) or rebuilt.get(page.template)
            if other is None:
                self._check("page", page.template, "presente", "assente", "high", evidence)
                continue
            other_shot = _screenshot(other)
            evidence += [other_shot[0]] if other_shot else []
            self._check(
                "page", page.template, page.status_code, other.status_code, "high", evidence
            )
            self._check(
                "access", page.template, page.login_required, other.login_required, "high", evidence
            )
            self._compare_components(page, other, evidence)
            if shot and other_shot and self._path(page) == self._path(other):
                self._check(
                    "content", page.template, page.heading, other.heading, "medium", evidence
                )
                value = visual_similarity(self._read(shot[1]), self._read(other_shot[1]))
                self._similarities.append(value)
                self._check(
                    "visual",
                    page.template,
                    f"≥ {VISUAL_THRESHOLD}",
                    value,
                    "low",
                    evidence,
                    value >= VISUAL_THRESHOLD,
                )

    @staticmethod
    def _path(page: Page) -> str:
        return page.url.split("://", 1)[1].partition("/")[2]

    def _compare_components(self, page: Page, other: Page, evidence: list[UUID]) -> None:
        forms, found = _forms(page), _forms(other)
        for key, form in forms.items():
            subject = f"{page.template}: modulo {key}"
            if key not in found:
                self._check("form", subject, "presente", "assente", "high", evidence)
                continue
            fields, others = _constraints(form), _constraints(found[key])
            for name, rules in fields.items():
                self._check(
                    "form",
                    f"{subject}, campo {name}",
                    rules or "senza vincoli",
                    others.get(name, "assente") or "senza vincoli",
                    "medium",
                    evidence,
                )
        tables, others_tables = _tables(page), _tables(other)
        for number, table in enumerate(tables):
            found_table = others_tables[number] if number < len(others_tables) else None
            for column, sortable in table.items():
                self._check(
                    "table",
                    f"{page.template}: tabella {number + 1}, colonna «{column}»",
                    _column(sortable),
                    "assente" if found_table is None else _column(found_table.get(column)),
                    "medium",
                    evidence,
                )
        offered = page_controls(other)
        for template, kind in page_controls(page):
            self._check(
                "list",
                f"{page.template}: {NAMES[kind].lower()} in {template}",
                "presente",
                "presente" if (template, kind) in offered else "assente",
                "medium",
                evidence,
            )
        # Gli elementi ripetuti, come le righe, contengono dati e non si confrontano.
        mine = {b["label"] for b in page.components.get("buttons", []) if not b.get("repeated")}
        theirs = {button["label"] for button in other.components.get("buttons", [])}
        for label in sorted(mine):
            self._check(
                "interaction",
                f"{page.template}: pulsante «{label}»",
                "presente",
                "presente" if label in theirs else "assente",
                "medium",
                evidence,
            )

    def _compare_api(self) -> None:
        def index(items: Any) -> dict[tuple[str, str, int], ApiObservation]:
            return {(i.method, split_origin(i.template)[1], i.status_code): i for i in items}

        rebuilt = index(self._rebuilt.observations)
        for key, item in index(self._source.observations).items():
            subject = f"{key[0]} {key[1]} ({key[2]})"
            other = rebuilt.get(key)
            if other is None and key[:2] in self._not_executed:
                self._unverified.append(
                    f"{subject} non verificato: l'azione non è stata eseguita nella ricostruzione"
                )
                continue
            evidence = [item.evidence_id, *([other.evidence_id] if other else [])]
            if (
                self._check(
                    "api",
                    subject,
                    "osservato",
                    "osservato" if other else "non osservato",
                    "high",
                    evidence,
                )
                and other
                and item.response_schema
            ):
                missing = _incompatible(item.response_schema, other.response_schema or {}, "")
                self._check(
                    "api",
                    f"{subject}: struttura",
                    "compatibile",
                    "; ".join(missing) or "compatibile",
                    "high",
                    evidence,
                )

    def _compare_workflows(self) -> None:
        def index(snapshot: Snapshot) -> dict[str, WorkflowAttributes]:
            return {
                f.attributes.resource: f.attributes
                for f in analyze_workflows(snapshot).findings
                if isinstance(f.attributes, WorkflowAttributes)
            }

        rebuilt = index(self._rebuilt)
        for name, workflow in index(self._source).items():
            other = rebuilt.get(name)
            pairs = {(t.source, t.target) for t in other.transitions} if other else set()
            for transition in workflow.transitions:
                present = (transition.source, transition.target) in pairs
                if not present and transition.source is None and self._not_executed:
                    self._unverified.append(
                        f"{name}: stato iniziale «{transition.target}» non verificato, "
                        "nessuna creazione eseguita nella ricostruzione"
                    )
                    continue
                self._check(
                    "workflow",
                    f"{name}: {transition.source} → {transition.target}",
                    "presente",
                    "presente" if present else "assente",
                    "high",
                )


def _incompatible(expected: dict[str, Any], actual: dict[str, Any], path: str) -> list[str]:
    def types(schema: dict[str, Any]) -> set[str]:
        kind = schema.get("type", [])
        return {kind} if isinstance(kind, str) else set(kind)

    where = path or "risposta"
    if types(expected) and not types(expected) & types(actual):
        return [f"{where}: atteso {sorted(types(expected))}, trovato {sorted(types(actual))}"]
    problems = []
    for name, schema in expected.get("properties", {}).items():
        found = actual.get("properties", {}).get(name)
        child = f"{path}.{name}" if path else name
        problems += [f"{child}: assente"] if found is None else _incompatible(schema, found, child)
    if expected.get("items") and actual.get("items"):
        problems += _incompatible(expected["items"], actual["items"], f"{path}[]")
    return problems
