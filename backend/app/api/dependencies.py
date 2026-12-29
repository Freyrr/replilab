from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.domain.analysis.service import ModelService
from app.domain.auth.service import AuthContext, AuthService
from app.domain.discovery.service import DiscoveryService
from app.domain.projects.service import ProjectService
from app.persistence.database import get_session
from app.persistence.repositories.auth import AuthRepository
from app.persistence.repositories.discovery import DiscoveryRepository
from app.persistence.repositories.findings import FindingRepository
from app.persistence.repositories.projects import ProjectRepository
from app.services.artifacts import ArtifactStore
from app.services.crawler.resolver import OriginResolver
from app.services.secrets import SecretBox
from app.services.throttle import LoginThrottle


@lru_cache
def get_resolver() -> OriginResolver:
    configured = get_settings().private_origins.split(",")
    return OriginResolver(origin.strip() for origin in configured if origin.strip())


@lru_cache
def get_artifacts() -> ArtifactStore:
    return ArtifactStore(get_settings().artifacts_dir)


@lru_cache
def get_secret_box() -> SecretBox:
    return SecretBox(get_settings().secret_key_file)


def get_auth_service(session: Annotated[Session, Depends(get_session)]) -> AuthService:
    return AuthService(AuthRepository(session), get_settings())


@lru_cache
def get_login_throttle() -> LoginThrottle:
    return LoginThrottle()


LoginThrottleDep = Annotated[LoginThrottle, Depends(get_login_throttle)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
SESSION_COOKIE = "replilab_session"
CSRF_HEADER = "x-csrf-token"
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def require_user(request: Request, service: AuthServiceDep) -> AuthContext:
    token = request.cookies.get(SESSION_COOKIE)
    context = service.context(token) if token else None
    if context is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Accesso richiesto")
    if request.method not in _SAFE_METHODS and not service.valid_csrf(
        token or "", request.headers.get(CSRF_HEADER)
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Token CSRF mancante o non valido")
    return context


AuthContextDep = Annotated[AuthContext, Depends(require_user)]


ArtifactsDep = Annotated[ArtifactStore, Depends(get_artifacts)]


def get_project_service(
    session: Annotated[Session, Depends(get_session)],
    resolver: Annotated[OriginResolver, Depends(get_resolver)],
    artifacts: ArtifactsDep,
) -> ProjectService:
    return ProjectService(ProjectRepository(session), resolver, artifacts)


def get_discovery_service(
    session: Annotated[Session, Depends(get_session)],
    secrets: Annotated[SecretBox, Depends(get_secret_box)],
) -> DiscoveryService:
    return DiscoveryService(DiscoveryRepository(session), secrets)


DiscoveryServiceDep = Annotated[DiscoveryService, Depends(get_discovery_service)]


ProjectServiceDep = Annotated[ProjectService, Depends(get_project_service)]


def get_model_service(
    session: Annotated[Session, Depends(get_session)], artifacts: ArtifactsDep
) -> ModelService:
    return ModelService(FindingRepository(session), DiscoveryRepository(session), artifacts)


ModelServiceDep = Annotated[ModelService, Depends(get_model_service)]
