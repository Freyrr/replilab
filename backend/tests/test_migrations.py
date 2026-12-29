import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.main import app
from app.persistence.database import ALEMBIC_INI, build_engine, get_engine

pytestmark = pytest.mark.integration


def test_migrations_drive_readiness(temporary_database: str) -> None:
    engine = build_engine(temporary_database)
    app.dependency_overrides[get_engine] = lambda: engine
    config = Config(str(ALEMBIC_INI))
    config.attributes["url"] = temporary_database
    client = TestClient(app, base_url="http://localhost")
    try:
        before = client.get("/api/v1/health/ready")
        assert (before.status_code, before.json()["migrations"]) == (503, "pending")

        command.upgrade(config, "head")
        after = client.get("/api/v1/health/ready")
        assert (after.status_code, after.json()["status"]) == (200, "ok")
        command.check(config)

        command.downgrade(config, "base")
        assert client.get("/api/v1/health/ready").json()["migrations"] == "pending"
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
