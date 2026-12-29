from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import TypeVar
from uuid import UUID

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.persistence.models import (
    ApiObservation,
    CrawlItem,
    DiscoveryRun,
    Evidence,
    Page,
    Project,
    ReadRequest,
    Target,
    UserAction,
)
from app.schemas.discovery import RunProgress

Row = TypeVar("Row", DiscoveryRun, Page, UserAction, Evidence, ApiObservation, CrawlItem)

_MAX_READ_REQUESTS = 200


class ActiveRunExists(Exception):
    pass


def _section(url: str, visited: set[str]) -> str:
    """La pagina già visitata più vicina, risalendo il percorso."""
    parent = url.partition("?")[0]
    while "/" in parent.partition("://")[2]:
        parent = parent.rpartition("/")[0]
        if parent in visited:
            return parent
    return parent


class DiscoveryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def commit(self) -> None:
        try:
            self._session.commit()
        except IntegrityError as error:
            self._session.rollback()
            if "uq_discovery_runs_active" in str(error.orig):
                raise ActiveRunExists from error
            raise

    def add(self, row: Row) -> Row:
        self._session.add(row)
        self._session.flush()
        return row

    def project(self, project_id: UUID) -> Project | None:
        return self._session.get(Project, project_id)

    def target(self, project_id: UUID, target_id: UUID) -> Target | None:
        return self._session.scalar(
            select(Target).where(Target.id == target_id, Target.project_id == project_id)
        )

    def origins(self, project_id: UUID, purpose: str) -> Sequence[str]:
        return self._session.scalars(
            select(Target.origin)
            .where(Target.project_id == project_id, Target.purpose == purpose)
            .order_by(Target.origin)
        ).all()

    def declared_reads(self, project_id: UUID) -> Sequence[str]:
        return self._session.scalars(
            select(ReadRequest.url).where(
                ReadRequest.project_id == project_id, ReadRequest.approved
            )
        ).all()

    def note_read_request(self, project_id: UUID, url: str, page_url: str, from_row: bool) -> None:
        """Aggiunge una richiesta all'elenco da valutare; il sito non può riempirlo."""
        count = select(func.count()).where(ReadRequest.project_id == project_id)
        if (self._session.scalar(count) or 0) >= _MAX_READ_REQUESTS:
            return
        self._session.execute(
            insert(ReadRequest)
            .values(project_id=project_id, url=url, page_url=page_url, from_row=from_row)
            .on_conflict_do_nothing(index_elements=["project_id", "url"])
        )

    # Run
    def create_run(self, run: DiscoveryRun, start_url: str) -> DiscoveryRun:
        self._session.add(run)
        try:
            self._session.flush()
        except IntegrityError as error:
            self._session.rollback()
            raise ActiveRunExists from error
        self._session.add(CrawlItem(run_id=run.id, url=start_url, depth=0))
        self._session.commit()
        return run

    def run(self, run_id: UUID, lock: bool = False) -> DiscoveryRun | None:
        query = select(DiscoveryRun).where(DiscoveryRun.id == run_id)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        return self._session.scalar(query)

    def runs(self, project_id: UUID) -> Sequence[DiscoveryRun]:
        return self._session.scalars(
            select(DiscoveryRun)
            .where(DiscoveryRun.project_id == project_id)
            .order_by(DiscoveryRun.created_at.desc())
        ).all()

    def claim(self, stale_after: timedelta) -> DiscoveryRun | None:
        """Prende la prossima run in coda, o una rimasta orfana di un worker fermato."""
        now = datetime.now(UTC)
        run = self._session.scalar(
            select(DiscoveryRun)
            .where(
                or_(
                    DiscoveryRun.status == "queued",
                    and_(
                        DiscoveryRun.status.in_(("running", "synthesizing")),
                        DiscoveryRun.heartbeat_at < now - stale_after,
                    ),
                )
            )
            .order_by(DiscoveryRun.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if run is not None:
            run.status, run.heartbeat_at, run.finished_at = "running", now, None
            # Di un'azione interrotta a metà non si conosce l'esito: mai rieseguirla.
            self._session.execute(
                update(UserAction)
                .where(UserAction.run_id == run.id, UserAction.status == "running")
                .values(status="failed", input=None, result={"error": "Interrotta: esito ignoto"})
            )
        self._session.commit()
        return run

    def heartbeat(self, run_id: UUID) -> None:
        """Salta il giro se la riga è occupata.

        Gira nello stesso thread dell'esplorazione: aspettare una modifica che questa
        non ha ancora confermato la fermerebbe per sempre.
        """
        free = (
            select(DiscoveryRun.id)
            .where(DiscoveryRun.id == run_id)
            .with_for_update(skip_locked=True)
        )
        self._session.execute(
            update(DiscoveryRun)
            .where(DiscoveryRun.id.in_(free))
            .values(heartbeat_at=datetime.now(UTC))
            .execution_options(synchronize_session=False)
        )
        self._session.commit()

    def refresh(self, run: DiscoveryRun) -> None:
        self._session.refresh(run)

    # Coda degli URL
    def enqueue(self, run_id: UUID, urls: dict[str, tuple[str, str | None]], depth: int) -> None:
        if urls:
            self._session.execute(
                insert(CrawlItem)
                .values(
                    [
                        {"run_id": run_id, "url": u, "depth": depth, "status": s, "detail": d}
                        for u, (s, d) in urls.items()
                    ]
                )
                .on_conflict_do_nothing(index_elements=["run_id", "url"])
            )

    def next_item(self, run_id: UUID) -> CrawlItem | None:
        """Prima le pagine più vicine alla partenza; a pari distanza, una sezione per volta.

        Senza turni la prima sezione con molti link userebbe tutto il limite di pagine.
        """
        items = self.items(run_id)
        pending = [item for item in items if item.status == "pending"]
        if not pending:
            return None
        visited = {item.url for item in items if item.status == "done"}
        used = Counter(_section(url, visited) for url in visited)
        return min(pending, key=lambda i: (i.depth, used[_section(i.url, visited)], i.id))

    def items(self, run_id: UUID) -> Sequence[CrawlItem]:
        return self._session.scalars(
            select(CrawlItem).where(CrawlItem.run_id == run_id).order_by(CrawlItem.id)
        ).all()

    def progress(self, run_id: UUID) -> RunProgress:
        statuses = self._session.scalars(select(CrawlItem.status).where(CrawlItem.run_id == run_id))
        return RunProgress(**Counter(statuses))

    # Pagine, azioni, evidenze
    def pages(self, project_id: UUID, run_id: UUID | None = None) -> Sequence[Page]:
        query = select(Page).where(Page.project_id == project_id)
        if run_id:
            query = query.where(Page.run_id == run_id)
        return self._session.scalars(query.order_by(Page.observed_at, Page.url)).all()

    def page_by_url(self, run_id: UUID, url: str) -> Page | None:
        """La versione vista dopo l'accesso, se c'è."""
        return self._session.scalar(
            select(Page)
            .where(Page.run_id == run_id, Page.url == url)
            .order_by(Page.authenticated.desc())
            .limit(1)
        )

    def page(self, page_id: UUID) -> Page | None:
        return self._session.get(Page, page_id)

    def unexplored_page(self, run_id: UUID) -> Page | None:
        return self._session.scalar(
            select(Page)
            .where(Page.run_id == run_id, Page.explored.is_(False))
            # Prima le pagine viste con la sessione, che offrono più comandi.
            .order_by(Page.authenticated.desc(), Page.depth, Page.url)
            .limit(1)
        )

    def actions(self, project_id: UUID, run_id: UUID | None = None) -> Sequence[UserAction]:
        query = select(UserAction).where(UserAction.project_id == project_id)
        if run_id:
            query = query.where(UserAction.run_id == run_id)
        return self._session.scalars(query.order_by(UserAction.created_at, UserAction.key)).all()

    def action(self, action_id: UUID, lock: bool = False) -> UserAction | None:
        query = select(UserAction).where(UserAction.id == action_id)
        return self._session.scalar(query.with_for_update() if lock else query)

    def approved_action(self, run_id: UUID) -> UserAction | None:
        return self._session.scalar(
            select(UserAction)
            .where(UserAction.run_id == run_id, UserAction.status == "approved")
            .order_by(UserAction.approved_at)
            .limit(1)
        )

    def evidence_list(self, project_id: UUID, run_id: UUID | None = None) -> Sequence[Evidence]:
        query = select(Evidence).where(Evidence.project_id == project_id)
        if run_id:
            query = query.where(Evidence.run_id == run_id)
        return self._session.scalars(query.order_by(Evidence.observed_at, Evidence.id)).all()

    def evidence(self, evidence_id: UUID) -> Evidence | None:
        return self._session.get(Evidence, evidence_id)

    def observations(self, project_id: UUID) -> Sequence[ApiObservation]:
        return self._session.scalars(
            select(ApiObservation)
            .where(ApiObservation.project_id == project_id)
            .order_by(ApiObservation.observed_at, ApiObservation.id)
        ).all()
