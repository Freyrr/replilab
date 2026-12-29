"""Righe che si aprono con un clic, comandi sul singolo record, passaggi e tipi di campo."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import suppress
from urllib.parse import parse_qs

import pytest

from tests.lab import Lab
from tests.spa import ORIGIN, PORT

ROWS = "".join(
    f"""<tr data-id="{n}"><td><input type="checkbox" aria-label="Scegli"></td>
    <td class="go">{name}</td><td class="go">{name.lower()}@example.test</td>
    <td><button type="button" class="del" aria-label="Elimina {name}">x</button>
    <button type="button" class="menu" aria-label="Azioni {name}">...</button></td></tr>"""
    for n, name in enumerate(["Rossi", "Verdi", "Bianchi", "Neri"], 1)
)
LIST = f"""<h1>Clienti</h1><style>.go {{ cursor: pointer }}</style>
<table><caption>Clienti</caption><thead><tr><th></th><th>Nome</th><th>Email</th><th></th></tr>
</thead><tbody>{ROWS}</tbody></table><div id="pop"></div><script>
const write = (url) => fetch(url, {{ method: "POST", body: "x" }});
for (const cell of document.querySelectorAll(".go"))
  // Alcune applicazioni cambiano pagina solo qualche istante dopo il clic.
  cell.onclick = () => setTimeout(() => {{
    location.href = "/clienti/" + cell.parentElement.dataset.id; }}, 500);
for (const b of document.querySelectorAll(".del")) b.onclick = () => write("/elimina");
for (const b of document.querySelectorAll("tr input")) b.onclick = () => write("/scelto");
for (const b of document.querySelectorAll(".menu")) b.onclick = () => {{
  pop.innerHTML = `<div role="menu"><button role="menuitem" id="i">Informazioni</button>
    <button role="menuitem" id="d">Duplica</button>
    <button role="menuitem" id="e">Elimina</button></div>`;
  i.onclick = () => fetch("/informazioni"); d.onclick = () => write("/duplica");
  e.onclick = () => write("/elimina");
}};
</script>"""
SEEN = """<h1>Avvisi</h1><table><caption>Avvisi</caption><tbody>
<tr onclick="fetch('/visto', { method: 'POST', body: 'x' })"><td>Primo avviso</td></tr>
<tr onclick="fetch('/visto', { method: 'POST', body: 'x' })"><td>Secondo avviso</td></tr>
</tbody></table>"""
WIZARD = """<h1>Nuova pratica</h1><div id="w"></div><script>
const steps = [
  `<label>Nome <input name="nome" required></label>
   <label>Email <input name="email" type="email" required></label>`,
  `<label>Tipo <select name="tipo" required><option value="">Scegli</option>
   <option value="p">Privato</option><option value="a">Azienda</option></select></label>`,
  `<label>Nota <textarea name="nota"></textarea></label>`];
const data = {};
const show = (n) => {
  const end = n === steps.length - 1;
  w.innerHTML = `<div>${steps[n]}<button type="button" id="b">${end ? "Conferma" : "Avanti"}
    </button></div>`;
  b.onclick = async () => {
    for (const f of w.querySelectorAll("input, select, textarea")) {
      if (!f.reportValidity()) return;
      data[f.name] = f.value;
    }
    if (!end) return setTimeout(() => show(n + 1), 500);
    await fetch("/pratiche", { method: "POST", body: new URLSearchParams(data) });
    w.innerHTML = "<p>Fatto</p>";
  };
};
show(0);
</script>"""
SAVING = """<h1>Bozza</h1><div id="w"><label>Titolo <input name="titolo" required></label>
<button type="button" onclick="fetch('/bozza', { method: 'POST', body: 'x' })
  .then(() => { w.innerHTML = '<button>Conferma</button>'; })">Avanti</button></div>"""
MANY = "".join(f'<option value="{n}">Cliente {n}</option>' for n in range(60))
FIELDS = f"""<h1>Scheda</h1><form method="post" action="/schede">
<label>Stato <select name="stato"><option value="1">Bozza</option>
  <option value="2">Attivo per anna@example.test</option></select></label>
<label>Reparti <select name="reparti" multiple><option value="v">Vendite</option>
  <option value="a">Acquisti</option><option value="m">Magazzino</option></select></label>
<label>Cliente <select name="cliente">{MANY}</select></label>
<fieldset><legend>Priorità</legend><label><input type="radio" name="pr" value="b">Bassa</label>
  <label><input type="radio" name="pr" value="u" required>Urgente</label></fieldset>
<fieldset><legend>Canali</legend><label><input type="checkbox" name="ch" value="e">Email</label>
  <label><input type="checkbox" name="ch" value="t">Telefono</label></fieldset>
<label>Città <input name="citta" list="c"></label><datalist id="c"><option value="Roma">
  <option value="Milano"></datalist>
<label>Sconto <input name="sconto" type="number" min="0" max="50" step="5"></label>
<label>Allegato <input name="file" type="file" accept=".pdf" multiple></label>
<div><button type="button" id="cb" role="combobox" aria-label="Paese" aria-controls="lb"
  onclick="l.innerHTML = '<ul role=listbox id=lb><li role=option data-value=it>Italia</li>'
    + '<li role=option data-value=fr>Francia</li></ul>'">Scegli</button><div id="l"></div></div>
<button>Salva scheda</button></form>"""
LINKS = " ".join(f'<a href="{u}">{u}</a>' for u in ["/clienti", "/avvisi", "/nuova", "/bozze"])
MENU = """<h1>Menu</h1><div id="m"></div><button type="button"
  onclick="m.innerHTML = '<a href=/clienti>Clienti</a>'">Apri il menu</button>""" + "".join(
    f'<button type="button" onclick="this.dataset.n = 1">Scheda {n}</button>' for n in range(8)
)
PAGES = {
    "/menu": MENU,
    "/": f"<h1>Inizio</h1>{LINKS} <a href='/scheda'>Scheda</a>",
    "/clienti": LIST,
    "/avvisi": SEEN,
    "/nuova": WIZARD,
    "/bozze": SAVING,
    "/scheda": FIELDS,
}


@pytest.fixture
async def calls() -> AsyncIterator[list[tuple[str, str]]]:
    seen: list[tuple[str, str]] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with suppress(ConnectionError, asyncio.IncompleteReadError):
            head = (await reader.readuntil(b"\r\n\r\n")).decode()
            method, path, _ = head.split(" ", 2)
            length = head.lower().partition("content-length: ")[2].partition("\r\n")[0]
            body = (await reader.readexactly(int(length or 0))).decode()
            seen.append((f"{method} {path}", body))
            name = path.removeprefix("/clienti/")
            page = PAGES.get(path, f"<h1>Cliente {name}</h1>" if name != path else "<h1>Ok</h1>")
            content = (
                '<!doctype html><meta charset="utf-8"><title>Gestionale</title>'
                f'<link rel="icon" href="data:,"><body>{page}'
            ).encode()
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n"
                + f"Content-Length: {len(content)}\r\n\r\n".encode()
                + content
            )
            await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", PORT)
    yield seen
    server.close()


def posts(calls: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [call for call in calls if not call[0].startswith("GET")]


@pytest.mark.browser
async def test_rows_and_record_commands(lab: Lab, calls: list[tuple[str, str]]) -> None:
    run_id = lab.start("", lab.add_target(ORIGIN))
    await lab.work()
    run = lab.run(run_id)
    assert run["status"].startswith("completed"), run
    # Le prime due righe portano ai record; caselle e pulsanti dentro le righe no.
    paths = {p["url"].removeprefix(ORIGIN) for p in lab.get(f"/projects/{lab.project}/pages")}
    opened = [a for a in lab.get(f"/projects/{lab.project}/actions") if "riga" in a["label"]]
    results = [(a["label"], a["status"], a["result"]) for a in opened]
    assert {"/clienti/1", "/clienti/2"} <= paths, results
    assert not {"/clienti/3", "/clienti/4"} & paths
    assert posts(calls) == []
    actions = lab.get(f"/projects/{lab.project}/actions")
    by_label = {a["label"]: a for a in actions}
    # Il nome della riga non contiene i dati del record.
    assert by_label["Apri la riga 1 di Clienti"]["status"] == "done"
    assert by_label["Apri la riga 1 di Avvisi"]["status"] == "blocked"
    # Un comando presente in ogni riga vale una volta; chi elimina non si preme mai da solo.
    assert [a["label"] for a in actions if a["label"].startswith("Elimina ")] == ["Elimina Rossi"]
    assert by_label["Elimina Rossi"]["status"] == "candidate"
    assert by_label["Elimina Rossi"]["submit"]["record"] == "Elimina"
    assert by_label["Azioni Rossi"]["status"] == "done"
    assert by_label["Informazioni"]["status"] == "done"
    assert by_label["Duplica"]["status"] == "blocked"
    assert by_label["Elimina"]["status"] == "candidate"
    assert ("GET /informazioni", "") in calls
    # Una riga può leggere con POST: si propone alla persona, dicendo da dove è partita.
    reads = lab.get(f"/projects/{lab.project}/read-requests")
    assert [(r["url"], r["from_row"]) for r in reads] == [(f"{ORIGIN}/visto", True)]


@pytest.mark.browser
async def test_a_long_menu_leaves_room_for_the_rows(lab: Lab, calls: list[tuple[str, str]]) -> None:
    run_id = lab.start("", lab.add_target(f"{ORIGIN}/menu"), max_interactions=4)
    await lab.work()
    assert "GET /clienti/1" in [call for call, _ in calls], lab.trouble()
    # Il limite scelto vale per tutte le interazioni, righe comprese.
    actions = lab.get(f"/projects/{lab.project}/actions")
    done = [a["label"] for a in actions if a["kind"] == "click" and a["executed_at"]]
    assert len(done) == 4, done
    assert "Scheda 0" in done
    assert "Numero massimo di interazioni raggiunto" in lab.run(run_id)["gaps"]


@pytest.mark.browser
async def test_a_command_of_one_record_runs_only_when_approved(
    lab: Lab, calls: list[tuple[str, str]]
) -> None:
    lab.start("", lab.add_target(ORIGIN))
    await lab.work()
    lab.enable_writes()
    lab.post(f"/actions/{lab.action('Duplica')['id']}/approve", {"values": {}})
    await lab.work()
    assert lab.action("Duplica")["status"] == "done"
    assert posts(calls) == [("POST /duplica", "x")]


@pytest.mark.browser
async def test_steps_are_walked_and_sent_only_when_approved(
    lab: Lab, calls: list[tuple[str, str]]
) -> None:
    run_id = lab.start("", lab.add_target(ORIGIN))
    await lab.work()
    action = lab.action("Conferma")
    assert [(f["name"], f["type"], f["step_number"]) for f in action["fields"]] == [
        ("1/nome", "text", 1),
        ("1/email", "email", 1),
        ("2/tipo", "select", 2),
        ("3/nota", "textarea", 3),
    ]
    assert action["status"] == "candidate"
    assert posts(calls) == []
    # Un passaggio che salva sul server ferma il percorso, e si dice.
    gaps = lab.run(run_id)["gaps"]
    assert any("/bozze" in g and "deve scrivere sul server" in g for g in gaps), gaps

    lab.enable_writes()
    values = {"1/nome": "Anna", "1/email": "anna@example.test", "2/tipo": "a", "3/nota": "Ciao"}
    lab.post(f"/actions/{action['id']}/approve", {"values": values})
    await lab.work()
    assert lab.action("Conferma")["status"] == "done", lab.trouble()
    ((call, body),) = posts(calls)
    assert call == "POST /pratiche"
    assert parse_qs(body) == {
        "nome": ["Anna"],
        "email": ["anna@example.test"],
        "tipo": ["a"],
        "nota": ["Ciao"],
    }


@pytest.mark.browser
async def test_kinds_of_field(lab: Lab, calls: list[tuple[str, str]]) -> None:
    lab.start("", lab.add_target(ORIGIN))
    await lab.work()
    action = lab.action("Salva scheda")
    fields = {f["label"]: f for f in action["fields"]}
    assert set(fields) == {
        *("Stato", "Reparti", "Cliente", "Priorità", "Canali", "Città", "Sconto", "Allegato"),
        "Paese",
    }
    state = fields["Stato"]
    assert (state["options"], state["option_labels"]) == (
        ["1", "2"],
        ["Bozza", "Attivo per [REDACTED]"],
    )
    assert not state["multiple"]
    assert fields["Reparti"]["multiple"]
    # Oltre il massimo è un elenco di record: se ne conta il numero, non se ne salvano i nomi.
    client = fields["Cliente"]
    assert (client["options_total"], len(client["options"])) == (60, 50)
    assert client["option_labels"] == []
    assert (fields["Priorità"]["type"], fields["Priorità"]["options"]) == ("radio", ["b", "u"])
    assert fields["Priorità"]["required"]
    assert (fields["Canali"]["multiple"], fields["Canali"]["options"]) == (True, ["e", "t"])
    assert (fields["Città"]["suggested"], fields["Città"]["options"]) == (True, ["Roma", "Milano"])
    assert (fields["Sconto"]["min"], fields["Sconto"]["step"]) == ("0", "5")
    assert fields["Allegato"]["accept"] == ".pdf"
    # La tendina in JavaScript mostra i valori solo dopo averla aperta.
    country = fields["Paese"]
    assert (country["custom"], country["type"]) == (True, "combobox")
    assert (country["options"], country["option_labels"]) == (["it", "fr"], ["Italia", "Francia"])

    lab.enable_writes()
    values = {"stato": "2", "reparti": "v\nm", "pr": "u", "ch": "t", "citta": "Bari"}
    lab.post(f"/actions/{action['id']}/approve", {"values": values | {"cb": "it"}}, (422,))
    lab.post(f"/actions/{action['id']}/approve", {"values": values})
    await lab.work()
    assert lab.action("Salva scheda")["status"] == "done", lab.trouble()
    ((call, body),) = posts(calls)
    sent = parse_qs(body)
    assert call == "POST /schede"
    assert (sent["stato"], sent["reparti"], sent["pr"]) == (["2"], ["v", "m"], ["u"])
    assert (sent["ch"], sent["citta"]) == (["t"], ["Bari"])
