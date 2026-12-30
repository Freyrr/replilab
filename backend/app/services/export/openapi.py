from typing import Any

from app.core.i18n import tr
from app.services.crawler.urls import split_origin
from app.services.export.model import Model


def _parameters(template: str, query: list[str]) -> tuple[str, list[dict[str, Any]]]:
    path, parameters, count = "", [], template.count("{id}")
    for index, part in enumerate(template.split("{id}")):
        path += part
        if index < count:
            name = "id" if count == 1 else f"id{index + 1}"
            path += f"{{{name}}}"
            parameters.append(
                {"name": name, "in": "path", "required": True, "schema": {"type": "string"}}
            )
    parameters += [
        {"name": name, "in": "query", "required": False, "schema": {"type": "string"}}
        for name in query
    ]
    return path, parameters


def build_openapi(model: Model, title: str, origin: str) -> dict[str, Any]:
    """Contratto preliminare: contiene solo ciò che è stato osservato."""
    paths: dict[str, dict[str, Any]] = {}
    for finding, endpoint in model.endpoints():
        server, template = split_origin(endpoint.template)
        path, parameters = _parameters(template, endpoint.query)
        operation: dict[str, Any] = {
            "summary": finding.name,
            "description": finding.description,
            "responses": {
                status: {"description": tr(f"Osservata (HTTP {status})")}
                | ({"content": {"application/json": {"schema": schema}}} if schema else {})
                for status, schema in endpoint.responses.items()
            },
            "x-verification": {
                "status": finding.status,
                "observations": endpoint.observations,
                "credentials_sent": endpoint.credentials_sent,
                "evidence": [str(item) for item in finding.evidence],
            },
        }
        if parameters:
            operation["parameters"] = parameters
        if endpoint.request_schema:
            operation["requestBody"] = {
                "content": {
                    kind: {"schema": endpoint.request_schema}
                    for kind in endpoint.request_content_types or ["application/json"]
                }
            }
        if server:
            operation["servers"] = [{"url": server}]
        method = endpoint.method.lower()
        if existing := paths.setdefault(path, {}).get(method):
            # OpenAPI non distingue lo stesso percorso su due server: non si perde il secondo.
            existing.setdefault("x-other-servers", []).append(operation)
            continue
        paths[path][method] = operation
    return {
        "openapi": "3.1.0",
        "info": {
            "title": tr(f"{title}: API osservate"),
            "version": "0.0.0-observed",
            "description": tr(
                "Contratto preliminare ricavato da osservazioni, non da documentazione. "
                "Endpoint, campi ed errori non osservati non compaiono."
            ),
        },
        "servers": [{"url": origin}],
        "paths": paths,
    }
