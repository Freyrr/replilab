import pytest
from fastapi.testclient import TestClient

from demo_app.main import create_app
from demo_app.store import Store


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def login(client: TestClient, username: str) -> None:
    password = Store().users[username].password
    response = client.post("/login", data={"username": username, "password": password})
    assert response.url.path == "/dashboard"


@pytest.mark.parametrize("path", ["/", "/about", "/login"])
def test_public_pages(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 200


def test_private_areas_need_login(client: TestClient) -> None:
    assert client.get("/orders").url.path == "/login"
    assert client.get("/api/orders").status_code == 401


def test_wrong_password_is_rejected(client: TestClient) -> None:
    response = client.post("/login", data={"username": "admin", "password": "no"})
    assert response.status_code == 401


@pytest.mark.parametrize(
    "path",
    ["/dashboard", "/customers", "/customers/1", "/orders", "/orders/new", "/orders/1"],
)
def test_authenticated_pages(client: TestClient, path: str) -> None:
    login(client, "admin")
    response = client.get(path)
    assert (response.status_code, response.url.path) == (200, path)


def test_viewer_is_read_only(client: TestClient) -> None:
    login(client, "viewer")
    body = {"customer_id": 1, "description": "x"}
    assert client.get("/api/orders").status_code == 200
    assert client.post("/api/orders", json=body).status_code == 403
    assert client.post("/api/orders/2/status", json={"status": "confirmed"}).status_code == 403
    assert client.get("/orders/new").status_code == 403


def test_order_lifecycle(client: TestClient) -> None:
    login(client, "admin")
    created = client.post("/orders", data={"customer_id": 2, "description": "Un tavolo"})
    assert created.url.path == "/orders/4"
    url = "/api/orders/4"
    assert client.get(url).json()["customer_id"] == 2
    assert client.post(f"{url}/status", json={"status": "shipped"}).status_code == 409
    for status in ("confirmed", "shipped"):
        assert client.post(f"{url}/status", json={"status": status}).json()["status"] == status


def test_unknown_customer_is_rejected(client: TestClient) -> None:
    login(client, "admin")
    body = {"customer_id": 99, "description": "x"}
    assert client.post("/api/orders", json=body).status_code == 422


def test_logout_closes_the_session(client: TestClient) -> None:
    login(client, "admin")
    client.post("/logout")
    assert client.get("/api/orders").status_code == 401


def test_one_time_code_is_required_before_access(client: TestClient) -> None:
    user = Store().users["mfa"]
    form = {"username": user.username, "password": user.password}
    assert client.post("/login", data=form).url.path == "/otp"
    assert client.get("/dashboard").url.path == "/login"
    assert client.post("/otp", data={"otp": "000000"}).status_code == 401
    assert client.post("/otp", data={"otp": user.one_time_code}).url.path == "/dashboard"
