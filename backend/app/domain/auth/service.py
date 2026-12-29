"""Autenticazione dell'amministratore locale e sessioni browser."""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.persistence.models import AuthSession, User
from app.persistence.repositories.auth import AuthRepository
from app.services.passwords import ITERATIONS, hash_password, verify_password

SESSION_DURATION = timedelta(hours=12)
MIN_ADMIN_PASSWORD_LENGTH = 12
MAX_ADMIN_USERNAME_LENGTH = 80
_TOUCH_AFTER = timedelta(minutes=1)
# Valore sintatticamente valido usato solo per impiegare lo stesso tempo quando il nome è errato.
_DUMMY_HASH = (
    f"pbkdf2_sha256${ITERATIONS}$AAAAAAAAAAAAAAAAAAAAAA==$"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
)


class AuthUnavailable(Exception):
    """La password amministratore non è configurata o non rispetta il minimo."""


@dataclass(frozen=True)
class AuthContext:
    user: User
    session: AuthSession
    token: str


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token(session_token: str) -> str:
    return hmac.new(session_token.encode(), b"replilab-csrf", hashlib.sha256).hexdigest()


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class AuthService:
    def __init__(self, repository: AuthRepository, settings: Settings) -> None:
        self._repository = repository
        self._settings = settings

    def _configured_credentials(self) -> tuple[str, str] | None:
        username = self._settings.admin_username.strip().lower()
        secret = self._settings.admin_password
        password = secret.get_secret_value() if secret is not None else ""
        if (
            not 0 < len(username) <= MAX_ADMIN_USERNAME_LENGTH
            or len(password) < MIN_ADMIN_PASSWORD_LENGTH
            or "\x00" in password
        ):
            return None
        return username, password

    def _sync_configured_admin(self) -> User:
        credentials = self._configured_credentials()
        if credentials is None:
            raise AuthUnavailable
        username, configured_password = credentials
        user = self._repository.user_by_username(username)
        if user is None:
            user = self._repository.add_user(
                User(
                    username=username,
                    password_hash=hash_password(configured_password),
                    role="admin",
                )
            )
            try:
                self._repository.commit()
            except IntegrityError:
                # Due prime richieste contemporanee: vince una, l'altra rilegge la stessa riga.
                self._repository.rollback()
                user = self._repository.user_by_username(username)
                if user is None:
                    raise
        elif not verify_password(configured_password, user.password_hash):
            # La password in .env è la fonte di bootstrap: cambiandola si ruota l'hash e
            # si chiudono le sessioni aperte con la credenziale precedente.
            user.password_hash = hash_password(configured_password)
            self._repository.revoke_user_sessions(user.id, datetime.now(UTC))
            self._repository.commit()
        return user

    def sync_configured_admin(self) -> None:
        user = self._sync_configured_admin()
        self._repository.revoke_sessions_except_user(user.id, datetime.now(UTC))
        self._repository.commit()

    def authenticate(self, username: str, password: str) -> tuple[User, str] | None:
        user = self._sync_configured_admin()
        same_user = user.username == username.strip().lower() and user.disabled_at is None
        encoded = user.password_hash if same_user else _DUMMY_HASH
        if not verify_password(password, encoded) or not same_user:
            return None

        token = secrets.token_urlsafe(32)
        now = datetime.now(UTC)
        self._repository.add_session(
            AuthSession(
                user_id=user.id,
                token_hash=token_hash(token),
                expires_at=now + SESSION_DURATION,
            )
        )
        self._repository.commit()
        return user, token

    def context(self, token: str) -> AuthContext | None:
        credentials = self._configured_credentials()
        if not 40 <= len(token) <= 100 or credentials is None:
            return None
        username, _ = credentials
        session = self._repository.session_by_hash(token_hash(token))
        if (
            session is None
            or session.revoked_at is not None
            or session.user.disabled_at is not None
            or session.user.username != username
        ):
            return None
        now = datetime.now(UTC)
        if _aware(session.expires_at) <= now:
            session.revoked_at = now
            self._repository.commit()
            return None
        if session.last_used_at is None or now - _aware(session.last_used_at) >= _TOUCH_AFTER:
            session.last_used_at = now
            self._repository.commit()
        return AuthContext(user=session.user, session=session, token=token)

    def valid_csrf(self, token: str, supplied: str | None) -> bool:
        # Si confrontano byte: `compare_digest` rifiuta le stringhe con caratteri non ASCII.
        return supplied is not None and secrets.compare_digest(
            csrf_token(token).encode(), supplied.encode()
        )

    def logout(self, token: str) -> None:
        session = self._repository.session_by_hash(token_hash(token))
        if session is not None and session.revoked_at is None:
            session.revoked_at = datetime.now(UTC)
            self._repository.commit()
