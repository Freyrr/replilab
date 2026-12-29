import logging

from fastapi import APIRouter, HTTPException, Request, Response, status

from app.api.dependencies import SESSION_COOKIE, AuthContextDep, AuthServiceDep, LoginThrottleDep
from app.domain.auth.service import SESSION_DURATION, AuthUnavailable, csrf_token
from app.schemas.auth import AuthSessionRead, LoginInput

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])


def session_read(username: str, role: str, token: str) -> AuthSessionRead:
    return AuthSessionRead(username=username, role=role, csrf_token=csrf_token(token))


@router.post("/login", response_model=AuthSessionRead)
def login(
    data: LoginInput,
    request: Request,
    response: Response,
    service: AuthServiceDep,
    throttle: LoginThrottleDep,
) -> AuthSessionRead:
    if wait := throttle.acquire():
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Troppi tentativi. Riprova tra {wait} secondi.",
            headers={"Retry-After": str(wait)},
        )
    try:
        result = service.authenticate(data.username, data.password)
    except AuthUnavailable as error:
        throttle.reset()  # nessuna password è stata verificata
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Autenticazione non configurata: imposta REPLILAB_ADMIN_PASSWORD",
        ) from error
    if result is None:
        logger.warning("Accesso rifiutato: credenziali non valide")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Credenziali non valide")
    throttle.reset()
    user, token = result
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_DURATION.total_seconds()),
        path="/",
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return session_read(user.username, user.role, token)


@router.get("/me", response_model=AuthSessionRead)
def me(context: AuthContextDep, response: Response) -> AuthSessionRead:
    response.headers["Cache-Control"] = "no-store"
    return session_read(context.user.username, context.user.role, context.token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(context: AuthContextDep, response: Response, service: AuthServiceDep) -> None:
    service.logout(context.token)
    response.delete_cookie(SESSION_COOKIE, path="/")
