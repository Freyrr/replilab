"""Accesso in due passaggi: prima il nome utente, poi la password."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import suppress
from urllib.parse import parse_qs

import pytest
from sqlalchemy import text

from app.schemas.components import Components
from app.schemas.discovery import NEXT_PASSWORD
from tests.lab import Lab
from tests.spa import ORIGIN, PORT

USERNAME, PASSWORD, SESSION = "anna@example.test", "segreta-di-prova", "sessione-di-prova"

NEWSLETTER = """<form action="/newsletter" method="post"><input type="email" name="email">
  <button>Iscriviti</button></form>"""
# Due pagine distinte, come nei provider di identità.
PAGES = {
    "/login": f"""{NEWSLETTER}<h1>Accedi</h1><form action="/login" method="post">
      <label for="u">Email</label><input id="u" type="email" name="email" required>
      <button>Avanti</button></form>""",
    "/login/password": """<h1>Password</h1><form action="/login/password" method="post">
      <label for="p">Password</label><input id="p" type="password" name="secret">
      <button>Entra</button></form>""",
    "/": """<h1>Bacheca</h1><a href="/report">Rapporto</a>""",
    "/report": "<h1>Rapporto riservato</h1>",
}
# Una sola pagina: la password è già nel modulo, ma nascosta.
TOGGLE = """<h1>Accedi</h1><form action="/login/password" method="post">
  <div id="a"><label for="u">Utente</label><input id="u" name="user" autocomplete="username">
    <button type="submit" id="next">Avanti</button></div>
  <div id="b" style="display:none"><label for="p">Password</label>
    <input id="p" type="password" name="secret"><button id="enter">Entra</button></div></form>
<script>document.getElementById("next").onclick = (event) => {
  event.preventDefault();
  if (!u.value.includes("@")) return;
  setTimeout(() => { a.style.display = "none"; b.style.display = "block"; }, 700);
};</script>"""


class Site:
    def __init__(self) -> None:
        self.toggle = False
        self.elsewhere = False
        self.posts: list[tuple[str, dict[str, str]]] = []

    def respond(self, method: str, path: str, data: dict[str, str], logged: bool) -> str:
        """`>percorso` indica un reindirizzamento."""
        if method == "POST":
            self.posts.append((path, data))
            if path == "/login":
                return ">/login/password" if data.get("email") == USERNAME else ">/login"
            return ">/?ok" if data.get("secret") == PASSWORD else ">" + path
        if path == "/login" and self.toggle:
            return TOGGLE
        if path == "/login/password" and self.elsewhere:
            return PAGES[path].replace('"/login/password"', '"http://127.0.0.1:9/ruba"')
        if path in ("/", "/report") and not logged:
            return ">/login"
        return PAGES.get(path, "")

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with suppress(ConnectionError, asyncio.IncompleteReadError):
            lines = (await reader.readuntil(b"\r\n\r\n")).decode().split("\r\n")
            method, target, _ = lines[0].split(" ")
            headers = {k.lower(): v.strip() for k, _, v in (x.partition(":") for x in lines[1:])}
            body = await reader.readexactly(int(headers.get("content-length", 0)))
            data = {key: values[0] for key, values in parse_qs(body.decode()).items()}
            logged = SESSION in headers.get("cookie", "")
            answer = self.respond(method, target.partition("?")[0], data, logged)
            head = "HTTP/1.1 200 X"
            if answer.startswith(">"):
                cookie = f"\r\nSet-Cookie: s={SESSION}; Path=/" if answer == ">/?ok" else ""
                head = f"HTTP/1.1 303 X\r\nLocation: {answer[1:].removesuffix('?ok')}{cookie}"
                answer = ""
            page = f'<html lang="it"><link rel="icon" href="data:,">{answer}</html>'.encode()
            writer.write(
                f"{head}\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\n"
                f"Content-Length: {len(page)}\r\n\r\n".encode()
                + page
            )
            await writer.drain()
        writer.close()


@pytest.fixture
async def site() -> AsyncIterator[Site]:
    application = Site()
    server = await asyncio.start_server(application.handle, "127.0.0.1", PORT)
    yield application
    server.close()


@pytest.mark.browser
@pytest.mark.parametrize("toggle", [False, True])
async def test_username_then_password(lab: Lab, site: Site, toggle: bool) -> None:
    site.toggle = toggle
    run_id = lab.start("utente", lab.add_target(ORIGIN))
    await lab.work()
    request = lab.run(run_id)["human_request"]
    assert request, lab.run(run_id)
    assert [f["label"] for f in request["fields"]] == [
        "Utente" if toggle else "Email",
        "Password",
    ]
    assert "pagina successiva" in request["message"]
    username = request["fields"][0]["name"]

    async def answer(user: str, password: str) -> str:
        values = {username: user, NEXT_PASSWORD: password}
        lab.post(f"/discovery-runs/{run_id}/human-input", {"values": values})
        await lab.work()
        return str((lab.run(run_id)["human_request"] or {}).get("message"))

    # Utente sconosciuto: la password non viene inviata da nessuna parte.
    assert "non è comparsa" in await answer("nessuno", PASSWORD)
    assert not any("secret" in data for _, data in site.posts)
    assert "non riuscito" in await answer(USERNAME, "sbagliata")
    await answer(USERNAME, PASSWORD)
    finished = lab.run(run_id)
    assert finished["status"].startswith("completed"), finished
    headings = {page["heading"] for page in lab.get(f"/projects/{lab.project}/pages")}
    assert {"Bacheca", "Rapporto riservato"} <= headings

    # Il modulo di accesso non diventa un'azione da approvare; la newsletter sì.
    actions = lab.get(f"/projects/{lab.project}/actions")
    assert [a["label"] for a in actions if a["kind"] == "submit"] == (
        [] if toggle else ["Iscriviti"]
    )
    assert not any(path == "/newsletter" for path, _ in site.posts)
    with lab.engine.connect() as connection:
        dump = str(
            [
                connection.execute(text(f"SELECT to_jsonb(t) FROM {table} t")).all()  # noqa: S608
                for table in ("discovery_runs", "evidence", "api_observations", "user_actions")
            ]
        )
    assert PASSWORD not in dump
    assert USERNAME not in dump


@pytest.mark.browser
async def test_password_never_goes_to_another_origin(lab: Lab, site: Site) -> None:
    site.elsewhere = True
    run_id = lab.start("utente", lab.add_target(ORIGIN))
    await lab.work()
    values = {"email": USERNAME, NEXT_PASSWORD: PASSWORD}
    lab.post(f"/discovery-runs/{run_id}/human-input", {"values": values})
    await lab.work()
    assert "non è comparsa" in lab.run(run_id)["human_request"]["message"]
    assert [path for path, _ in site.posts] == ["/login"]


def _login(action: str, *fields: dict[str, object]) -> bool:
    form = {
        "selector": "form",
        "method": "POST",
        "action": f"https://shop.test{action}",
        "fields": [{"name": "x", "type": "text"} | field for field in fields],
        "submits": [],
    }
    return Components.model_validate({"forms": [form]}).login_form is not None


def test_what_counts_as_a_login() -> None:
    email: dict[str, object] = {"name": "email", "type": "email"}
    assert _login("/signin", email)
    assert _login("/#/login", {"name": "username"})
    assert _login("/start", {"name": "x", "autocomplete": "username webauthn"})
    assert _login("/any", {"type": "password"})
    # Newsletter, recupero password, registrazione, ricerca e moduli normali.
    assert not _login("/newsletter", email)
    assert not _login("/login/forgot", email)
    assert not _login("/login", email | {"label": "Iscriviti alla newsletter"})
    assert not _login("/login", {"name": "q"})
    assert not _login("/login", email, {"name": "message"})
    assert not _login("/blog/login-tips", {"name": "comment"})
