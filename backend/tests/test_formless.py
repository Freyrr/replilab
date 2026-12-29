"""Applicazione che non usa `<form>`: campi e pulsanti gestiti solo da JavaScript."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import suppress

import pytest

from app.schemas.components import Form, FormField
from tests.lab import Lab
from tests.spa import ORIGIN, PORT

USERNAME, PASSWORD = "anna@example.test", "segreta-senza-form"

CARDS = "".join(
    f'<div class="card"><p><img role="button" alt="Prodotto {n}" width="20" height="20"'
    f" onclick=\"v.textContent = 'Codice: {n}'\"></p></div>"
    for n in range(1, 7)
)
VIEWS = {
    "/": f"""<h1>Vetrina</h1><a href="#/register">Registrati</a> <a href="#/login">Accedi</a>
      <a href="#/contact">Contatti</a><p id="v"></p>{CARDS}""",
    "/register": """<h1>Registrazione</h1><div id="r"><input id="mail" aria-label="Email">
      <input id="p1" type="password" aria-label="Password">
      <input id="p2" type="password" aria-label="Ripeti la password">
      <button type="submit" onclick="send('/api/users', {})">Registrati</button></div>""",
    "/login": """<h1>Accesso</h1><div id="l">
      <label for="e">Email</label><input id="e" aria-required="true" oninput="check()">
      <label for="p">Password</label><input id="p" type="password" oninput="check()">
      <button type="button" aria-label="Mostra password">o</button>
      <button type="submit" id="go" disabled onclick="login()">
        <i aria-hidden="true">exit_to_app</i> Entra</button>
      <input type="checkbox" id="k"><label for="k">Ricordami</label></div>""",
    "/contact": """<h1>Contatti</h1><div><textarea id="c" maxlength="160"></textarea>
      <button onclick="send('/api/feedback', { text: c.value })">Invia</button></div>""",
    "/orders": "<h1>I miei ordini</h1>",
    "/cart": f"<h1>Il mio carrello ({USERNAME})</h1><button type='button'>Esci {USERNAME}</button>",
}
PAGE = """<!doctype html><html lang="it"><meta charset="utf-8"><title>Vetrina</title>
<link rel="icon" href="data:,"><body><div id="bar"><input id="q" aria-label="Cerca">
<button type="button" id="help" onclick="fetch('/aiuto')">Aiuto</button>
<span id="menu"></span></div><main></main><script>
const views = VIEWS, main = document.querySelector("main");
const send = (url, body) => fetch(url, { method: "POST", body: JSON.stringify(body) });
const check = () => { go.disabled = !(e.value && p.value); };
const login = async () => {
  if (!(await send("/api/login", { email: e.value, password: p.value })).ok) return;
  localStorage.setItem("token", "si");
  location.hash = "#/";
};
const render = () => {
  if (!location.hash) return location.replace("#/");
  main.innerHTML = views[location.hash.slice(1) || "/"] || "";
  menu.innerHTML = localStorage.getItem("token")
    ? `<a href="#/orders">Ordini</a>
      <button type="button" id="cart" onclick="location.hash = '#/cart'">Carrello</button>`
    : `<button type="button" id="guest" onclick="fetch('/ospite')">Benvenuto, ospite</button>`;
};
addEventListener("hashchange", render);
render();
</script></body></html>""".replace("VIEWS", json.dumps(VIEWS).replace("</", "<\\/"))


@pytest.fixture
def pressed() -> list[str]:
    return []


@pytest.fixture
async def writes(pressed: list[str]) -> AsyncIterator[list[str]]:
    seen: list[str] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with suppress(ConnectionError, asyncio.IncompleteReadError):
            head = (await reader.readuntil(b"\r\n\r\n")).decode()
            method, path, _ = head.split(" ", 2)
            length = head.lower().partition("content-length: ")[2].partition("\r\n")[0]
            body = await reader.readexactly(int(length or 0))
            status = 200
            if method == "POST":
                seen.append(path)
                expected = {"email": USERNAME, "password": PASSWORD}
                status = 200 if path != "/api/login" or json.loads(body) == expected else 401
            if path in ("/aiuto", "/ospite"):
                pressed.append(path)
            content = PAGE.encode()
            writer.write(
                f"HTTP/1.1 {status} X\r\nContent-Type: text/html\r\nConnection: close\r\n"
                f"Content-Length: {len(content)}\r\n\r\n".encode()
                + content
            )
            await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", PORT)
    yield seen
    server.close()


@pytest.mark.browser
async def test_controls_without_a_form(lab: Lab, writes: list[str], pressed: list[str]) -> None:
    run_id = lab.start("cliente", lab.add_target(ORIGIN))
    await lab.work()
    request = lab.run(run_id)["human_request"]
    # La registrazione viene prima, ma non è un accesso.
    assert request, lab.run(run_id)
    assert request["page_url"].endswith("#/login")
    assert [(f["name"], f["label"]) for f in request["fields"]] == [
        ("e", "Email"),
        ("p", "Password"),
    ]

    async def answer(password: str) -> dict[str, object]:
        body = {"values": {"e": USERNAME, "p": password}}
        lab.post(f"/discovery-runs/{run_id}/human-input", body)
        await lab.work()
        return dict(lab.run(run_id))

    refused = await answer("errata")
    assert "non riuscito" in str(refused["human_request"]), str(refused)
    finished = await answer(PASSWORD)
    assert str(finished["status"]).startswith("completed"), finished
    headings = {p["heading"] for p in lab.get(f"/projects/{lab.project}/pages")}
    assert "I miei ordini" in headings

    # Il carrello è un pulsante che compare solo a chi è entrato.
    assert "Il mio carrello ([REDACTED])" in headings
    stored = [
        lab.get(f"/projects/{lab.project}/{kind}") for kind in ("pages", "actions", "evidence")
    ]
    assert USERNAME not in str(stored)
    assert PASSWORD not in str(stored)
    versions = [p for p in lab.get(f"/projects/{lab.project}/pages") if p["url"] == f"{ORIGIN}/#/"]
    assert [p["authenticated"] for p in versions] == [False, True]
    # Un pulsante presente ovunque si preme una volta; quelli del visitatore mai, con la sessione.
    assert pressed == ["/aiuto"]
    roles = {
        f["name"].partition(" (")[0]: f["attributes"]["roles"]
        for f in lab.get(f"/projects/{lab.project}/features")
        if f["attributes"]["category"] == "interaction"
    }
    assert roles["Aiuto"] == ["Visitatore", "cliente"]
    assert roles["Carrello"] == ["cliente"]

    # Moduli riconosciuti ma mai inviati senza approvazione.
    assert writes == ["/api/login", "/api/login"]
    register, contact = lab.action("Registrati"), lab.action("Invia")
    assert [(a["kind"], a["status"]) for a in (register, contact)] == [("submit", "candidate")] * 2
    assert contact["fields"][0]["max_length"] == 160
    # Delle immagini di un catalogo ne bastano due, col nome preso dall'immagine.
    actions = lab.get(f"/projects/{lab.project}/actions")
    pictures = {(a["label"], a["status"]) for a in actions if a["label"].startswith("Prodotto")}
    assert pictures == {("Prodotto 1", "done"), ("Prodotto 2", "done")}

    lab.enable_writes()
    values = {contact["fields"][0]["name"]: "Buongiorno"}
    lab.post(f"/actions/{contact['id']}/approve", {"values": values})
    await lab.work()
    assert lab.action("Invia")["status"] == "done", lab.action("Invia")
    assert writes[2:] == ["/api/feedback"]
    exported = lab.post(f"/projects/{lab.project}/blueprints")
    assert exported["valid"], exported["problems"]


@pytest.mark.parametrize(
    ("action", "passwords", "login"),
    [
        ("/login", [""], True),
        ("/session", ["current-password"], True),
        ("/login", ["new-password"], True),
        ("/register", [""], False),
        ("/#/sign-up", [""], False),
        ("/account", ["new-password"], False),
        ("/login", ["", ""], False),
        ("/password", ["current-password", "new-password", "new-password"], False),
    ],
)
def test_which_password_forms_are_a_login(action: str, passwords: list[str], login: bool) -> None:
    fields = [FormField(name="email", type="email")] + [
        FormField(name=f"p{n}", type="password", autocomplete=value)
        for n, value in enumerate(passwords)
    ]
    form = Form(
        selector="form", method="POST", action=f"https://a.test{action}", fields=fields, submits=[]
    )
    assert (form.is_login, form.asks_password) == (login, login)
