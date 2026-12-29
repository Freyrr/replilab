"""Demo Shop riscritto dal solo Reconstruction Blueprint, con la libreria standard.

Fonti nel Blueprint: `api/openapi.yaml`, `functional/`, `workflows/`, `data-model/`,
`specifications/acceptance-criteria.md` e gli snapshot in `evidence/dom/`.

Scelte su elementi non osservati, quindi da confermare:
- esiste solo il ruolo admin, l'unico esplorato;
- "Elabora bozze" conferma tutte le bozze (l'azione è nota ma mai eseguita);
- gli indirizzi email dei clienti sono inventati: nel Blueprint sono oscurati.
"""

import json
import secrets
from html import escape
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

# Account di prova di questa sola app locale.
USERNAME, PASSWORD = "admin", "rebuild-admin"
TRANSITIONS = {"draft": ["confirmed", "cancelled"], "confirmed": ["shipped", "cancelled"]}


class Shop:
    def __init__(self, broken: bool = False) -> None:
        # Difetti volontari, per provare che il confronto li trovi.
        self.broken = broken
        self.sessions: set[str] = set()
        self.customers = {1: "Cliente Uno", 2: "Cliente Due"}
        self.orders = {
            number: {"id": number, "customer_id": customer, "description": text, "status": status}
            for number, customer, text, status in (
                (1, 1, "Dieci sedie", "confirmed"),
                (2, 1, "Due scrivanie", "draft"),
                (3, 2, "Una lampada", "shipped"),
            )
        }

    def next_states(self, order: dict) -> list[str]:
        states = TRANSITIONS.get(order["status"], [])
        return [s for s in states if s != "cancelled"] if self.broken else states


shop = Shop()

ORDERS_SCRIPT = """<script>
  fetch("/api/orders").then((r) => r.json()).then((orders) => {
    for (const order of orders) {
      const link = Object.assign(document.createElement("a"), {
        href: `/orders/${order.id}`, textContent: `${order.description} (${order.status})`,
      });
      const item = document.createElement("li");
      item.append(link);
      document.getElementById("orders").append(item);
    }
  });
  document.getElementById("show-count").addEventListener("click", async () => {
    const { total } = await (await fetch("/api/orders/summary")).json();
    document.getElementById("count").textContent = `Totale: ${total}`;
  });
  document.getElementById("process").addEventListener("click", () => {
    fetch("/api/orders/process-drafts", { method: "POST" }).catch(() => {});
  });
</script>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_: object) -> None:
        pass

    # Risposte
    def send(self, status: int, body: str = "", kind: str = "text/html", **headers: str) -> None:
        content = body.encode()
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def json(self, value: object) -> None:
        self.send(200, json.dumps(value), "application/json")

    def go(self, path: str, **headers: str) -> None:
        self.send(303, Location=path, **headers)

    def page(self, title: str, main: str, status: int = 200) -> None:
        links = '<a href="/">Home</a> <a href="/about">Informazioni</a> '
        if self.session():
            links += (
                '<a href="/dashboard">Dashboard</a> <a href="/customers">Clienti</a> '
                '<a href="/orders">Ordini</a> <form method="post" action="/logout">'
                f"<button>Esci ({USERNAME})</button></form>"
            )
        else:
            links += '<a href="/login">Accedi</a>'
        self.send(
            status,
            f"""<!doctype html><html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title><link rel="icon" href="data:,"></head>
<body><nav aria-label="Principale">{links}</nav>
<main><h1>{escape(title)}</h1>{main}</main></body></html>""",
        )

    def error(self, status: HTTPStatus) -> None:
        self.page(status.phrase, "", status)

    # Richieste
    def session(self) -> str | None:
        cookie = SimpleCookie(self.headers.get("Cookie", "")).get("rebuild_session")
        return cookie.value if cookie and cookie.value in shop.sessions else None

    def form(self) -> dict[str, str]:
        size = min(int(self.headers.get("Content-Length") or 0), 10_000)
        data = parse_qs(self.rfile.read(size).decode(errors="replace"))
        return {name: values[0] for name, values in data.items()}

    def do_GET(self) -> None:
        match self.path.split("?")[0].strip("/").split("/"):
            case [""]:
                self.page("Demo Shop", "<p>Applicazione di prova con dati sintetici.</p>")
            case ["about"]:
                self.page("Informazioni", "<p>Pagina pubblica.</p>")
            case ["login"]:
                self.login_page()
            case ["api", *_] if not self.session():
                self.send(401, "{}", "application/json")
            case ["api", "orders"]:
                orders = list(shop.orders.values())
                if shop.broken:
                    orders = [o | {"id": str(o["id"])} for o in orders]
                self.json(orders)
            case ["api", "orders", "summary"]:
                self.json({"total": len(shop.orders)})
            case _ if not self.session():
                self.go("/login")
            case ["dashboard"]:
                counts = f"<p>Clienti: {len(shop.customers)}</p><p>Ordini: {len(shop.orders)}</p>"
                self.page("Dashboard", counts)
            case ["customers"]:
                rows = "".join(
                    f'<li><a href="/customers/{number}">{escape(name)}</a></li>'
                    for number, name in shop.customers.items()
                )
                self.page("Clienti", f"<ul>{rows}</ul>")
            case ["customers", number] if number.isdigit() and int(number) in shop.customers:
                self.customer_page(int(number))
            case ["orders"]:
                self.page(
                    "Ordini",
                    '<a href="/orders/new">Nuovo ordine</a> '
                    '<button type="button" id="show-count">Mostra totale</button> '
                    '<button type="button" id="process">Elabora bozze</button>'
                    f'<p id="count" role="status"></p><ul id="orders"></ul>{ORDERS_SCRIPT}',
                )
            case ["orders", "new"]:
                self.new_order_page()
            case ["orders", number] if number.isdigit() and int(number) in shop.orders:
                self.order_page(shop.orders[int(number)])
            case _:
                self.error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        global shop
        data = self.form()
        match self.path.strip("/").split("/"):
            case ["__test", "reset"]:
                shop = Shop(broken=bool(data.get("broken")))
                self.send(204)
            case ["login"]:
                given = f"{data.get('username')}:{data.get('password')}".encode()
                if not secrets.compare_digest(given, f"{USERNAME}:{PASSWORD}".encode()):
                    return self.login_page("Credenziali non valide", 401)
                token = secrets.token_urlsafe(32)
                shop.sessions.add(token)
                self.go(
                    "/dashboard",
                    Set_Cookie=f"rebuild_session={token}; HttpOnly; SameSite=Lax; Path=/",
                )
            case _ if not self.session():
                self.go("/login")
            case ["logout"]:
                shop.sessions.discard(self.session() or "")
                self.go("/")
            case ["orders"]:
                self.create_order(data)
            case ["orders", number, "status"] if number.isdigit() and int(number) in shop.orders:
                order = shop.orders[int(number)]
                if data.get("status") not in shop.next_states(order):
                    return self.error(HTTPStatus.CONFLICT)
                order["status"] = data["status"]
                self.go(f"/orders/{number}")
            case ["api", "orders", "process-drafts"]:
                drafts = [o for o in shop.orders.values() if o["status"] == "draft"]
                for order in drafts:
                    order["status"] = "confirmed"
                self.json({"processed": len(drafts)})
            case _:
                self.error(HTTPStatus.NOT_FOUND)

    def create_order(self, data: dict[str, str]) -> None:
        customer, text = data.get("customer_id", ""), data.get("description", "")
        known = customer.isdigit() and int(customer) in shop.customers
        if not known or not 1 <= len(text) <= 200:
            return self.error(HTTPStatus.UNPROCESSABLE_ENTITY)
        number = max(shop.orders) + 1
        shop.orders[number] = {
            "id": number, "customer_id": int(customer), "description": text, "status": "draft",
        }
        self.go(f"/orders/{number}")

    # Pagine
    def login_page(self, error: str = "", status: int = 200) -> None:
        alert = f'<p role="alert">{error}</p>' if error else ""
        self.page(
            "Accedi",
            f"""{alert}<form method="post" action="/login">
<label>Utente <input name="username" autocomplete="username" required></label>
<label>Password <input name="password" type="password" autocomplete="current-password" required>
</label> <button>Accedi</button></form>""",
            status,
        )

    def customer_page(self, number: int) -> None:
        rows = "".join(
            f'<li><a href="/orders/{o["id"]}">{escape(o["description"])}</a> ({o["status"]})</li>'
            for o in shop.orders.values()
            if o["customer_id"] == number
        )
        self.page(
            shop.customers[number],
            f"<p>cliente{number}@example.test</p><h2>Ordini</h2><ul>{rows}</ul>",
        )

    def new_order_page(self) -> None:
        options = "".join(
            f'<option value="{number}">{escape(name)}</option>'
            for number, name in shop.customers.items()
        )
        rules = 'maxlength="200"' + ("" if shop.broken else " required")
        self.page(
            "Nuovo ordine",
            f"""<form method="post" action="/orders">
<label>Cliente <select name="customer_id">{options}</select></label>
<label>Descrizione <input name="description" {rules}></label> <button>Crea</button></form>""",
        )

    def order_page(self, order: dict) -> None:
        customer = order["customer_id"]
        buttons = "".join(
            f'''<form method="post" action="/orders/{order["id"]}/status">'''
            f'''<button name="status" value="{state}">Passa a {state}</button></form>\n'''
            for state in shop.next_states(order)
        )
        self.page(
            f"Ordine {order['id']}",
            f"""<p>{escape(order["description"])}</p>
<p>Cliente: <a href="/customers/{customer}">{escape(shop.customers[customer])}</a></p>
<p>Stato: {order["status"]}</p>{buttons}""",
        )


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
