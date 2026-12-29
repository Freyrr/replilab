from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.api.dependencies import get_artifacts, get_resolver
from app.main import app
from app.persistence.database import ALEMBIC_INI, build_engine, get_engine
from app.services.artifacts import ArtifactStore
from app.services.crawler.resolver import OriginResolver
from tests.auth_helpers import authenticate

pytestmark = pytest.mark.integration

ADDRESSES = {"example.test": "1.1.1.1", "internal.test": "10.0.0.1", "demo": "10.0.0.2"}
PROJECTS = "/api/v1/projects"


@pytest.fixture
def client(temporary_database: str, tmp_path: Path) -> Iterator[TestClient]:
    config = Config(str(ALEMBIC_INI))
    config.attributes["url"] = temporary_database
    command.upgrade(config, "head")
    engine = build_engine(temporary_database)
    resolver = OriginResolver(["http://demo:8000"], lookup=lambda host, _: [ADDRESSES[host]])
    app.dependency_overrides[get_engine] = lambda: engine
    app.dependency_overrides[get_artifacts] = lambda: ArtifactStore(tmp_path)
    app.dependency_overrides[get_resolver] = lambda: resolver
    client = TestClient(app, base_url="http://localhost")
    authenticate(client)
    yield client
    app.dependency_overrides.clear()
    engine.dispose()


def create(client: TestClient, name: str = "Negozio") -> str:
    response = client.post(PROJECTS, json={"name": name})
    assert response.status_code == 201
    return f"{PROJECTS}/{response.json()['id']}"


def target(url: str, **changes: object) -> dict[str, object]:
    return {
        "start_url": url,
        "authorization_note": "Sito di mia proprietà",
        "authorization_confirmed": True,
    } | changes


def test_project_lifecycle(client: TestClient) -> None:
    first = create(client, "  Primo  ")
    create(client, "Secondo")
    assert [p["name"] for p in client.get(PROJECTS).json()] == ["Secondo", "Primo"]

    updated = client.put(
        first,
        json={
            "name": "Nuovo",
            "description": "Nota",
            "writes_enabled": True,
            "retention_days": 30,
        },
    ).json()
    assert (updated["name"], updated["description"]) == ("Nuovo", "Nota")
    assert updated["retention_days"] == 30
    assert updated["updated_at"] > updated["created_at"]

    assert client.delete(first).status_code == 204
    assert client.get(first).status_code == 404
    assert len(client.get(PROJECTS).json()) == 1


def test_retention_must_be_explicit(client: TestClient) -> None:
    project = create(client, "Primo")
    assert client.get(project).json()["retention_days"] is None
    body = {"name": "Primo", "description": "", "writes_enabled": False}
    for wrong in ({}, {"retention_days": 0}, {"retention_days": 3651}):
        assert client.put(project, json=body | wrong).status_code == 422


def test_invalid_projects_are_rejected(client: TestClient) -> None:
    for body in ({"name": "  "}, {"name": "x" * 121}, {"name": "a\x00b"}, {"name": "a", "x": 1}):
        assert client.post(PROJECTS, json=body).status_code == 422
    assert client.get(PROJECTS).json() == []


def test_target_is_normalized_and_unique_per_project(client: TestClient) -> None:
    project = create(client)
    created = client.post(f"{project}/targets", json=target("HTTPS://Example.test:443/shop"))
    assert created.status_code == 201
    assert created.json()["origin"] == "https://example.test"
    assert created.json()["start_url"] == "https://example.test/shop"
    assert created.json()["private_exception"] is False

    duplicate = client.post(f"{project}/targets", json=target("https://example.test/other"))
    assert duplicate.status_code == 409
    other = create(client, "Altro")
    assert client.post(f"{other}/targets", json=target("https://example.test")).status_code == 201
    assert len(client.get(project).json()["targets"]) == 1


def test_unsafe_or_unauthorized_targets_are_rejected(client: TestClient) -> None:
    project = create(client)
    rejected = [
        target("http://internal.test"),
        target("http://demo:8001"),
        target("ftp://example.test"),
        target("https://user:pw@example.test"),
        target("https://example.test/?token=x"),
        target("https://example.test", authorization_confirmed=False),
        target("https://example.test", authorization_note=" "),
    ]
    for body in rejected:
        assert client.post(f"{project}/targets", json=body).status_code == 422, body
    assert client.get(project).json()["targets"] == []


def test_configured_private_exception_is_visible(client: TestClient) -> None:
    response = client.post(f"{create(client)}/targets", json=target("http://demo:8000"))
    assert response.json()["private_exception"] is True


def test_targets_can_be_revoked_only_from_their_project(client: TestClient) -> None:
    project, other = create(client), create(client, "Altro")
    item = client.post(f"{project}/targets", json=target("https://example.test")).json()["id"]
    assert client.delete(f"{other}/targets/{item}").status_code == 404
    assert client.delete(f"{project}/targets/{item}").status_code == 204
    assert client.get(project).json()["targets"] == []


def test_deleting_a_project_removes_its_targets(client: TestClient) -> None:
    project = create(client)
    client.post(f"{project}/targets", json=target("https://example.test"))
    assert client.delete(project).status_code == 204


def test_unknown_project(client: TestClient) -> None:
    missing = f"{PROJECTS}/{uuid4()}"
    assert client.get(missing).json() == {"detail": "Progetto inesistente"}
    body = target("https://example.test")
    assert client.post(f"{missing}/targets", json=body).status_code == 404
