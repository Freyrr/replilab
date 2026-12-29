"""Scadenza dei dati: cosa sparisce, cosa resta e cosa non va mai toccato."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from app import worker
from app.domain.retention.service import RetentionService
from app.orchestration.synthesis import analyze_project, forget_analyses
from app.persistence.database import ALEMBIC_INI, build_engine
from app.persistence.models import (
    BlueprintVersion,
    Comparison,
    DiscoveryRun,
    Evidence,
    Finding,
    Page,
    Project,
)
from app.persistence.repositories.retention import RetentionRepository
from app.services.artifacts import ArtifactStore

pytestmark = pytest.mark.integration
NOW = datetime.now(UTC)


class Archive:
    def __init__(self, engine: Engine, artifacts: ArtifactStore) -> None:
        self.session = Session(engine, expire_on_commit=False)
        self.engine, self.artifacts = engine, artifacts

    def project(self, days: int | None = 30) -> Project:
        project = Project(name="Negozio", retention_days=days)
        self.session.add(project)
        self.session.commit()
        return project

    def run(
        self,
        project: Project,
        age: int,
        path: str = "/orders",
        content: bytes = b"x",
        status: str = "completed",
        purpose: str = "source",
    ) -> DiscoveryRun:
        when = NOW - timedelta(days=age)
        run = DiscoveryRun(
            project_id=project.id,
            target_origin="https://shop.test",
            target_purpose=purpose,
            status=status,
            limits={},
            created_at=when,
            finished_at=when if status == "completed" else None,
            heartbeat_at=when,
        )
        self.session.add(run)
        self.session.flush()
        page = Page(
            project_id=project.id,
            run_id=run.id,
            url="https://shop.test" + path,
            template=path,
            title=path,
            heading=path,
            status_code=200,
            depth=0,
            authenticated=False,
            components={},
            facts={},
            style={},
        )
        self.session.add(page)
        self.session.flush()
        uri, digest = self.artifacts.save(project.id, content, "png")
        self.session.add(
            Evidence(
                project_id=project.id,
                run_id=run.id,
                page_id=page.id,
                evidence_type="screenshot",
                source_url=page.url,
                artifact_uri=uri,
                content_hash=digest,
                capture_method="test",
                sensitivity_level="internal",
            )
        )
        self.session.commit()
        return run

    def blueprint(self, project: Project, number: int, age: int) -> str:
        uri, digest = self.artifacts.save(project.id, f"zip {number}".encode(), "zip")
        self.session.add(
            BlueprintVersion(
                project_id=project.id,
                number=number,
                schema_version="1",
                artifact_uri=uri,
                content_hash=digest,
                valid=True,
                problems=[],
                summary={},
                created_at=NOW - timedelta(days=age),
            )
        )
        self.session.commit()
        return uri

    def runs(self, project: Project) -> set[UUID]:
        query = select(DiscoveryRun.id).where(DiscoveryRun.project_id == project.id)
        return set(self.session.scalars(query))

    def files(self, project: Project, root: Path) -> int:
        return sum(path.is_file() for path in (root / str(project.id)).rglob("*"))

    def sweep(self) -> int:
        with Session(self.engine) as session:
            service = RetentionService(RetentionRepository(session), self.artifacts)
            return len(service.sweep(NOW))


@pytest.fixture
def archive(temporary_database: str, tmp_path: Path) -> Iterator[Archive]:
    config = Config(str(ALEMBIC_INI))
    config.attributes["url"] = temporary_database
    command.upgrade(config, "head")
    engine = build_engine(temporary_database)
    current = Archive(engine, ArtifactStore(tmp_path))
    yield current
    current.session.close()
    engine.dispose()


def test_only_expired_runs_are_deleted(archive: Archive, tmp_path: Path) -> None:
    project, forever = archive.project(), archive.project(None)
    old = archive.run(project, 31, content=b"vecchio")
    shared = archive.run(project, 40, content=b"condiviso")
    recent = archive.run(project, 29, content=b"condiviso")
    kept = archive.run(forever, 900)
    archive.session.add(
        Comparison(
            project_id=project.id,
            source_run_id=old.id,
            reconstruction_run_id=recent.id,
            metrics={},
            warnings=[],
            checks=[],
        )
    )
    archive.session.commit()
    recent_id, kept_id = recent.id, kept.id
    assert shared.id in archive.runs(project)

    assert archive.sweep() == 1
    assert archive.runs(project) == {recent_id}
    assert archive.runs(forever) == {kept_id}
    # Il file usato anche dalla run recente resta.
    assert archive.files(project, tmp_path) == 1
    assert archive.files(forever, tmp_path) == 1
    assert archive.session.scalar(select(Comparison.id)) is None
    assert archive.sweep() == 0


def test_working_runs_never_expire(archive: Archive) -> None:
    project = archive.project()
    active = archive.run(project, 90, status="running").id
    assert archive.sweep() == 0
    assert archive.runs(project) == {active}


def test_abandoned_runs_expire(archive: Archive) -> None:
    project = archive.project()
    archive.run(project, 90, status="waiting_for_human")
    assert archive.sweep() == 1
    assert archive.runs(project) == set()


def test_blueprints_follow_the_evidence_they_contain(archive: Archive) -> None:
    project = archive.project()
    archive.run(project, 40)
    # Recente, ma contiene le prove della discovery scaduta.
    uri = archive.blueprint(project, 1, 5)
    assert archive.sweep() == 1
    assert archive.session.scalars(select(BlueprintVersion.id)).all() == []
    with pytest.raises(FileNotFoundError):
        archive.artifacts.path(uri)

    # Una ricostruzione scaduta non fa parte del Blueprint.
    archive.run(project, 2)
    archive.run(project, 40, purpose="reconstruction")
    uri = archive.blueprint(project, 2, 1)
    assert archive.sweep() == 1
    assert archive.artifacts.path(uri).is_file()


async def test_model_is_recalculated(
    archive: Archive, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = archive.project()
    old = archive.run(project, 40, "/old")
    archive.run(project, 50, "/confirmed")
    recent = archive.run(project, 1, "/new")
    await analyze_project(archive.engine, project.id, recent.id, None)
    with Session(archive.engine) as session:
        finding = session.scalar(select(Finding).where(Finding.key == "view:/confirmed"))
        assert finding is not None
        finding.status = "verified"
        session.commit()
    with archive.engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO langgraph.checkpoints (thread_id, checkpoint_id, checkpoint) "
                "VALUES (:id, 'x', '{}'), ('altro', 'x', '{}')"
            ),
            {"id": str(old.id)},
        )

    monkeypatch.setattr(worker, "get_engine", lambda: archive.engine)
    monkeypatch.setattr(worker, "get_artifacts", lambda: ArtifactStore(tmp_path))
    await worker.clean_expired()

    with Session(archive.engine) as session:
        views = {
            f.key: f
            for f in session.scalars(select(Finding).where(Finding.key.startswith("view:")))
        }
        # Ciò che una persona ha confermato resta, ma dichiara di non avere più prove.
        assert set(views) == {"view:/confirmed", "view:/new"}
        assert (views["view:/confirmed"].evidence, views["view:/confirmed"].status) == (
            [],
            "verified",
        )
        assert views["view:/confirmed"].needs_review
        known = {str(item) for item in session.scalars(select(Evidence.id))}
        for finding in session.scalars(select(Finding)):
            assert set(finding.evidence) <= known
        threads = session.scalars(text("SELECT thread_id FROM langgraph.checkpoints")).all()
        assert threads == ["altro"]


async def test_everything_expired(
    archive: Archive, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = archive.project()
    run = archive.run(project, 40)
    await analyze_project(archive.engine, project.id, run.id, None)
    monkeypatch.setattr(worker, "get_engine", lambda: archive.engine)
    monkeypatch.setattr(worker, "get_artifacts", lambda: ArtifactStore(tmp_path))
    await worker.clean_expired()
    assert archive.session.scalars(select(Finding.id)).all() == []
    assert archive.files(project, tmp_path) == 0


def test_no_analysis_ever_done(archive: Archive) -> None:
    forget_analyses(archive.engine, [uuid4()])
