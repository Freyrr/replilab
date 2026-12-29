"""Processo separato che esegue le discovery in coda, una alla volta."""

import asyncio
import logging
import time
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.api.dependencies import get_artifacts, get_resolver, get_secret_box
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.domain.discovery.runner import RunExecutor
from app.domain.retention.service import RetentionService
from app.orchestration.synthesis import analyze_project, forget_analyses
from app.persistence.database import get_engine
from app.persistence.repositories.discovery import DiscoveryRepository
from app.persistence.repositories.retention import RetentionRepository
from app.services.llm.provider import OllamaProvider

logger = logging.getLogger(__name__)
HEARTBEAT = 10
STALE_AFTER = timedelta(seconds=60)
CLEAN_EVERY = 3600


async def synthesize(project_id: UUID, run_id: UUID) -> list[str]:
    settings = get_settings()
    provider = (
        OllamaProvider(settings.llm_base_url, settings.llm_model) if settings.llm_model else None
    )
    result = await analyze_project(get_engine(), project_id, run_id, provider)
    return result.warnings


async def _heartbeat(run_id: UUID) -> None:
    while True:
        await asyncio.sleep(HEARTBEAT)
        with Session(get_engine()) as session:
            DiscoveryRepository(session).heartbeat(run_id)


async def work_once() -> bool:
    """Esegue una run, se ce n'è una. Restituisce False quando la coda è vuota."""
    with Session(get_engine(), expire_on_commit=False) as session:
        repository = DiscoveryRepository(session)
        run = repository.claim(STALE_AFTER)
        if run is None:
            return False
        logger.info("Discovery avviata", extra={"run_id": str(run.id)})
        beat = asyncio.create_task(_heartbeat(run.id))
        try:
            await RunExecutor(
                repository, run, get_resolver(), get_artifacts(), get_secret_box(), synthesize
            ).execute()
        finally:
            beat.cancel()
        logger.info("Discovery ferma", extra={"run_id": str(run.id), "status": run.status})
        return True


async def clean_expired() -> None:
    """Elimina i dati scaduti. Gira tra una discovery e l'altra, mai durante."""
    engine = get_engine()
    with Session(engine) as session:
        service = RetentionService(RetentionRepository(session), get_artifacts())
        expired = service.sweep(datetime.now(UTC))
    for item in expired:
        logger.info(
            "Dati scaduti eliminati",
            extra={
                "project_id": str(item.project_id),
                "runs": len(item.runs),
                "blueprints": item.blueprints,
            },
        )
        try:
            forget_analyses(engine, item.runs)
            if item.model_changed:
                await synthesize(item.project_id, uuid4())
        except Exception:
            # I dati sono già eliminati: il modello si aggiorna alla prossima discovery.
            logger.exception("Modello non ricalcolato", extra={"project_id": str(item.project_id)})


async def main() -> None:
    configure_logging(get_settings().log_level)
    get_resolver()
    logger.info("Worker pronto")
    next_cleaning = 0.0
    while True:
        try:
            if time.monotonic() >= next_cleaning:
                next_cleaning = time.monotonic() + CLEAN_EVERY
                await clean_expired()
            worked = await work_once()
        except Exception:
            logger.exception("Errore del worker")
            worked = False
        if not worked:
            await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(main())
