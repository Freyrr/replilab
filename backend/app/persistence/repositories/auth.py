from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.persistence.models import AuthSession, User


class AuthRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def user_by_username(self, username: str) -> User | None:
        return self._session.scalar(select(User).where(User.username == username))

    def add_user(self, user: User) -> User:
        self._session.add(user)
        self._session.flush()
        return user

    def session_by_hash(self, token_hash: str) -> AuthSession | None:
        return self._session.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash))

    def add_session(self, session: AuthSession) -> AuthSession:
        self._session.add(session)
        self._session.flush()
        return session

    def revoke_user_sessions(self, user_id: UUID, when: datetime) -> None:
        self._session.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=when)
        )

    def revoke_sessions_except_user(self, user_id: UUID, when: datetime) -> None:
        self._session.execute(
            update(AuthSession)
            .where(AuthSession.user_id != user_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=when)
        )

    def commit(self) -> None:
        self._session.commit()

    def rollback(self) -> None:
        self._session.rollback()
