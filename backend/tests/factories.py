"""Osservazioni sintetiche per provare l'analisi senza browser né database."""

from typing import Any
from uuid import uuid4

from app.core.json_schema import infer_schema
from app.domain.analysis.snapshot import Snapshot
from app.persistence.models import ApiObservation, DiscoveryRun, Evidence, Page, UserAction
from app.services.crawler.urls import path_template

ORIGIN = "https://shop.test"
LIMITS = {"max_pages": 50}


class World:
    def __init__(self, role: str = "admin", authenticated: bool = True) -> None:
        self.run = DiscoveryRun(
            id=uuid4(),
            project_id=uuid4(),
            target_origin=ORIGIN,
            target_purpose="source",
            role_label=role,
            limits=LIMITS,
            gaps=[],
            versions={},
        )
        self.authenticated = authenticated
        self.pages: list[Page] = []
        self.actions: list[UserAction] = []
        self.observations: list[ApiObservation] = []

    def page(self, path: str, heading: str = "", **values: Any) -> Page:
        components = {"forms": [], "buttons": [], "links": []} | values.pop("components", {})
        page = Page(
            id=uuid4(),
            run_id=self.run.id,
            project_id=self.run.project_id,
            url=ORIGIN + path,
            template=path_template(ORIGIN + path),
            title=heading,
            heading=heading,
            components=components,
            **{
                "status_code": 200,
                "depth": 0,
                "authenticated": self.authenticated,
                "login_required": False,
                "facts": {},
                "style": {},
            }
            | values,
        )
        page.evidence = [
            Evidence(id=uuid4(), evidence_type="screenshot", artifact_uri=f"{path}.png")
        ]
        self.pages.append(page)
        return page

    def observe(self, method: str, path: str, status: int, body: Any, **values: Any) -> None:
        self.observations.append(
            ApiObservation(
                id=uuid4(),
                run_id=self.run.id,
                evidence_id=uuid4(),
                method=method,
                path=path,
                template=path_template(ORIGIN + path),
                query=values.pop("query", {}),
                status_code=status,
                content_type="application/json",
                request_content_type=values.pop("request_content_type", ""),
                authenticated=self.authenticated,
                response_schema=None if body is None else infer_schema(body),
                response_sample=body,
                **values,
            )
        )

    def action(self, page: Page, form: dict[str, Any], **values: Any) -> UserAction:
        submit = form["submits"][0]
        action = UserAction(
            id=uuid4(),
            run_id=self.run.id,
            page_id=page.id,
            key=f"{form['method']} {path_template(form['action'])} {submit['value']}",
            kind="submit",
            label=submit["label"],
            page_url=page.url,
            method=form["method"],
            endpoint=path_template(form["action"]),
            fields=form["fields"],
            submit={"name": submit["name"], "value": submit["value"]},
            **{"status": "candidate", "result": {}} | values,
        )
        self.actions.append(action)
        return action

    def snapshot(self) -> Snapshot:
        return Snapshot([self.run], self.pages, self.actions, self.observations)


def form(action: str, label: str, name: str = "", value: str = "", **field: Any) -> dict[str, Any]:
    base = {
        "name": "description",
        "type": "text",
        "label": "Descrizione",
        "required": False,
        "max_length": None,
        "min": None,
        "max": None,
        "pattern": None,
        "options": [],
    }
    return {
        "selector": "form",
        "method": "POST",
        "action": ORIGIN + action,
        "fields": [base | field] if field else [],
        "submits": [{"selector": "button", "label": label, "name": name, "value": value}],
    }


def shop() -> World:
    """Un negozio con ordini, clienti, stati e un'azione eseguita."""
    world = World()
    orders = [
        {"id": 1, "customer_id": 1, "status": "confirmed"},
        {"id": 2, "customer_id": 1, "status": "draft"},
    ]
    world.observe("GET", "/api/orders", 200, orders)
    world.observe("GET", "/api/orders/2", 200, orders[1])
    world.observe("GET", "/api/customers", 200, {"items": [{"id": 1, "name": "Uno"}], "total": 1})
    world.observe("GET", "/api/orders/summary", 200, {"total": 2})
    confirm = form("/orders/2/status", "Conferma", "status", "confirmed")
    ship = form("/orders/1/status", "Spedisci", "status", "shipped")
    draft = world.page(
        "/orders/2", "Ordine 2", facts={"Stato": "draft"}, components={"forms": [confirm]}
    )
    ready = world.page(
        "/orders/1", "Ordine 1", facts={"Stato": "confirmed"}, components={"forms": [ship]}
    )
    world.action(
        draft,
        confirm,
        status="done",
        result={
            "facts_before": {"Stato": "draft"},
            "facts_after": {"Stato": "confirmed"},
            "template": "/orders/{id}",
            "status_code": 200,
            "evidence": [str(uuid4())],
        },
    )
    world.action(ready, ship)
    new = form("/orders", "Crea", required=True, max_length=200)
    world.action(world.page("/orders/new", "Nuovo ordine", components={"forms": [new]}), new)
    return world
