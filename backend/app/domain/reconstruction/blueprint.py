"""Costruisce e valida il Reconstruction Blueprint, leggibile senza la piattaforma."""

import hashlib
import io
import json
import zipfile
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import yaml

from app.core.i18n import localize, tr, tr_lines
from app.domain.analysis.coverage import coverage
from app.domain.analysis.snapshot import Snapshot
from app.domain.reconstruction import planning
from app.persistence.models import CrawlItem, Evidence, Project
from app.schemas.findings import FindingRead, RelationRead
from app.services.export.diagrams import bpmn_process, er_diagram, identifier, state_diagram
from app.services.export.model import Model
from app.services.export.ontology import Ontology
from app.services.export.openapi import build_openapi

SCHEMA_VERSION = "1.0"
REQUIRED = (
    "README.md",
    "discovery/sitemap.json",
    "discovery/pages.json",
    "discovery/coverage.json",
    "evidence/evidence-index.json",
    "visual/design-tokens.json",
    "visual/components.json",
    "functional/features.json",
    "functional/business-rules.json",
    "functional/permissions.json",
    "data-model/entities.json",
    "data-model/relationships.json",
    "data-model/er-diagram.mmd",
    "data-model/proposed-schema.sql",
    "api/openapi.yaml",
    "api/endpoint-observations.json",
    "ontology/domain.ttl",
    "ontology/application.ttl",
    "ontology/shapes.ttl",
    "ontology/graph.jsonld",
    "specifications/requirements.md",
    "specifications/architecture.md",
    "specifications/acceptance-criteria.md",
    "reconstruction/implementation-plan.md",
    "reconstruction/tasks.json",
    "reconstruction/coding-agent-context.md",
)
_FOLDERS = {
    "screenshot": "evidence/screenshots",
    "dom_snapshot": "evidence/dom",
    "accessibility_snapshot": "evidence/accessibility",
    "http_response": "evidence/http",
    "user_interaction": "evidence/interactions",
}

# Dove i requisiti, i task e i casi di test contengono testo da leggere.
_TEXTS = frozenset({"title", "given", "when", "then", "acceptance"})


class Blueprint:
    def __init__(
        self,
        project: Project,
        number: int,
        snapshot: Snapshot,
        items: list[CrawlItem],
        model: Model,
        evidence: Sequence[Evidence],
        read_artifact: Callable[[str], bytes],
    ) -> None:
        self._project, self._number, self._snapshot = project, number, snapshot
        self._items, self._model, self._evidence = items, model, evidence
        self._read = read_artifact
        self._generated = datetime.now(UTC).isoformat()
        self.files: dict[str, bytes] = {}
        self.problems: list[str] = []
        self._build()
        self._validate()

    @property
    def _header(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "project": {"id": str(self._project.id), "name": self._project.name},
            "blueprint_version": self._number,
            "discovery_runs": [str(run.id) for run in self._snapshot.runs],
            "generated_at": self._generated,
            "validation_status": "generated",
        }

    def _json(self, path: str, data: Any, evidence: Sequence[UUID] = ()) -> None:
        references = sorted({str(item) for item in evidence})
        content = {**self._header, "evidence": references, "data": data}
        self.files[path] = json.dumps(content, ensure_ascii=False, indent=2).encode()

    def _text(self, path: str, content: str, comment: str | None = None) -> None:
        """I file non JSON dichiarano la provenienza in un'intestazione."""
        lines = [
            f"{key}: {json.dumps(value, ensure_ascii=False)}" for key, value in self._header.items()
        ]
        lines.append("evidence: evidence/evidence-index.json")
        if comment is None:
            header = "---\n" + "\n".join(lines) + "\n---\n\n"
        else:
            header = "".join(f"{comment} {line}\n" for line in lines) + "\n"
        self.files[path] = (header + content).encode()

    def _findings(self, path: str, kind: str) -> None:
        found = self._model.of(kind)
        self._json(
            path,
            [finding.model_dump(mode="json") for finding in found],
            [item for finding in found for item in finding.evidence],
        )

    def _build(self) -> None:
        self._discovery()
        self._visual()
        self._functional()
        self._data()
        self._api()
        self._ontology()
        self._specifications()
        self._readme()

    def _discovery(self) -> None:
        pages = self._snapshot.pages
        shots = [e.id for page in pages for e in page.evidence]
        self._json(
            "discovery/sitemap.json",
            [
                {
                    "url": item.url,
                    "depth": item.depth,
                    "status": item.status,
                    "detail": item.detail and tr(item.detail),
                }
                for item in self._items
            ],
        )
        self._json(
            "discovery/pages.json",
            [
                {
                    "id": str(page.id),
                    "run_id": str(page.run_id),
                    "role": tr(self._snapshot.page_role(page)),
                    "url": page.url,
                    "template": page.template,
                    "title": page.title,
                    "heading": page.heading,
                    "status_code": page.status_code,
                    "login_required": page.login_required,
                    "facts": page.facts,
                    "evidence": [str(item.id) for item in page.evidence],
                }
                for page in pages
            ],
            shots,
        )
        self._json("discovery/coverage.json", coverage(self._snapshot, self._items, self._model))
        index = []
        for item in self._evidence:
            extension = item.artifact_uri.rsplit(".", 1)[-1]
            path = f"{_FOLDERS[item.evidence_type]}/{item.id}.{extension}"
            try:
                content = self._read(item.artifact_uri)
            except FileNotFoundError:
                self.problems.append(f"Manca il file dell'evidenza {item.id}")
                continue
            if hashlib.sha256(content).hexdigest() != item.content_hash:
                self.problems.append(f"L'evidenza {item.id} è stata alterata")
            self.files[path] = content
            index.append(
                {
                    "id": str(item.id),
                    "type": item.evidence_type,
                    "file": path,
                    "sha256": item.content_hash,
                    "source_url": item.source_url,
                    "observed_at": item.observed_at.isoformat(),
                    "run_id": str(item.run_id),
                    "excerpt": item.excerpt,
                    "capture_method": item.capture_method,
                    "sensitivity_level": item.sensitivity_level,
                }
            )
        self._json("evidence/evidence-index.json", index)

    def _visual(self) -> None:
        tokens: dict[str, Counter[str]] = defaultdict(Counter)
        for page in self._snapshot.usable_pages:
            for name, value in page.style.items():
                tokens[name][value] += 1
        self._json(
            "visual/design-tokens.json",
            {
                name: [{"value": value, "pages": count} for value, count in values.most_common(5)]
                for name, values in sorted(tokens.items())
            },
        )
        components: dict[str, Any] = {}
        for page in self._snapshot.usable_pages:
            components.setdefault(
                page.template,
                {
                    "heading": page.heading,
                    "evidence": [
                        str(e.id) for e in page.evidence if e.evidence_type == "screenshot"
                    ],
                    **page.components,
                },
            )
        self._json("visual/components.json", components)
        self._json(
            "visual/assets-manifest.json",
            {
                "included": [],
                "note": tr("Immagini, font e marchi dell'originale non vengono copiati."),
            },
        )

    def _functional(self) -> None:
        self._findings("functional/features.json", "feature")
        self._findings("functional/business-rules.json", "business_rule")
        self._findings("functional/permissions.json", "permission")
        self._findings("functional/roles.json", "role")
        for number, finding in enumerate(self._model.of("use_case"), 1):
            self._json(
                f"functional/use-cases/UC{number:03}.json",
                finding.model_dump(mode="json"),
                finding.evidence,
            )

    def _data(self) -> None:
        self._findings("data-model/entities.json", "entity")
        relations = self._model.relations
        self._json(
            "data-model/relationships.json",
            [relation.model_dump(mode="json") for relation in relations],
            [item for relation in relations for item in relation.evidence],
        )
        self._text("data-model/er-diagram.mmd", er_diagram(self._model), "%%")
        self._text(
            "data-model/proposed-schema.sql", tr_lines(planning.proposed_schema(self._model)), "--"
        )
        for finding, workflow in self._model.workflows():
            name = identifier(workflow.resource)
            self._json(
                f"workflows/state-machines/{name}.json",
                finding.model_dump(mode="json"),
                finding.evidence,
            )
            self._text(f"workflows/state-machines/{name}.mmd", state_diagram(workflow), "%%")
            self.files[f"workflows/workflows/{name}.bpmn"] = bpmn_process(
                finding.name, workflow
            ).encode()

    def _api(self) -> None:
        origin = self._snapshot.runs[0].target_origin
        document = build_openapi(self._model, self._project.name, origin)
        document["info"]["x-blueprint"] = self._header
        self.files["api/openapi.yaml"] = yaml.safe_dump(
            document, allow_unicode=True, sort_keys=False
        ).encode()
        self._json(
            "api/endpoint-observations.json",
            [
                {
                    "id": str(item.id),
                    "method": item.method,
                    "path": item.path,
                    "template": item.template,
                    "query": item.query,
                    "status_code": item.status_code,
                    "request_sample": item.request_sample,
                    "response_sample": item.response_sample,
                    "evidence": str(item.evidence_id),
                }
                for item in self._snapshot.observations
            ],
            [item.evidence_id for item in self._snapshot.observations],
        )

    def _ontology(self) -> None:
        ontology = Ontology(self._project.id, self._model)
        for name, graph in (
            ("domain", ontology.domain),
            ("application", ontology.application),
            ("shapes", ontology.shapes),
        ):
            self._text(f"ontology/{name}.ttl", graph.serialize(format="turtle"), "#")
        self.files["ontology/graph.jsonld"] = (
            (ontology.domain + ontology.application).serialize(format="json-ld").encode()
        )
        if report := ontology.violations():
            self.problems.append(f"Vincoli SHACL non rispettati: {report[:500]}")

    def _specifications(self) -> None:
        cases = localize(planning.test_cases(self._model), _TEXTS)
        tasks = localize(planning.tasks(self._model), _TEXTS)
        self._text("specifications/requirements.md", tr_lines(planning.requirements(self._model)))
        self._text("specifications/architecture.md", tr_lines(planning.architecture(self._model)))
        self._text(
            "specifications/acceptance-criteria.md", tr_lines(planning.acceptance_criteria(cases))
        )
        self._text(
            "reconstruction/implementation-plan.md", tr_lines(planning.implementation_plan(tasks))
        )
        self._json("reconstruction/tasks.json", tasks)
        self._text("reconstruction/coding-agent-context.md", tr_lines(planning.CODING_CONTEXT))
        for case in cases:
            self._json(f"validation/test-cases/{case['id']}.json", case)

    def _readme(self) -> None:
        self._text(
            "README.md",
            tr_lines(f"""# Reconstruction Blueprint: {self._project.name}

Descrive il comportamento **osservabile** dell'applicazione. Codice server, database e logiche non
esposte non sono visibili e non sono descritti.

## Livelli di verifica

- `observed`: visto direttamente
- `inferred`: dedotto dalle osservazioni
- `hypothesis`: supposizione senza prove sufficienti
- `verified`: confermato da una persona

Gli elementi rifiutati in revisione non sono inclusi. Le lacune note sono in
`discovery/coverage.json`. L'elenco dei file con le impronte SHA-256 è in `manifest.json`.

Il pacchetto non contiene HAR né trace: al loro posto `evidence/http/` conserva le singole
osservazioni, con i dati sensibili oscurati.

Per iniziare la ricostruzione: `reconstruction/coding-agent-context.md`.
"""),
        )

    def _validate(self) -> None:
        self.problems += [f"File mancante: {path}" for path in REQUIRED if path not in self.files]
        known = {str(item.id) for item in self._evidence}
        owners: list[FindingRead | RelationRead] = [*self._model.findings, *self._model.relations]
        for owner in owners:
            if missing := {str(item) for item in owner.evidence} - known:
                self.problems.append(f"{owner.id} cita {len(missing)} evidenze inesistenti")
            if not owner.evidence and owner.status in ("observed", "inferred"):
                self.problems.append(f"{owner.id} non ha evidenze e non è un'ipotesi")
        if not self._model.findings:
            self.problems.append("Il modello è vuoto")

    @property
    def summary(self) -> dict[str, Any]:
        return {
            "files": len(self.files),
            "evidence": len(self._evidence),
            "findings": dict(Counter(finding.kind for finding in self._model.findings)),
            "statuses": dict(Counter(finding.status for finding in self._model.findings)),
        }

    def archive(self) -> bytes:
        manifest = {
            **self._header,
            "validation_status": "invalid" if self.problems else "valid",
            "problems": [tr(problem) for problem in self.problems],
            "summary": self.summary,
            "software": dict(self._snapshot.runs[-1].versions),
            "files": {
                path: hashlib.sha256(content).hexdigest()
                for path, content in sorted(self.files.items())
            },
        }
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            root = "reconstruction-blueprint/"
            archive.writestr(
                root + "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2)
            )
            for path, content in sorted(self.files.items()):
                archive.writestr(root + path, content)
        return buffer.getvalue()
