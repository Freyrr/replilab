"""Entità e riferimenti dei gestionali: record annidati, modelli descritti, pagine del server."""

from typing import Any

import pytest

from app.core.declared_models import declared_models
from app.core.i18n import language, tr
from app.domain.analysis.semantic import analyze_semantic
from app.domain.analysis.workflow import analyze_workflows
from app.domain.reconstruction.planning import proposed_schema
from app.schemas.findings import AnalysisResult, EntityAttributes, RelationDraft
from app.services.export.diagrams import er_diagram
from tests.factories import World, form
from tests.test_analysis import model_of

# Descrizione dei campi come mappa, con il modello nella chiave.
MAP: dict[str, Any] = {
    "sale.order": {
        "fields": {
            "id": {"type": "integer", "string": "ID", "required": False},
            "partner_id": {
                "type": "many2one",
                "relation": "res.partner",
                "string": "Cliente",
                "required": True,
            },
            "order_line": {
                "type": "one2many",
                "relation": "sale.order.line",
                "relation_field": "order_id",
            },
            "tag_ids": {"type": "many2many", "relation": "crm.tag"},
            "state": {
                "type": "selection",
                "string": "Stato",
                "selection": [["draft", "Preventivo"], ["sale", "Ordine"]],
            },
            "note": {"type": "html", "string": "Note"},
        }
    },
    "sale.order.line": {
        "fields": {
            "id": {"type": "integer"},
            "order_id": {"type": "many2one", "relation": "sale.order"},
            "price": {"type": "monetary"},
        }
    },
}
# La stessa cosa come elenco, con le voci di impaginazione.
LIST: dict[str, Any] = {
    "docs": [
        {
            "doctype": "DocType",
            "name": "Sales Order",
            "fields": [
                {"fieldname": "customer", "fieldtype": "Link", "options": "Customer", "reqd": 1},
                {"fieldname": "section_1", "fieldtype": "Section Break"},
                {"fieldname": "status", "fieldtype": "Select", "options": "\nDraft\nClosed"},
                {"fieldname": "items", "fieldtype": "Table", "options": "Sales Order Item"},
                {"fieldname": "total", "fieldtype": "Currency", "label": "Totale"},
            ],
        }
    ]
}


def attributes(result: AnalysisResult, name: str) -> dict[str, Any]:
    finding = next(f for f in result.findings if f.key == f"entity:{name}")
    assert isinstance(finding.attributes, EntityAttributes)
    return {item.name: item for item in finding.attributes.attributes}


def links(result: AnalysisResult) -> dict[tuple[str, str], RelationDraft]:
    return {
        (r.source[1].partition(":")[2], r.attributes["field"]): r
        for r in result.relations
        if r.type == "ENTITY_RELATES_TO_ENTITY"
    }


def names(result: AnalysisResult) -> set[str]:
    return {f.name for f in result.findings}


def described(world: World, path: str, body: Any) -> None:
    models = [model.model_dump() for model in declared_models(body)]
    world.observe("POST", path, 200, body, declared_read=True, declared_models=models)


def rpc(result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": 1, "result": result}


def test_fields_are_read_from_a_map_or_a_list() -> None:
    order, line = declared_models(rpc({"views": {}, "models": MAP}))
    assert (order.name, line.name) == ("sale.order", "sale.order.line")
    fields = {f.name: f for f in order.fields}
    assert (fields["partner_id"].kind, fields["partner_id"].target) == ("one", "res.partner")
    assert (fields["partner_id"].label, fields["partner_id"].required) == ("Cliente", True)
    assert (fields["order_line"].kind, fields["order_line"].inverse) == ("many", "order_id")
    assert fields["state"].values == ["draft", "sale"]

    (document,) = declared_models(LIST)
    assert document.name == "Sales Order"
    assert [f.name for f in document.fields] == ["customer", "status", "items", "total"]
    assert document.fields[0].target == "Customer"
    assert document.fields[1].values == ["Draft", "Closed"]
    alone = {"name": "Portal User", "fields": [LIST["docs"][0]["fields"][0]]}
    assert [m.name for m in declared_models({"docs": [alone]})] == ["Portal User"]
    # Senza un contenitore il nome lo dice il percorso della chiamata.
    (unnamed,) = declared_models(rpc(MAP["sale.order"]["fields"]))
    assert unnamed.name == ""


@pytest.mark.parametrize(
    "body",
    [
        None,
        [],
        {"fields": "tutti"},
        {"fields": [{"name": "a", "type": "text"}]},  # troppo pochi per un modello
        {"fields": {"a": 1, "b": 2, "c": 3}},
        [{"id": 1, "type": "fattura"}, {"id": 2, "type": "nota"}, {"id": 3, "type": "ordine"}],
        {"fields": [{"name": n, "type": "sconosciuto"} for n in "abc"]},
    ],
)
def test_ordinary_answers_do_not_describe_models(body: Any) -> None:
    assert declared_models(body) == []


def test_descriptions_survive_the_limits_on_samples() -> None:
    fields = {f"campo_{n}": {"type": "char", "string": "anna@example.test"} for n in range(300)}
    (model,) = declared_models({"grande": {"fields": fields}})
    assert len(model.fields) == 300
    assert "anna@" not in model.model_dump_json()


def test_described_models_become_entities_without_any_record() -> None:
    world = World()
    described(world, "/rpc/sale.order/get_views", rpc({"models": MAP}))
    result = analyze_semantic(world.snapshot())
    assert names(result) == {"SaleOrder", "SaleOrderLine"}
    order = attributes(result, "SaleOrder")
    # Nessun record visto: non è un'osservazione.
    assert {item.status for item in order.values()} == {"inferred"}
    assert (order["partner_id"].references, order["partner_id"].many) == ("ResPartner", False)
    assert order["partner_id"].required
    assert order["state"].values == ["draft", "sale"]
    assert (order["note"].types, order["note"].label) == (["string"], "Note")
    # Il campo di ritorno basta: lo stesso legame non si ripete dai due lati.
    assert set(links(result)) == {("SaleOrderLine", "order_id")}
    assert links(result)[("SaleOrderLine", "order_id")].attributes["declared"] is True

    (workflow,) = analyze_workflows(world.snapshot()).findings
    states = {s["name"]: s["status"] for s in workflow.attributes.model_dump()["states"]}
    assert states == {"draft": "inferred", "sale": "inferred"}


def test_form_settings_are_not_entities() -> None:
    world = World()
    fields = [{"name": n, "type": "text"} for n in ("nome", "oggetto", "testo")]
    described(world, "/api/form", {"name": "contatti", "fields": fields})
    assert names(analyze_semantic(world.snapshot())) == set()


def test_records_inside_records_are_followed() -> None:
    world = World()
    described(world, "/rpc/sale.order/get_views", rpc({"models": MAP}))
    partner = {"id": 5, "display_name": "Azzurra"}
    orders = [
        {
            "id": n,
            "partner_id": partner,
            "state": "sale",
            "note": False,
            "tag_ids": [1, 2],
            "order_line": [{"id": n * 10, "price": 2.5, "product": {"id": 3, "name": "Asse"}}],
        }
        for n in (1, 2)
    ]
    answer = rpc({"length": 2, "records": orders})
    world.observe("POST", "/rpc/sale.order/search", 200, answer, declared_read=True)
    result = analyze_semantic(world.snapshot())
    # Il nome viene dalla dichiarazione, non da quello del campo.
    assert names(result) == {"SaleOrder", "SaleOrderLine", "ResPartner", "Product"}
    found = links(result)
    client = found[("SaleOrder", "partner_id")].attributes
    assert (client["source_cardinality"], client["target_cardinality"]) == ("many", "one")
    assert client["source_cardinality_status"] == "observed"
    assert ("SaleOrderLine", "product") in found
    order = attributes(result, "SaleOrder")
    assert order["state"].status == "observed"
    # `false` vuol dire vuoto, e un campo sempre presente non è per questo obbligatorio.
    assert order["note"].types == ["string", "null"]
    assert not order["note"].required
    assert "ENDPOINT_WRITES_ENTITY" not in {r.type for r in result.relations}


def test_pairs_and_named_records_are_references() -> None:
    world = World()
    leads = [
        {"id": 1, "stage_id": [4, "Nuovo"], "team_id": [2, "Vendite"], "coordinate": [9, "x"]},
        {"id": 2, "stage_id": [5, "Vinto"], "team_id": [2, "Vendite"], "coordinate": [8, "y"]},
    ]
    world.observe("GET", "/api/leads", 200, leads)
    world.observe("GET", "/api/teams", 200, [{"id": 2, "name": "Vendite"}])
    result = analyze_semantic(world.snapshot())
    relation = links(result)[("Lead", "team_id")]
    assert relation.attributes["source_cardinality"] == "many"
    assert names(result) == {"Lead", "Team"}
    (workflow,) = analyze_workflows(world.snapshot()).findings
    states = [s["name"] for s in workflow.attributes.model_dump()["states"]]
    assert states == ["Nuovo", "Vinto"]


def test_a_role_is_recognised_by_its_shape() -> None:
    world = World()
    user = {"id": 1, "login": "anna", "language": "it"}
    world.observe("GET", "/api/users", 200, [user | {"active": True}])
    world.observe("GET", "/api/repos", 200, [{"id": 7, "owner": user, "license": {"id": 2}}])
    result = analyze_semantic(world.snapshot())
    assert names(result) == {"User", "Repo", "License"}
    assert attributes(result, "Repo")["owner"].references == "User"
    # Il riassunto del record non rende facoltativi i campi della risposta completa.
    assert attributes(result, "User")["active"].required


def test_several_lists_in_one_answer() -> None:
    world = World()
    body = {
        "orders": [{"id": 1, "customer_id": 2}],
        "customers": [{"id": 2, "name": "Uno"}],
        "total": 1,
    }
    world.observe("GET", "/api/dashboard", 200, body)
    result = analyze_semantic(world.snapshot())
    assert names(result) == {"Order", "Customer"}
    assert set(links(result)) == {("Order", "customer_id")}


def test_hidden_values_do_not_look_shared() -> None:
    world = World()
    hidden = [{"id": n, "address_id": "[REDACTED]"} for n in (1, 2)]
    world.observe("GET", "/api/orders", 200, hidden)
    world.observe("GET", "/api/address", 200, [{"id": 9, "city": "Bari"}])
    relation = links(analyze_semantic(world.snapshot()))[("Order", "address_id")]
    assert relation.attributes["source_cardinality"] == "unknown"


def test_server_pages_reveal_fields_and_references() -> None:
    world = World()
    columns = [
        {"label": "Numero", "sortable": True, "link": "/invoices/{id}"},
        {"label": "Cliente", "sortable": False, "link": "/customers/{id}"},
        {"label": "Totale", "sortable": False, "link": ""},
        {"label": "Pagina", "sortable": False, "link": "/{id}"},  # non dice di che cosa parla
    ]
    world.page("/invoices", "Fatture", components={"tables": [{"columns": columns}]})
    lines = [{"label": "Pagamento", "link": "/payments/{id}"}, {"label": "Importo", "link": ""}]
    world.page(
        "/invoices/1",
        "Fattura 1",
        components={
            "details": [{"label": "Agente", "link": "/agents/{id}"}, {"label": "Note", "link": ""}],
            "tables": [{"caption": "Pagamenti", "columns": lines}],
        },
    )
    result = analyze_semantic(world.snapshot())
    assert names(result) == {"Invoice", "Customer", "Payment", "Agent"}
    invoice = attributes(result, "Invoice")
    assert {"id", "numero", "cliente", "totale", "agente", "note"} <= set(invoice)
    assert (invoice["totale"].status, invoice["totale"].label) == ("inferred", "Totale")
    found = links(result)
    assert {("Invoice", "cliente"), ("Invoice", "agente"), ("Invoice", "pagamenti")} == set(found)
    assert found[("Invoice", "pagamenti")].attributes["target_cardinality"] == "many"
    assert all(relation.evidence for relation in found.values())


def test_a_card_loaded_by_the_api_is_not_a_second_entity() -> None:
    world = World()
    world.page("/app/sales", "Vendite")
    card = world.page("/app/sales/7", "Ordine 7")
    records = [{"id": 7, "name": "S7"}]
    world.observe("GET", "/api/orders", 200, records, page_id=card.id)
    assert names(analyze_semantic(world.snapshot())) == {"Order"}
    # Un altro record non dice di che cosa parla la pagina.
    records[0]["id"] = 8
    assert names(analyze_semantic(world.snapshot())) == {"Order", "Sale"}


def test_cards_opened_by_a_parameter() -> None:
    world = World()
    columns = [
        {"label": "Rif.", "link": "/orders/card.php?id={id}"},
        {"label": "Cliente", "link": "/company/card.php?socid={id}"},
    ]
    world.page("/orders/list.php", "Ordini", components={"tables": [{"columns": columns}]})
    details = [{"label": "Consegna", "link": ""}]
    world.page("/orders/card.php?id=3", "Ordine 3", components={"details": details})
    world.page("/orders/card.php?action=create", "Nuovo ordine")
    result = analyze_semantic(world.snapshot())
    assert names(result) == {"Order", "Company"}
    assert {"rif", "cliente", "consegna"} <= set(attributes(result, "Order"))
    assert set(links(result)) == {("Order", "cliente")}


def test_tabs_and_filters_are_not_the_record() -> None:
    world = World()
    world.page("/user/card.php?id=2", "Anna")
    world.page("/user/agenda.php?id=2", "Impegni di Anna")
    world.page("/user/note.php?id=2", components={"details": [{"label": "Nota", "link": ""}]})
    listing = form("/user/list.php", "Cerca", type="text")
    world.action(world.page("/user/list.php", components={"forms": [listing]}), listing)
    creation = form("/user/card.php", "Crea", type="text")
    creation["fields"].append(creation["fields"][0] | {"name": "campo-4"})
    listing["fields"][0]["name"] = "search_name"
    world.action(world.page("/user/card.php?action=create"), creation)
    result = analyze_semantic(world.snapshot())
    assert names(result) == {"User"}
    assert set(attributes(result, "User")) == {"id", "nota", "description"}


def test_records_that_name_their_own_type() -> None:
    world = World()
    described(world, "/api/method/getdoctype", LIST)
    row = {"doctype": "Sales Order Item", "name": "a1", "item_code": "ASSE", "qty": 2}
    order = {
        "doctype": "Sales Order",
        "name": "SO-0001",
        "customer": "Azzurra",
        "status": "Draft",
        "items": [row, row | {"name": "a2"}],
    }
    # Scheda di servizio dello stesso record: i suoi campi non sono dell'ordine.
    info = {"doctype": "Sales Order", "name": "SO-0001", "versions": []}
    page = world.page("/app/sales-order/SO-0001", "SO-0001")
    world.observe(
        "GET", "/api/method/getdoc", 200, {"docs": [order], "info": info}, page_id=page.id
    )
    # Elenco con le colonne separate dai valori: il tipo lo dice la richiesta.
    table = {"message": {"keys": ["name", "territory"], "values": [["Azzurra", "Italia"]]}}
    asked = {"doctype": "Customer"}
    world.observe("POST", "/api/method/get", 200, table, request_sample=asked, declared_read=True)
    result = analyze_semantic(world.snapshot())
    assert names(result) == {"SalesOrder", "SalesOrderItem", "Customer"}
    order_fields = attributes(result, "SalesOrder")
    assert order_fields["name"].identifier
    assert "versions" not in order_fields
    assert (order_fields["customer"].references, order_fields["total"].status) == (
        "Customer",
        "inferred",
    )
    found = links(result)
    assert found[("SalesOrder", "items")].attributes["target_cardinality"] == "many"
    assert found[("SalesOrder", "items")].attributes["target_cardinality_status"] == "observed"
    assert ("SalesOrder", "customer") in found
    assert set(attributes(result, "Customer")) == {"name", "territory"}
    (workflow,) = analyze_workflows(world.snapshot()).findings
    assert len(workflow.attributes.model_dump()["states"]) == 2


def test_a_name_alone_does_not_identify_a_record() -> None:
    world = World()
    world.observe("GET", "/api/themes", 200, [{"name": "scuro"}, {"name": "chiaro"}])
    table = {"keys": ["total"], "values": [[3]]}
    world.observe("GET", "/api/report", 200, table, query={"model": "vendite"})
    assert names(analyze_semantic(world.snapshot())) == set()


def test_a_form_field_can_be_a_reference() -> None:
    world = World()
    world.observe("GET", "/api/orders", 200, [{"id": 1, "total": 3}])
    world.observe("GET", "/api/customers", 200, [{"id": 2, "name": "Uno"}])
    new = form("/orders", "Crea", type="select", required=True)
    new["fields"][0]["name"] = "customer_id"
    world.action(world.page("/orders/new", "Nuovo", components={"forms": [new]}), new)
    assert ("Order", "customer_id") in links(analyze_semantic(world.snapshot()))


async def test_exports_of_a_large_model() -> None:
    world = World()
    extra = {f"extra_{n}": {"type": "char"} for n in range(60)}
    models = MAP | {"sale.order": {"fields": MAP["sale.order"]["fields"] | extra}}
    described(world, "/rpc/sale.order/get_views", rpc({"models": models}))
    partner = {"id": 5, "display_name": "Azzurra"}
    order = {"id": 1, "partner_id": partner, "watchers": [partner, partner | {"id": 6}]}
    answer = rpc({"records": [order]})
    world.observe("POST", "/rpc/sale.order/search", 200, answer, declared_read=True)
    model = await model_of(world.snapshot())

    diagram = er_diagram(model)
    assert "partner_id" in diagram and "extra_1" not in diagram
    schema = proposed_schema(model)
    assert '"extra_59" text' in schema
    # La colonna del riferimento ha il tipo della chiave; un elenco di record non è una colonna.
    assert '"partner_id" bigint NOT NULL' in schema
    assert 'FOREIGN KEY ("partner_id") REFERENCES "respartner"' in schema
    assert '  "order_line"' not in schema and '  "watchers"' not in schema
    assert '-- "saleorder"."watchers" -> ' in schema


def test_new_reasons_are_translated() -> None:
    world = World()
    described(world, "/rpc/sale.order/get_views", rpc({"models": MAP}))
    order = {"id": 1, "partner_id": {"id": 5}, "carrier": {"id": 1}}
    answer = rpc({"records": [order, order | {"id": 2}]})
    world.observe("POST", "/rpc/sale.order/search", 200, answer, declared_read=True)
    columns = [{"label": n, "link": f"/{n}s/{{id}}"} for n in ("bill", "shop")]
    world.page("/bills", "Conti", components={"tables": [{"columns": columns}]})
    world.page("/bills/1", components={"tables": [{"columns": columns[1:]}]})
    world.page("/shops/1", components={"tables": [{"columns": columns[:1]}]})
    result = analyze_semantic(world.snapshot())
    texts = [r.attributes["reason"] for r in result.relations if "reason" in r.attributes]
    texts += [f.description for f in result.findings]
    assert len({text.split(" ")[0] for text in texts}) >= 5
    token = language.set("en")
    try:
        assert [text for text in texts if tr(text) == text] == []
        note = '-- "saleorder"."watchers" -> "partner"'
        assert tr(f"{note} (dedotto)") == f"{note} (inferred)"
    finally:
        language.reset(token)
