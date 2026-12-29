"""Accesso tramite un altro sito (SSO), con stato e codici che valgono una volta sola."""

import asyncio
import secrets
from collections.abc import AsyncIterator
from contextlib import suppress
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from sqlalchemy import text

from app.services.crawler.policy import CrawlPolicy, PolicyViolation
from tests.lab import RELATED, SPA, Lab

APP, SSO = SPA, RELATED
USERNAME, PASSWORD, SESSION = "anna", "segreta-sso-di-prova", "sessione-applicazione"
Reply = tuple[str, str, str]  # corpo, destinazione, cookie


class Sites:
    def __init__(self) -> None:
        self.requests: list[tuple[str, str]] = []
        self.states: set[str] = set()
        self.codes: set[str] = set()
        self.logins: set[str] = set()
        self.locked = False  # una pagina resta chiusa anche dopo l'accesso
        self.answers = 100  # quante volte il sito di accesso mostra il modulo

    def app(self, path: str, query: dict[str, str], cookies: str) -> Reply:
        if path == "/callback":
            valid = query["state"] in self.states and query["code"] in self.codes
            self.states.discard(query["state"])
            self.codes.discard(query["code"])
            return ("", "/secret", f"app={SESSION}") if valid else ("<h1>Errore</h1>", "", "")
        if path in ("/secret", "/locked"):
            if SESSION in cookies and path == "/secret":
                return '<h1>Area riservata</h1><a href="/orders">Ordini</a>', "", ""
            state = secrets.token_hex(8)
            self.states.add(state)
            return "", f"{SSO}/auth?{urlencode({'state': state})}", ""
        if path == "/orders":
            link = '<a href="/locked">Direzione</a>' if self.locked else ""
            return "<h1>Ordini riservati</h1>" + link, "", ""
        return '<h1>Pubblica</h1><a href="/secret">Entra</a>', "", ""

    def sso(self, path: str, query: dict[str, str], data: dict[str, str]) -> Reply:
        if path == "/authenticate":
            valid = query["login"] in self.logins
            self.logins.discard(query["login"])
            if valid and data == {"username": USERNAME, "password": PASSWORD}:
                code = secrets.token_hex(8)
                self.codes.add(code)
                back = urlencode({"code": code, "state": query["state"]})
                return "", f"{APP}/callback?{back}", "sso=ricordato"
        self.answers -= 1
        if self.answers < 0:
            raise ConnectionError
        login = secrets.token_hex(8)
        self.logins.add(login)
        action = "/authenticate?" + urlencode({"login": login, "state": query["state"]})
        return (
            f"""<h1>Identità aziendale</h1><a href="/profile">Profilo</a>
            <form method="post" action="{action.replace("&", "&amp;")}">
            <label for="u">Utente</label><input id="u" name="username">
            <label for="p">Password</label><input id="p" name="password" type="password">
            <button>Accedi</button></form>""",
            "",
            "",
        )

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with suppress(ConnectionError, asyncio.IncompleteReadError):
            lines = (await reader.readuntil(b"\r\n\r\n")).decode().split("\r\n")
            headers = {k.lower(): v.strip() for k, _, v in (x.partition(":") for x in lines[1:])}
            body = await reader.readexactly(int(headers.get("content-length", 0)))
            data, query = (
                {key: values[0] for key, values in parse_qs(value).items()}
                for value in (body.decode(), urlsplit(lines[0].split(" ")[1]).query)
            )
            path = urlsplit(lines[0].split(" ")[1]).path
            origin = f"http://127.0.0.1:{writer.get_extra_info('sockname')[1]}"
            self.requests.append((origin, path))
            html, location, cookie = (
                self.app(path, query, headers.get("cookie", ""))
                if origin == APP
                else self.sso(path, query, data)
            )
            content = f'<html lang="it"><link rel="icon" href="data:,">{html}</html>'.encode()
            head = "HTTP/1.1 302 X\r\nLocation: " + location if location else "HTTP/1.1 200 X"
            if cookie:
                head += f"\r\nSet-Cookie: {cookie}; Path=/"
            writer.write(
                f"{head}\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\n"
                f"Content-Length: {len(content)}\r\n\r\n".encode()
                + content
            )
            await writer.drain()
        writer.close()


@pytest.fixture
async def sites() -> AsyncIterator[Sites]:
    current = Sites()
    servers = [
        await asyncio.start_server(current.handle, "127.0.0.1", urlsplit(origin).port)
        for origin in (APP, SSO)
    ]
    yield current
    for server in servers:
        server.close()


@pytest.mark.browser
async def test_login_through_another_site(lab: Lab, sites: Sites) -> None:
    login_site = lab.add_target(SSO, "login")
    body = {"target_id": login_site}
    lab.post(f"/projects/{lab.project}/discovery-runs", body, (422,))

    run_id = lab.start("impiegato", lab.add_target(APP))
    await lab.work()
    request = lab.run(run_id)["human_request"]
    assert request, lab.run(run_id)
    assert (request["page_url"], request["form_action"].split("?")[0]) == (
        f"{APP}/secret",
        f"{SSO}/authenticate",
    )
    assert SSO in request["message"]

    assert (
        "non riuscito" in (await lab.login(run_id, USERNAME, "errata"))["human_request"]["message"]
    )
    finished = await lab.login(run_id, USERNAME, PASSWORD)
    assert finished["status"].startswith("completed"), finished

    pages = {p["url"]: p["heading"] for p in lab.get(f"/projects/{lab.project}/pages")}
    assert pages == {
        f"{APP}/": "Pubblica",
        f"{APP}/secret": "Area riservata",
        f"{APP}/orders": "Ordini riservati",
    }
    # Il sito di accesso non viene esplorato e di lui non resta nulla.
    assert (SSO, "/profile") not in sites.requests
    with lab.engine.connect() as connection:
        dump = str(
            [
                connection.execute(text(f"SELECT to_jsonb(t) FROM {table} t")).all()  # noqa: S608
                for table in ("pages", "evidence", "api_observations", "user_actions")
            ]
        )
        runs = str(connection.execute(text("SELECT to_jsonb(t) FROM discovery_runs t")).all())
    assert "Identità" not in dump
    assert SSO not in dump
    assert "code=" not in dump
    assert PASSWORD not in dump + runs


@pytest.mark.browser
async def test_page_still_closed_after_login_is_reported(lab: Lab, sites: Sites) -> None:
    sites.locked = True
    lab.add_target(SSO, "login")
    run_id = lab.start("", lab.add_target(APP))
    await lab.work()
    # La pagina chiusa può voler dire sessione scaduta: si chiede una volta sola.
    assert (await lab.login(run_id, USERNAME, PASSWORD))["human_request"]
    finished = await lab.login(run_id, USERNAME, PASSWORD)
    assert finished["status"] == "completed_with_gaps", finished
    assert "Non accessibile neanche dopo l'accesso: /locked" in finished["gaps"]


@pytest.mark.browser
async def test_login_site_that_stops_answering_does_not_lose_the_run(
    lab: Lab, sites: Sites
) -> None:
    sites.answers = 1
    lab.add_target(SSO, "login")
    run_id = lab.start("", lab.add_target(APP))
    await lab.work()
    run = lab.run(run_id)
    assert run["status"] == "completed_with_gaps", run
    assert any(gap.startswith("Sito di accesso non raggiunto") for gap in run["gaps"])


@pytest.mark.browser
async def test_unknown_login_site_is_explained(lab: Lab, sites: Sites) -> None:
    run_id = lab.start("", lab.add_target(APP))
    await lab.work()
    assert lab.run(run_id)["human_request"] is None
    details = {i["url"]: i["detail"] for i in lab.get(f"/discovery-runs/{run_id}/urls")}
    assert "aggiungilo al progetto come sito di accesso" in details[f"{APP}/secret"]
    assert not [path for origin, path in sites.requests if origin == SSO]


def test_login_site_is_not_part_of_the_application() -> None:
    policy = CrawlPolicy(["https://app.test"], login=["https://sso.test"])
    assert policy.allows_page("GET", "https://sso.test/auth")
    assert not policy.allows_page("POST", "https://sso.test/auth")
    assert not policy.allows_page("GET", "https://sso.test.evil.test/auth")
    # Mai in coda, mai come pagina dell'applicazione.
    assert not policy.allows_request("GET", "https://sso.test/auth")
    with pytest.raises(PolicyViolation):
        policy.check("https://sso.test/auth")
