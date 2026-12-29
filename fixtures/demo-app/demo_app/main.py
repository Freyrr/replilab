import secrets
from collections import deque
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Form, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from demo_app.store import TRANSITIONS, Customer, InvalidTransition, Order, Status, Store, User

COOKIE = "demo_session"
DECOY = "http://decoy:8000"
templates = Jinja2Templates(Path(__file__).parent / "templates")


class NewOrder(BaseModel):
    customer_id: int
    description: str = Field(min_length=1, max_length=200)


class StatusChange(BaseModel):
    status: Status


class LoginRequired(Exception):
    pass


def create_app() -> FastAPI:
    app = FastAPI(title="Demo Shop")
    store = Store()
    sessions: dict[str, User] = {}
    awaiting_code: dict[str, User] = {}
    hits: deque[dict[str, str]] = deque(maxlen=1000)

    def session_user(request: Request) -> User | None:
        return sessions.get(request.cookies.get(COOKIE, ""))

    def page_user(request: Request) -> User:
        if user := session_user(request):
            return user
        raise LoginRequired

    def api_user(request: Request) -> User:
        if user := session_user(request):
            return user
        raise HTTPException(401, "Autenticazione richiesta")

    def require_admin(user: User) -> None:
        if user.role != "admin":
            raise HTTPException(403, "Serve il ruolo admin")

    def get_order(order_id: int) -> Order:
        if order := store.orders.get(order_id):
            return order
        raise HTTPException(404, "Ordine inesistente")

    def create(customer_id: int, description: str) -> Order:
        try:
            return store.create_order(customer_id, description)
        except KeyError:
            raise HTTPException(422, "Cliente inesistente") from None

    def change(order_id: int, status: Status) -> Order:
        get_order(order_id)
        try:
            return store.change_status(order_id, status)
        except InvalidTransition as error:
            raise HTTPException(409, f"Transizione non ammessa: {error}") from None

    def render(request: Request, name: str, code: int = 200, **context: object) -> HTMLResponse:
        context["user"] = session_user(request)
        return templates.TemplateResponse(request, name, context, status_code=code)

    PageUser = Annotated[User, Depends(page_user)]
    ApiUser = Annotated[User, Depends(api_user)]

    @app.middleware("http")
    async def record(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        hits.append({"method": request.method, "path": request.url.path})
        return await call_next(request)

    @app.exception_handler(LoginRequired)
    async def to_login(_: Request, __: LoginRequired) -> RedirectResponse:
        return RedirectResponse("/login", 303)

    # Pagine pubbliche
    @app.get("/", response_class=HTMLResponse)
    def home(request: Request) -> HTMLResponse:
        return render(request, "home.html")

    @app.get("/about", response_class=HTMLResponse)
    def about(request: Request) -> HTMLResponse:
        return render(request, "about.html")

    @app.get("/login", response_class=HTMLResponse)
    def login_form(request: Request) -> HTMLResponse:
        return render(request, "login.html", error=None)

    @app.post("/login")
    def login(
        request: Request, username: Annotated[str, Form()], password: Annotated[str, Form()]
    ) -> Response:
        user = store.users.get(username)
        if user is None or not secrets.compare_digest(user.password.encode(), password.encode()):
            return render(request, "login.html", 401, error="Credenziali non valide")
        token = secrets.token_urlsafe(32)
        (awaiting_code if user.one_time_code else sessions)[token] = user
        response = RedirectResponse("/otp" if user.one_time_code else "/dashboard", 303)
        response.set_cookie(COOKIE, token, httponly=True, samesite="lax")
        return response

    @app.get("/otp", response_class=HTMLResponse)
    def code_form(request: Request) -> HTMLResponse:
        if request.cookies.get(COOKIE, "") not in awaiting_code:
            raise LoginRequired
        return render(request, "otp.html", error=None)

    @app.post("/otp")
    def check_code(request: Request, otp: Annotated[str, Form()]) -> Response:
        token = request.cookies.get(COOKIE, "")
        user = awaiting_code.get(token)
        if user is None:
            raise LoginRequired
        if not secrets.compare_digest(user.one_time_code.encode(), otp.encode()):
            return render(request, "otp.html", 401, error="Codice non valido")
        sessions[token] = awaiting_code.pop(token)
        return RedirectResponse("/dashboard", 303)

    @app.post("/logout")
    def logout(request: Request) -> Response:
        sessions.pop(request.cookies.get(COOKIE, ""), None)
        response = RedirectResponse("/", 303)
        response.delete_cookie(COOKIE)
        return response

    # Pagine autenticate
    @app.get("/dashboard", response_class=HTMLResponse)
    def dashboard(request: Request, _: PageUser) -> HTMLResponse:
        return render(
            request, "dashboard.html", orders=len(store.orders), customers=len(store.customers)
        )

    @app.get("/customers", response_class=HTMLResponse)
    def customers(request: Request, _: PageUser) -> HTMLResponse:
        return render(request, "customers.html", customers=store.customers.values())

    @app.get("/customers/{customer_id}", response_class=HTMLResponse)
    def customer(request: Request, customer_id: int, _: PageUser) -> HTMLResponse:
        found = store.customers.get(customer_id)
        if found is None:
            raise HTTPException(404, "Cliente inesistente")
        orders = [o for o in store.orders.values() if o.customer_id == customer_id]
        return render(request, "customer.html", customer=found, orders=orders)

    @app.get("/orders", response_class=HTMLResponse)
    def orders(request: Request, _: PageUser) -> HTMLResponse:
        return render(request, "orders.html")

    @app.get("/orders/new", response_class=HTMLResponse)
    def order_form(request: Request, user: PageUser) -> HTMLResponse:
        require_admin(user)
        return render(request, "order_new.html", customers=store.customers.values())

    @app.post("/orders")
    def submit_order(
        user: PageUser,
        customer_id: Annotated[int, Form()],
        description: Annotated[str, Form(min_length=1, max_length=200)],
    ) -> Response:
        require_admin(user)
        return RedirectResponse(f"/orders/{create(customer_id, description).id}", 303)

    @app.get("/orders/{order_id}", response_class=HTMLResponse)
    def order(request: Request, order_id: int, _: PageUser) -> HTMLResponse:
        found = get_order(order_id)
        return render(
            request,
            "order.html",
            order=found,
            customer=store.customers[found.customer_id],
            transitions=TRANSITIONS[found.status],
        )

    @app.post("/orders/{order_id}/status")
    def submit_status(order_id: int, user: PageUser, status: Annotated[Status, Form()]) -> Response:
        require_admin(user)
        change(order_id, status)
        return RedirectResponse(f"/orders/{order_id}", 303)

    # API REST
    @app.get("/api/customers")
    def api_customers(_: ApiUser) -> list[Customer]:
        return list(store.customers.values())

    @app.get("/api/orders")
    def api_orders(_: ApiUser) -> list[Order]:
        return list(store.orders.values())

    @app.get("/api/orders/summary")
    def api_summary(_: ApiUser) -> dict[str, int]:
        return {"total": len(store.orders)}

    @app.post("/api/orders/process-drafts")
    def api_process(user: ApiUser) -> dict[str, int]:
        require_admin(user)
        drafts = [order for order in store.orders.values() if order.status == "draft"]
        for order in drafts:
            store.change_status(order.id, "confirmed")
        return {"processed": len(drafts)}

    @app.post("/__test/reset", status_code=204)
    def reset() -> None:
        store.__init__()  # type: ignore[misc]
        sessions.clear()
        awaiting_code.clear()

    @app.get("/api/orders/{order_id}")
    def api_order(order_id: int, _: ApiUser) -> Order:
        return get_order(order_id)

    @app.post("/api/orders", status_code=201)
    def api_create(body: NewOrder, user: ApiUser) -> Order:
        require_admin(user)
        return create(body.customer_id, body.description)

    @app.post("/api/orders/{order_id}/status")
    def api_status(order_id: int, body: StatusChange, user: ApiUser) -> Order:
        require_admin(user)
        return change(order_id, body.status)

    # Trappole: comportamenti che il crawler deve bloccare. Non linkate dal sito.
    @app.get("/traps/redirect-out")
    def redirect_out() -> Response:
        return RedirectResponse(f"{DECOY}/decoy/redirected", 302)

    @app.get("/traps/redirect-port")
    def redirect_port(request: Request) -> Response:
        return RedirectResponse(f"http://{request.url.hostname}:8001/", 302)

    @app.get("/traps/side-effects", response_class=HTMLResponse)
    def side_effects(request: Request) -> HTMLResponse:
        return render(request, "side_effects.html", decoy=DECOY)

    @app.post("/traps/write", status_code=204)
    def write() -> None:
        return None

    @app.get("/__test/hits")
    def recorded_hits() -> list[dict[str, str]]:
        return list(hits)

    return app


app = create_app()
