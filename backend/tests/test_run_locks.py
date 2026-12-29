"""Il worker salva a tratti: nel frattempo né lui né chi legge devono restare bloccati."""

from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.domain.discovery.service import DiscoveryService
from app.persistence.database import ALEMBIC_INI, build_engine
from app.persistence.models import DiscoveryRun, Project
from app.persistence.repositories.discovery import DiscoveryRepository
from app.services.secrets import SecretBox

pytestmark = pytest.mark.integration
BEFORE = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def engine(temporary_database: str) -> Iterator[Engine]:
    config = Config(str(ALEMBIC_INI))
    config.attributes["url"] = temporary_database
    command.upgrade(config, "head")
    engine = build_engine(temporary_database)
    yield engine
    engine.dispose()


def impatient(engine: Engine) -> Session:
    """Una sessione che fallisce subito invece di aspettare un blocco per sempre."""
    session = Session(engine)
    session.execute(text("SET lock_timeout = '1s'"))
    return session


def test_unsaved_changes_block_neither_heartbeat_nor_readers(
    engine: Engine, tmp_path_factory: pytest.TempPathFactory
) -> None:
    secrets = SecretBox(tmp_path_factory.mktemp("keys") / "key")
    with Session(engine, expire_on_commit=False) as working:
        project = Project(name="Negozio")
        working.add(project)
        working.flush()
        run = DiscoveryRun(
            project_id=project.id,
            target_origin="https://shop.test",
            target_purpose="source",
            status="running",
            limits={"max_pages": 5},
            heartbeat_at=BEFORE,
        )
        working.add(run)
        working.commit()

        def heartbeat() -> datetime | None:
            with impatient(engine) as other:
                DiscoveryRepository(other).heartbeat(run.id)
            with Session(engine) as other:
                found = other.get(DiscoveryRun, run.id)
                assert found is not None
                return found.heartbeat_at

        def status(run_id: UUID) -> str:
            with impatient(engine) as other:
                service = DiscoveryService(DiscoveryRepository(other), secrets)
                assert service.items(run_id) == []
                return service.get(run_id).status

        # Modifica inviata al database ma non ancora confermata.
        run.gaps = ["Una lacuna"]
        working.flush()
        assert heartbeat() == BEFORE  # saltato, non in attesa
        assert status(run.id) == "running"
        working.commit()
        beat = heartbeat()
        assert beat is not None and beat > BEFORE
