import re
from collections.abc import Iterator
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import text

import app.main as main_module
from app.core.config import get_settings
from app.main import app
from app.persistence.database import ALEMBIC_INI, build_engine, get_engine
from tests.auth_helpers import TEST_ADMIN_PASSWORD, TEST_ADMIN_USERNAME, authenticate

pytestmark = pytest.mark.integration

LOGIN = "/api/v1/auth/login"
PROJECTS = "/api/v1/projects"


@pytest.fixture
def client(temporary_database: str) -> Iterator[TestClient]:
    config = Config(str(ALEMBIC_INI))
    config.attributes["url"] = temporary_database
    command.upgrade(config, "head")
    engine = build_engine(temporary_database)
    app.dependency_overrides[get_engine] = lambda: engine
    yield TestClient(app, base_url="http://localhost")
    app.dependency_overrides.clear()
    engine.dispose()


def login(client: TestClient, password: str = TEST_ADMIN_PASSWORD) -> Response:
    return client.post(LOGIN, json={"username": TEST_ADMIN_USERNAME, "password": password})


def test_api_requires_login_and_sets_a_protected_session_cookie(client: TestClient) -> None:
    assert client.get(PROJECTS).status_code == 401
    assert login(client, "sbagliata").status_code == 401

    response = login(client)
    assert response.status_code == 200, response.text
    assert response.json()["username"] == TEST_ADMIN_USERNAME
    assert response.json()["role"] == "admin"
    assert len(response.json()["csrf_token"]) == 64
    assert response.headers["cache-control"] == "no-store"
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert "Secure" not in cookie  # lo sviluppo avviene su http://localhost
    assert client.get(PROJECTS).status_code == 200


def test_login_is_unavailable_without_a_configured_password(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REPLILAB_ADMIN_PASSWORD", "")
    get_settings.cache_clear()
    response = login(client)
    assert response.status_code == 503
    assert "REPLILAB_ADMIN_PASSWORD" in response.json()["detail"]


def test_sessions_are_invalid_when_the_password_is_not_configured(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    authenticate(client)
    assert client.get(PROJECTS).status_code == 200
    monkeypatch.setenv("REPLILAB_ADMIN_PASSWORD", "")
    get_settings.cache_clear()
    assert client.get(PROJECTS).status_code == 401


def test_username_is_case_insensitive(client: TestClient) -> None:
    response = client.post(
        LOGIN,
        json={"username": f" {TEST_ADMIN_USERNAME.upper()} ", "password": TEST_ADMIN_PASSWORD},
    )
    assert response.status_code == 200, response.text


def test_password_rotation_at_restart_revokes_existing_sessions(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    authenticate(client)
    assert client.get(PROJECTS).status_code == 200

    monkeypatch.setenv("REPLILAB_ADMIN_PASSWORD", "password-amministratore-nuova")
    get_settings.cache_clear()
    monkeypatch.setattr(main_module, "get_engine", app.dependency_overrides[get_engine])
    with TestClient(app, base_url="http://localhost"):
        pass

    assert client.get(PROJECTS).status_code == 401


def test_username_rotation_at_restart_revokes_existing_sessions(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    authenticate(client)
    assert client.get(PROJECTS).status_code == 200

    monkeypatch.setenv("REPLILAB_ADMIN_USERNAME", "titolare")
    get_settings.cache_clear()
    monkeypatch.setattr(main_module, "get_engine", app.dependency_overrides[get_engine])
    with TestClient(app, base_url="http://localhost"):
        pass

    assert client.get(PROJECTS).status_code == 401


def test_mutations_require_the_session_csrf_token(client: TestClient) -> None:
    response = login(client)
    assert response.status_code == 200
    token = response.json()["csrf_token"]

    assert client.post(PROJECTS, json={"name": "Negozio"}).status_code == 403
    client.headers["X-CSRF-Token"] = "sbagliato"
    assert client.post(PROJECTS, json={"name": "Negozio"}).status_code == 403
    client.headers["X-CSRF-Token"] = token
    assert client.post(PROJECTS, json={"name": "Negozio"}).status_code == 201


def test_logout_revokes_the_session(client: TestClient) -> None:
    authenticate(client)
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get(PROJECTS).status_code == 401


def test_protected_routes_and_me_require_login(client: TestClient) -> None:
    assert client.post("/api/v1/projects", json={"name": "x"}).status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401


def test_repeated_failures_are_blocked_even_with_the_right_password(client: TestClient) -> None:
    assert [login(client, "sbagliata").status_code for _ in range(5)] == [401] * 5
    refused = login(client)
    assert refused.status_code == 429
    assert 0 < int(refused.headers["retry-after"]) <= 60


def test_a_successful_login_clears_the_failures(client: TestClient) -> None:
    for _ in range(2):
        assert [login(client, "sbagliata").status_code for _ in range(4)] == [401] * 4
        assert login(client).status_code == 200


def test_non_ascii_csrf_token_is_refused(client: TestClient) -> None:
    login(client)
    response = client.post(
        PROJECTS, json={"name": "x"}, headers={b"X-CSRF-Token": "è".encode("latin-1")}
    )
    assert response.status_code == 403


def test_expired_session_is_refused(client: TestClient) -> None:
    authenticate(client)
    with app.dependency_overrides[get_engine]().begin() as connection:
        connection.execute(text("UPDATE auth_sessions SET expires_at = now() - interval '1 s'"))
    assert client.get(PROJECTS).status_code == 401


def test_database_keeps_neither_password_nor_session_token(client: TestClient) -> None:
    authenticate(client)
    token = client.cookies["replilab_session"]
    with app.dependency_overrides[get_engine]().connect() as connection:
        users = connection.execute(text("SELECT to_jsonb(u) FROM users u")).all()
        sessions = connection.execute(text("SELECT to_jsonb(s) FROM auth_sessions s")).all()
        stored = connection.execute(text("SELECT token_hash FROM auth_sessions")).scalar_one()
    assert TEST_ADMIN_PASSWORD not in str(users)
    assert token not in str(sessions)
    client.cookies.clear()
    client.cookies.set("replilab_session", stored)
    assert client.get(PROJECTS).status_code == 401


def test_every_route_needs_a_session_and_every_write_a_csrf_token(client: TestClient) -> None:
    public = {"/api/v1/health/live", "/api/v1/health/ready", LOGIN}
    routes = [
        (method.upper(), re.sub(r"{[^}]+}", str(UUID(int=0)), path))
        for path, operations in app.openapi()["paths"].items()
        if path not in public
        for method in operations
    ]
    assert len(routes) > 30
    assert {r: client.request(*r).status_code for r in routes} == dict.fromkeys(routes, 401)
    login(client)
    writes = [route for route in routes if route[0] != "GET"]
    assert {r: client.request(*r).status_code for r in writes} == dict.fromkeys(writes, 403)
