"""Laboratorio per i test completi: API, worker, PostgreSQL e Chromium sull'app demo."""

import os
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.api.dependencies import get_artifacts, get_resolver, get_secret_box
from app.domain.discovery.runner import RunExecutor
from app.main import app
from app.orchestration.synthesis import analyze_project
from app.persistence.database import ALEMBIC_INI, build_engine, get_engine
from app.persistence.repositories.discovery import DiscoveryRepository
from app.services.artifacts import ArtifactStore
from app.services.crawler.resolver import OriginResolver
from app.services.secrets import SecretBox
from app.worker import STALE_AFTER
from tests.auth_helpers import authenticate

# Istanza riservata ai test: quella dello stack non viene mai azzerata.
# Porta fissa: il server parte dentro il test (tests/spa.py).
SPA = "http://127.0.0.1:8765"
# API e script di un'altra origine (tests/test_related_origins.py).
RELATED = "http://127.0.0.1:8766"
DEMO = os.environ.get("REPLILAB_DEMO_URL", "http://lab:8000")
API = "/api/v1"
Json = Any


REBUILD = "http://rebuild:8000"


def reset_rebuild(broken: bool = False) -> None:
    body = {"broken": "1" if broken else ""}
    httpx.post(f"{REBUILD}/__test/reset", data=body, timeout=5).raise_for_status()


def reset_demo() -> None:
    httpx.post(f"{DEMO}/__test/reset", timeout=5).raise_for_status()


def demo_client(username: str) -> httpx.Client:
    """Un'altra persona collegata all'app demo."""
    client = httpx.Client(base_url=DEMO, timeout=5)
    client.post("/login", data={"username": username, "password": f"demo-{username}"})
    return client


class Lab:
    """Un progetto sull'app demo e un worker comandato dal test."""

    def __init__(
        self, client: TestClient, work: Callable[[], Awaitable[None]], engine: Engine
    ) -> None:
        self.client = client
        self.engine = engine
        self.logout_after_login = False
        self.work = work
        self.project = self.post("/projects", {"name": "Demo"})["id"]
        self.target = self.post(
            f"/projects/{self.project}/targets",
            {
                "start_url": DEMO,
                "authorization_note": "App demo",
                "authorization_confirmed": True,
            },
        )["id"]

    def post(self, path: str, body: Json = None, expected: tuple[int, ...] = (200, 201)) -> Json:
        response = self.client.post(API + path, json=body)
        assert response.status_code in expected, response.text
        return response.json()

    def get(self, path: str) -> Json:
        response = self.client.get(API + path)
        assert response.status_code == 200, response.text
        return response.json()

    def add_target(self, url: str, purpose: str = "source") -> str:
        body = {
            "start_url": url,
            "authorization_note": "Applicazione di prova",
            "authorization_confirmed": True,
            "purpose": purpose,
        }
        return str(self.post(f"/projects/{self.project}/targets", body)["id"])

    def add_rebuild(self) -> str:
        return self.add_target(REBUILD, "reconstruction")

    def start(self, role: str = "", target: str = "", **limits: int) -> str:
        body = {
            "target_id": target or self.target,
            "role_label": role,
            "limits": {"delay_ms": 0} | limits,
        }
        return str(self.post(f"/projects/{self.project}/discovery-runs", body)["id"])

    def run(self, run_id: str) -> Json:
        return self.get(f"/discovery-runs/{run_id}")

    def paths(self) -> set[str]:
        return {p["url"].removeprefix(DEMO) for p in self.get(f"/projects/{self.project}/pages")}

    def action(self, label: str) -> Json:
        actions = self.get(f"/projects/{self.project}/actions")
        found = next((action for action in actions if action["label"] == label), None)
        assert found, (label, [a["label"] for a in actions], self.trouble())
        return found

    def trouble(self) -> Json:
        """Che cosa non è andato nelle run del progetto: serve quando un test fallisce."""
        runs = self.get(f"/projects/{self.project}/discovery-runs")
        return [
            {
                "status": run["status"],
                "error": run["error"],
                "gaps": run["gaps"],
                "urls": [
                    (item["url"], item["status"], item["detail"])
                    for item in self.get(f"/discovery-runs/{run['id']}/urls")
                    if item["status"] != "done"
                ],
            }
            for run in runs
        ]

    def enable_writes(self) -> None:
        body = {"name": "Demo", "description": "", "writes_enabled": True, "retention_days": None}
        assert self.client.put(f"{API}/projects/{self.project}", json=body).status_code == 200

    async def login(self, run_id: str, username: str, password: str = "") -> Json:
        values = {"username": username, "password": password or f"demo-{username}"}
        self.post(f"/discovery-runs/{run_id}/human-input", {"values": values})
        await self.work()
        return self.run(run_id)


@pytest.fixture
def lab(temporary_database: str, tmp_path: Path) -> Iterator[Lab]:
    reset_demo()
    config = Config(str(ALEMBIC_INI))
    config.attributes["url"] = temporary_database
    command.upgrade(config, "head")
    engine = build_engine(temporary_database)
    resolver, artifacts = (
        OriginResolver([DEMO, REBUILD, SPA, RELATED]),
        ArtifactStore(tmp_path / "artifacts"),
    )
    secrets = SecretBox(tmp_path / "key")

    async def synthesize(project_id: UUID, run_id: UUID) -> list[str]:
        return (await analyze_project(engine, project_id, run_id, None)).warnings

    async def work() -> None:
        with Session(engine, expire_on_commit=False) as session:
            repository = DiscoveryRepository(session)
            run = repository.claim(STALE_AFTER)
            assert run is not None, "nessuna run in coda"
            executor = RunExecutor(repository, run, resolver, artifacts, secrets, synthesize)
            if current.logout_after_login:
                current.logout_after_login = False
                use_input = executor._use_human_input

                async def login_then_expire() -> None:
                    await use_input()
                    reset_demo()

                executor._use_human_input = login_then_expire  # type: ignore[method-assign]
            await executor.execute()

    app.dependency_overrides |= {
        get_engine: lambda: engine,
        get_resolver: lambda: resolver,
        get_artifacts: lambda: artifacts,
        get_secret_box: lambda: secrets,
    }
    client = TestClient(app, base_url="http://localhost")
    authenticate(client)
    current = Lab(client, work, engine)
    yield current
    app.dependency_overrides.clear()
    engine.dispose()
