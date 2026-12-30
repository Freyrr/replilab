"""Scheda ed elenco di un gestionale generato dal server: campi e riferimenti dalle pagine."""

import pytest

from tests import test_server_rendered as site
from tests.lab import Lab
from tests.spa import ORIGIN

requested = site.requested

ROW = "<tr><td><a href='/invoices/{0}'>F{0}</a></td><td><a href='/customers/7'>Ditta Riservata</a>"
LIST = (
    "<h1>Fatture</h1><main><table><tr><th>Numero</th><th>Cliente</th><th>Totale</th></tr>"
    + "".join(ROW.format(n) + f"</td><td>{n}0</td></tr>" for n in (1, 2))
    + "<tr><td colspan=3>Totale 30</td></tr></table></main>"
)
CARD = (
    "<main><h1>Fattura</h1><dl><dt>Agente</dt><dd><a href='/agents/3'>Bruno Riservato</a></dd></dl>"
    "<table><tr><td>Scadenza</td><td>domani</td></tr></table>"
    "<p>Banca: <a href='https://altrove.test/banks/1'>Una</a></p></main>"
)


@pytest.mark.browser
async def test_fields_and_references_come_from_the_pages(
    lab: Lab, requested: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    pages = {"/": "<a href='/invoices'>Fatture</a>", "/invoices": LIST, "/invoices/1": CARD}
    monkeypatch.setattr(site, "PAGES", {path: (site.HTML, body) for path, body in pages.items()})
    run_id = lab.start("Visitatore", lab.add_target(ORIGIN), max_pages=3)
    await lab.work()
    assert lab.run(run_id)["status"].startswith("completed")
    seen = {p["template"]: p["components"] for p in lab.get(f"/projects/{lab.project}/pages")}
    (table,) = seen["/invoices"]["tables"]
    assert [(c["label"], c["link"]) for c in table["columns"]] == [
        ("Numero", "/invoices/{id}"),
        ("Cliente", "/customers/{id}"),
        ("Totale", ""),
    ]
    details = {d["label"]: d["link"] for d in seen["/invoices/{id}"]["details"]}
    assert details == {"Agente": "/agents/{id}", "Scadenza": "", "Banca": ""}

    entities = {e["name"]: e for e in lab.get(f"/projects/{lab.project}/entities")}
    assert {"Invoice", "Customer", "Agent"} <= set(entities)
    # Si raccolgono etichette e collegamenti, non i nomi delle persone collegate.
    assert "Riservat" not in str([page["tables"] + page["details"] for page in seen.values()])
    assert "Riservat" not in str(entities)
    names = {a["name"]: a for a in entities["Invoice"]["attributes"]["attributes"]}
    assert names["cliente"]["references"] == "Customer"
    assert names["scadenza"]["label"] == "Scadenza"
