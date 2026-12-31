"""Osserva le chiamate dati della pagina e ne conserva solo struttura e campioni oscurati."""

import asyncio
import json
import re
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from playwright.async_api import Error, Request, Response
from pydantic import BaseModel, Field

from app.core.declared_models import DeclaredModel, declared_models
from app.core.json_schema import Schema, infer_schema
from app.core.logging import REDACTED
from app.core.redaction import redact_json
from app.services.crawler.policy import READ_ONLY_METHODS, CrawlPolicy, format_origin, parse_origin

_MAX_BODY = 1_000_000
_INTERFACE = re.compile(r"(?i)(text|application)/(x-)?(javascript|ecmascript|css)$|image/|font/")


class Observation(BaseModel):
    method: str
    origin: str
    path: str
    query: dict[str, Any]
    status_code: int
    content_type: str
    request_content_type: str = ""
    request_schema: Schema | None = None
    response_schema: Schema | None = None
    request_sample: Any = None
    response_sample: Any = None
    # Si legge dal corpo intero: il campione tiene solo i primi campi.
    declared_models: list[DeclaredModel] = Field(default_factory=list)
    authenticated: bool = False
    declared_read: bool = False


def _request_body(request: Request) -> Any:
    data = request.post_data
    if not data or len(data) > _MAX_BODY:
        return None
    if "json" in request.headers.get("content-type", ""):
        try:
            return json.loads(data)
        except ValueError:
            return None
    if "form-urlencoded" in request.headers.get("content-type", ""):
        return dict(parse_qsl(data, keep_blank_values=True))
    return None


class NetworkRecorder:
    def __init__(self, policy: CrawlPolicy) -> None:
        self._policy = policy
        self._pending: list[asyncio.Task[Observation | None]] = []
        self.sensitive = False

    def on_response(self, response: Response) -> None:
        self._pending.append(asyncio.ensure_future(self._observe(response, self.sensitive)))

    async def _observe(self, response: Response, sensitive: bool) -> Observation | None:
        request = response.request
        if not self._policy.allows_resource("GET", request.url):
            return None
        if self._policy.is_login_site(request.url):
            return None  # del sito di accesso non si conserva nulla
        content_type = response.headers.get("content-type", "").split(";")[0].strip()
        is_json = content_type.endswith("json")
        is_write = request.method not in READ_ONLY_METHODS
        if not (is_json or is_write or request.resource_type in {"xhr", "fetch"}):
            return None
        if not is_write and _INTERFACE.match(content_type):
            return None  # parti dell'interfaccia caricate da uno script, non dati
        sent, received = _request_body(request), None
        if is_json:
            try:
                body = await response.body()
                received = json.loads(body) if len(body) <= _MAX_BODY else None
            except (Error, ValueError):
                received = None
        parts = urlsplit(request.url)
        query = redact_json(dict(parse_qsl(parts.query, keep_blank_values=True)))
        if sensitive:  # qui può passare il codice rilasciato dal sito di accesso
            query = dict.fromkeys(query, REDACTED)
        headers = request.headers
        try:
            headers = await request.all_headers()
        except Error:
            pass
        return Observation(
            method=request.method,
            origin=format_origin(parse_origin(request.url)),
            path=parts.path or "/",
            query=query,
            status_code=response.status,
            content_type=content_type,
            request_content_type=request.headers.get("content-type", "").split(";")[0].strip(),
            request_schema=None if sent is None else infer_schema(sent),
            response_schema=None if received is None else infer_schema(received),
            request_sample=None if sensitive else redact_json(sent),
            response_sample=None if sensitive else redact_json(received),
            declared_models=[] if sensitive else declared_models(received),
            authenticated="cookie" in headers or "authorization" in headers,
            declared_read=self._policy.is_declared_read(request.method, request.url),
        )

    async def collect(self) -> list[Observation]:
        done = await asyncio.gather(*self._pending, return_exceptions=True)
        self._pending.clear()
        return [item for item in done if isinstance(item, Observation)]
