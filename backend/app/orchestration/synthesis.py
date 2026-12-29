"""Collega il grafo di analisi a database, checkpoint e modello configurato."""

from uuid import UUID

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.domain.analysis.snapshot import Snapshot
from app.orchestration.analysis_graph import build_graph, run_analysis
from app.persistence.repositories.findings import FindingRepository
from app.schemas.findings import AnalysisResult
from app.services.llm.provider import LLMProvider

CHECKPOINT_SCHEMA = "langgraph"
_CHECKPOINT_TABLES = ("checkpoints", "checkpoint_blobs", "checkpoint_writes")


def forget_analyses(engine: Engine, run_ids: list[UUID]) -> None:
    """Elimina i risultati intermedi lasciati dalle analisi interrotte."""
    with engine.begin() as connection:
        for table in _CHECKPOINT_TABLES:
            name = f"{CHECKPOINT_SCHEMA}.{table}"
            if connection.scalar(text("SELECT to_regclass(:name)"), {"name": name}) is not None:
                connection.execute(
                    text(f"DELETE FROM {name} WHERE thread_id = ANY(:ids)"),  # noqa: S608
                    {"ids": [str(run_id) for run_id in run_ids]},
                )


async def analyze_project(
    engine: Engine, project_id: UUID, run_id: UUID, provider: LLMProvider | None
) -> AnalysisResult:
    url = engine.url.set(drivername="postgresql").render_as_string(hide_password=False)
    async with await AsyncConnection.connect(
        url, autocommit=True, prepare_threshold=0, row_factory=dict_row
    ) as connection:
        await connection.execute(f"CREATE SCHEMA IF NOT EXISTS {CHECKPOINT_SCHEMA}")
        await connection.execute(f"SET search_path TO {CHECKPOINT_SCHEMA}")
        checkpointer = AsyncPostgresSaver(connection)
        await checkpointer.setup()
        with Session(engine) as session:
            repository = FindingRepository(session)

            def load(project: UUID) -> Snapshot:
                return repository.snapshot(project)

            graph = build_graph(load, repository.save_analysis, provider, checkpointer)
            result = await run_analysis(graph, project_id, str(run_id))
        # Conclusa l'analisi, una nuova sulla stessa run deve ripartire da capo.
        await checkpointer.adelete_thread(str(run_id))
        return result
