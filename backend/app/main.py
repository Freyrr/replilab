import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.dependencies import get_resolver, require_user
from app.api.routes import auth, discovery, health, model, projects
from app.core.config import APP_VERSION, get_settings
from app.core.errors import register_error_handlers
from app.core.i18n import LanguageMiddleware
from app.core.logging import configure_logging
from app.domain.auth.service import AuthService, AuthUnavailable
from app.persistence.database import get_engine
from app.persistence.repositories.auth import AuthRepository

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    configure_logging(get_settings().log_level)
    get_resolver()  # una configurazione errata deve bloccare l'avvio
    try:
        with Session(get_engine()) as session:
            AuthService(AuthRepository(session), get_settings()).sync_configured_admin()
    except AuthUnavailable:
        pass
    except SQLAlchemyError:
        logger.warning("bootstrap dell'autenticazione rimandato", exc_info=True)
    yield


app = FastAPI(title="Replilab API", version=APP_VERSION, lifespan=lifespan)
# Difesa in profondità contro il DNS rebinding: accettiamo solo richieste
# indirizzate a questo computer, oltre al controllo della sessione.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
app.add_middleware(LanguageMiddleware)
register_error_handlers(app)
app.include_router(health.router, prefix="/api/v1")
app.include_router(auth.router, prefix="/api/v1")
protected = [Depends(require_user)]
app.include_router(projects.router, prefix="/api/v1", dependencies=protected)
app.include_router(discovery.router, prefix="/api/v1", dependencies=protected)
app.include_router(model.router, prefix="/api/v1", dependencies=protected)
