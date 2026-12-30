from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.persistence.database import Base

__all__ = [
    "ApiObservation",
    "AuthSession",
    "Base",
    "BlueprintVersion",
    "Comparison",
    "CrawlItem",
    "DiscoveryRun",
    "Evidence",
    "Finding",
    "Page",
    "Project",
    "ReadRequest",
    "Relation",
    "Review",
    "Target",
    "User",
    "UserAction",
]

Json = dict[str, Any]


def _project_id() -> Mapped[UUID]:
    return mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)


def _run_id() -> Mapped[UUID]:
    return mapped_column(ForeignKey("discovery_runs.id", ondelete="CASCADE"), index=True)


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(String(2000), default="")
    # Finché è falso nessuna azione con effetti può essere approvata.
    writes_enabled: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    # Vuoto: i dati raccolti restano finché qualcuno non li elimina.
    retention_days: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    targets: Mapped[list["Target"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Target.created_at",
        lazy="selectin",
    )


class Target(Base):
    """Origine che l'utente ha dichiarato di essere autorizzato ad analizzare."""

    __tablename__ = "targets"
    __table_args__ = (UniqueConstraint("project_id", "origin"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    origin: Mapped[str] = mapped_column(String(300))
    start_url: Mapped[str] = mapped_column(String(2000))
    authorization_note: Mapped[str] = mapped_column(String(500))
    private_exception: Mapped[bool]
    # "source" è l'applicazione analizzata, "reconstruction" la sua reimplementazione.
    purpose: Mapped[str] = mapped_column(String(20), default="source", server_default="source")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    project: Mapped[Project] = relationship(back_populates="targets")


class ReadRequest(Base):
    """POST vista bloccata all'apertura di una pagina, che una persona può dichiarare lettura."""

    __tablename__ = "read_requests"
    __table_args__ = (UniqueConstraint("project_id", "url"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = _project_id()
    # Origine e percorso esatti, senza parametri.
    url: Mapped[str] = mapped_column(Text)
    page_url: Mapped[str] = mapped_column(Text)
    # Partita aprendo una riga di quella pagina, non aprendo la pagina.
    from_row: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    approved: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    # Ogni approvazione e revoca, con data e autore.
    history: Mapped[list[Json]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )
    created_at: Mapped[datetime] = _now()


class User(Base):
    """Account della piattaforma. Nell'MVP ne esiste uno solo, con ruolo admin."""

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(30), default="admin", server_default="admin")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    disabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sessions: Mapped[list["AuthSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class AuthSession(Base):
    """Sessione browser. Nel database c'è solo l'impronta del token nel cookie."""

    __tablename__ = "auth_sessions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user: Mapped[User] = relationship(back_populates="sessions", lazy="joined")


class DiscoveryRun(Base):
    __tablename__ = "discovery_runs"
    __table_args__ = (
        Index(
            "uq_discovery_runs_active",
            "project_id",
            unique=True,
            postgresql_where=text(
                "status IN ('created','queued','running','waiting_for_human','synthesizing',"
                "'paused')"
            ),
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = _project_id()
    target_id: Mapped[UUID | None] = mapped_column(ForeignKey("targets.id", ondelete="SET NULL"))
    target_origin: Mapped[str] = mapped_column(String(300))
    target_purpose: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(30), default="queued")
    role_label: Mapped[str] = mapped_column(String(60), default="")
    limits: Mapped[Json] = mapped_column(JSONB)
    versions: Mapped[Json] = mapped_column(JSONB, default=dict)
    stop_request: Mapped[str | None] = mapped_column(String(10))
    human_request: Mapped[Json | None] = mapped_column(JSONB(none_as_null=True))
    human_input: Mapped[bytes | None] = mapped_column(LargeBinary)
    session_state: Mapped[bytes | None] = mapped_column(LargeBinary)
    login_skipped: Mapped[bool] = mapped_column(default=False)
    active_seconds: Mapped[float] = mapped_column(default=0)
    gaps: Mapped[list[str]] = mapped_column(JSONB, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CrawlItem(Base):
    """Coda persistente: è ciò che rende una run sospendibile e riprendibile."""

    __tablename__ = "crawl_items"
    __table_args__ = (UniqueConstraint("run_id", "url"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[UUID] = _run_id()
    url: Mapped[str] = mapped_column(Text)
    depth: Mapped[int]
    status: Mapped[str] = mapped_column(String(20), default="pending")
    detail: Mapped[str | None] = mapped_column(Text)
    login_required: Mapped[bool] = mapped_column(default=False)


class Page(Base):
    """Pagina vista da un ruolo: dopo l'accesso la stessa può offrire altri comandi."""

    __tablename__ = "pages"
    __table_args__ = (UniqueConstraint("run_id", "url", "authenticated"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = _project_id()
    run_id: Mapped[UUID] = _run_id()
    url: Mapped[str] = mapped_column(Text)
    template: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    heading: Mapped[str] = mapped_column(Text)
    status_code: Mapped[int]
    depth: Mapped[int]
    authenticated: Mapped[bool]
    login_required: Mapped[bool] = mapped_column(default=False)
    components: Mapped[Json] = mapped_column(JSONB)
    facts: Mapped[Json] = mapped_column(JSONB)
    style: Mapped[Json] = mapped_column(JSONB)
    explored: Mapped[bool] = mapped_column(default=False)
    observed_at: Mapped[datetime] = _now()
    evidence: Mapped[list["Evidence"]] = relationship(
        back_populates="page", order_by="Evidence.observed_at", lazy="selectin"
    )


class UserAction(Base):
    __tablename__ = "user_actions"
    __table_args__ = (UniqueConstraint("run_id", "key"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = _project_id()
    run_id: Mapped[UUID] = _run_id()
    page_id: Mapped[UUID] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(20))
    label: Mapped[str] = mapped_column(Text)
    page_url: Mapped[str] = mapped_column(Text)
    selector: Mapped[str] = mapped_column(Text)
    form_selector: Mapped[str | None] = mapped_column(Text)
    method: Mapped[str] = mapped_column(String(10))
    endpoint: Mapped[str] = mapped_column(Text)
    fields: Mapped[list[Json]] = mapped_column(JSONB, default=list)
    submit: Mapped[Json] = mapped_column(JSONB, default=dict)
    # candidate, approved, running, done, blocked, failed, dismissed
    status: Mapped[str] = mapped_column(String(20), default="candidate")
    input: Mapped[bytes | None] = mapped_column(LargeBinary)
    result: Mapped[Json] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = _now()
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ApiObservation(Base):
    __tablename__ = "api_observations"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = _project_id()
    run_id: Mapped[UUID] = _run_id()
    page_id: Mapped[UUID | None] = mapped_column(ForeignKey("pages.id", ondelete="CASCADE"))
    action_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("user_actions.id", ondelete="CASCADE")
    )
    evidence_id: Mapped[UUID] = mapped_column(ForeignKey("evidence.id", ondelete="CASCADE"))
    method: Mapped[str] = mapped_column(String(10))
    path: Mapped[str] = mapped_column(Text)
    template: Mapped[str] = mapped_column(Text)
    query: Mapped[Json] = mapped_column(JSONB)
    status_code: Mapped[int]
    content_type: Mapped[str] = mapped_column(Text)
    authenticated: Mapped[bool]
    # POST ammessa perché una persona l'ha dichiarata di sola lettura.
    declared_read: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    request_content_type: Mapped[str] = mapped_column(Text, server_default="")
    request_schema: Mapped[Json | None] = mapped_column(JSONB(none_as_null=True))
    response_schema: Mapped[Json | None] = mapped_column(JSONB(none_as_null=True))
    # Campi e riferimenti che la risposta descrive da sé.
    declared_models: Mapped[list[Json]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    request_sample: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    response_sample: Mapped[Any | None] = mapped_column(JSONB(none_as_null=True))
    observed_at: Mapped[datetime] = _now()


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = _project_id()
    run_id: Mapped[UUID] = _run_id()
    page_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("pages.id", ondelete="CASCADE"), index=True
    )
    action_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("user_actions.id", ondelete="CASCADE")
    )
    evidence_type: Mapped[str] = mapped_column(String(40))
    source_url: Mapped[str] = mapped_column(Text)
    artifact_uri: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    excerpt: Mapped[str] = mapped_column(Text, default="")
    details: Mapped[Json] = mapped_column(JSONB, default=dict)
    capture_method: Mapped[str] = mapped_column(String(60))
    sensitivity_level: Mapped[str] = mapped_column(String(20))
    observed_at: Mapped[datetime] = _now()
    page: Mapped[Page | None] = relationship(back_populates="evidence")


class Finding(Base):
    __tablename__ = "findings"
    __table_args__ = (UniqueConstraint("project_id", "kind", "key"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = _project_id()
    kind: Mapped[str] = mapped_column(String(30))
    key: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    # Ultimo stato proposto dall'analisi: serve per riaprire una revisione.
    derived_status: Mapped[str] = mapped_column(String(20))
    edited: Mapped[bool] = mapped_column(default=False)
    needs_review: Mapped[bool] = mapped_column(default=True)
    version: Mapped[int] = mapped_column(default=1)
    evidence: Mapped[list[str]] = mapped_column(JSONB)
    attributes: Mapped[Json] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Relation(Base):
    __tablename__ = "relations"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = _project_id()
    type: Mapped[str] = mapped_column(String(50))
    source_id: Mapped[UUID] = mapped_column(ForeignKey("findings.id", ondelete="CASCADE"))
    target_id: Mapped[UUID] = mapped_column(ForeignKey("findings.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20))
    evidence: Mapped[list[str]] = mapped_column(JSONB)
    attributes: Mapped[Json] = mapped_column(JSONB)


class Review(Base):
    """Registro delle decisioni umane: si aggiunge soltanto."""

    __tablename__ = "reviews"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = _project_id()
    finding_id: Mapped[UUID] = mapped_column(ForeignKey("findings.id", ondelete="CASCADE"))
    finding_version: Mapped[int]
    decision: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(Text)
    changes: Mapped[Json] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _now()


class BlueprintVersion(Base):
    __tablename__ = "blueprint_versions"
    __table_args__ = (UniqueConstraint("project_id", "number"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = _project_id()
    number: Mapped[int]
    schema_version: Mapped[str] = mapped_column(String(10))
    artifact_uri: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    valid: Mapped[bool]
    problems: Mapped[list[str]] = mapped_column(JSONB)
    summary: Mapped[Json] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _now()


class Comparison(Base):
    __tablename__ = "comparisons"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = _project_id()
    source_run_id: Mapped[UUID] = _run_id()
    reconstruction_run_id: Mapped[UUID] = _run_id()
    metrics: Mapped[Json] = mapped_column(JSONB)
    warnings: Mapped[list[str]] = mapped_column(JSONB)
    checks: Mapped[list[Json]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = _now()
