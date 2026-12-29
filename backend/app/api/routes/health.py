import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.persistence.database import get_engine, migrations_are_current

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["health"])


class Liveness(BaseModel):
    status: Literal["ok"] = "ok"


class Readiness(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["ok", "unavailable"]
    migrations: Literal["ok", "pending", "unknown"]


@router.get("/live")
def live() -> Liveness:
    return Liveness()


@router.get("/ready", responses={503: {"model": Readiness}})
def ready(response: Response, engine: Annotated[Engine, Depends(get_engine)]) -> Readiness:
    try:
        current = migrations_are_current(engine)
    except SQLAlchemyError:
        logger.exception("Database non raggiungibile")
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Readiness(status="degraded", database="unavailable", migrations="unknown")
    if not current:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Readiness(status="degraded", database="ok", migrations="pending")
    return Readiness(status="ok", database="ok", migrations="ok")
