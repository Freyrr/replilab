"""Applicazione a pagina singola minima, con le abitudini dei framework più diffusi.

Campi senza `name`, moduli gestiti da JavaScript, token in sessionStorage, percorsi
gestiti dal client (`/app/...` o `#/...`) e finestre di dialogo.
"""

import asyncio
import json
from contextlib import suppress

PORT = 8765
ORIGIN = f"http://127.0.0.1:{PORT}"
USERNAME, PASSWORD, TOKEN = "admin", "spa-admin", "token-di-prova-della-spa"

HTML = """<!doctype html><html lang="it"><head><meta charset="utf-8"><title>Magazzino</title>
<link rel="icon" href="data:,"></head><body><div id="root"></div><script>
const hash = location.pathname.startsWith("/hash");
const root = document.getElementById("root");
const href = (path) => hash ? `/hash#${path}` : `/app${path}`;
const current = () => hash ? (location.hash.slice(1) || "/") : location.pathname.slice(4) || "/";
const go = (path) => { history.pushState({}, "", href(path)); render(); };
const token = () => sessionStorage.getItem("token");
const api = async (path, options = {}) => {
  const headers = { "Content-Type": "application/json", Authorization: `Bearer ${token()}` };
  const response = await fetch("/api" + path, { ...options, headers });
  if (response.status === 401) { sessionStorage.clear(); go("/login"); }
  if (!response.ok) throw new Error(response.status);
  return response.json();
};
const link = (path, text) => `<a href="${href(path)}" data-path="${path}">${text}</a>`;
const show = (title, body) => {
  root.innerHTML = `<nav>${link("/", "Home")} ${link("/products", "Prodotti")}</nav>
    <main><h1>${title}</h1>${body}</main>`;
};
async function render() {
  const path = current();
  if (!token() && path !== "/login") return go("/login");
  if (path === "/login") {
    root.innerHTML = `<main><h1>Accesso</h1><form>
      <label for="u">Utente</label><input id="u" autocomplete="username">
      <label for="p">Password</label><input id="p" type="password">
      <button>Entra</button></form></main>`;
    root.querySelector("form").onsubmit = async (event) => {
      event.preventDefault();
      const body = { username: u.value, password: p.value };
      await new Promise((resolve) => setTimeout(resolve, 100));
      const response = await fetch("/api/login", { method: "POST",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (!response.ok) return root.querySelector("h1").insertAdjacentHTML("afterend",
        "<p role=alert>Dati non validi</p>");
      sessionStorage.setItem("token", (await response.json()).token);
      go("/");
    };
  } else if (path === "/") {
    show("Magazzino", "<p>Benvenuto</p>");
  } else if (path === "/products") {
    show("Prodotti", "<p>Caricamento</p>");
    setTimeout(async () => {
      const products = await api("/products");
      show("Prodotti", `<button type="button" id="new">Nuovo prodotto</button><ul>${products
        .map((p) => `<li>${link("/products/" + p.id, p.name)}</li>`).join("")}</ul>`);
      document.getElementById("new").onclick = dialog;
    }, 400);
  } else if (path.startsWith("/products/")) {
    const product = await api(path);
    show(product.name, `<p>Prezzo: ${product.price}</p>`);
  }
}
function dialog() {
  root.insertAdjacentHTML("beforeend", `<div role="dialog"><h2>Nuovo prodotto</h2><form>
    <label for="n">Nome</label><input id="n" required maxlength="40">
    <button>Salva</button></form></div>`);
  root.querySelector("[role=dialog] form").onsubmit = async (event) => {
    event.preventDefault();
    const product = await api("/products", { method: "POST",
      body: JSON.stringify({ name: n.value }) });
    go("/products/" + product.id);
  };
}
document.addEventListener("click", (event) => {
  const path = event.target.closest?.("a")?.dataset.path;
  if (path) { event.preventDefault(); go(path); }
});
addEventListener("popstate", render);
render();
</script></body></html>"""


class Spa:
    def __init__(self) -> None:
        self.products = [
            {"id": 1, "name": "Vite", "price": 0.2},
            {"id": 2, "name": "Dado", "price": 0.1},
        ]
        self.writes: list[str] = []
        self.token = TOKEN

    def expire_sessions(self) -> None:
        self.token += "-nuovo"

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        with suppress(ConnectionError, asyncio.IncompleteReadError):
            lines = (await reader.readuntil(b"\r\n\r\n")).decode().split("\r\n")
            method, target, _ = lines[0].split(" ")
            headers = {k.lower(): v.strip() for k, _, v in (x.partition(":") for x in lines[1:])}
            body = await reader.readexactly(int(headers.get("content-length", 0)))
            if target.startswith("/api/"):
                known = headers.get("authorization") == f"Bearer {self.token}"
                await asyncio.sleep(0.9 if target == "/api/login" else 0)
                status, value = self.api(method, target, json.loads(body or b"{}"), known)
                content, kind = json.dumps(value).encode(), "application/json"
            else:
                status, content, kind = 200, HTML.encode(), "text/html"
            writer.write(
                f"HTTP/1.1 {status} X\r\nContent-Type: {kind}\r\nConnection: close\r\n"
                f"Content-Length: {len(content)}\r\n\r\n".encode()
                + content
            )
            await writer.drain()
        writer.close()

    def api(self, method: str, path: str, data: dict[str, str], known: bool) -> tuple[int, object]:
        if path == "/api/login":
            valid = (data.get("username"), data.get("password")) == (USERNAME, PASSWORD)
            return (200, {"token": self.token}) if valid else (401, {"error": "no"})
        if not known:
            return 401, {"error": "no"}
        if method == "POST":
            self.writes.append(path)
            product = {"id": len(self.products) + 1, "name": data["name"], "price": 1.5}
            self.products.append(product)
            return 201, product
        if path == "/api/products":
            return 200, self.products
        return 200, next(p for p in self.products if path == f"/api/products/{p['id']}")
