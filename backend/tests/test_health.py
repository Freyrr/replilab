from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.persistence.database import build_engine, get_engine


@pytest.fixture
def client() -> Iterator[TestClient]:
    unreachable = build_engine("postgresql+psycopg://u:p@127.0.0.1:1/none")
    app.dependency_overrides[get_engine] = lambda: unreachable
    yield TestClient(app, base_url="http://localhost")
    app.dependency_overrides.clear()


def test_live_does_not_need_the_database(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_foreign_host_header_is_rejected(client: TestClient) -> None:
    response = client.get("/api/v1/health/live", headers={"Host": "evil.test"})
    assert response.status_code == 400


def test_ready_reports_unreachable_database(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "database": "unavailable",
        "migrations": "unknown",
    }
