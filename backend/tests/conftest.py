from collections.abc import Iterator
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, make_url, text

from app.api.dependencies import get_login_throttle
from app.core.config import get_settings
from tests.auth_helpers import TEST_ADMIN_PASSWORD, TEST_ADMIN_USERNAME
from tests.lab import lab

__all__ = ["lab"]


@pytest.fixture(autouse=True)
def admin_credentials(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("REPLILAB_ADMIN_USERNAME", TEST_ADMIN_USERNAME)
    monkeypatch.setenv("REPLILAB_ADMIN_PASSWORD", TEST_ADMIN_PASSWORD)
    get_settings.cache_clear()
    get_login_throttle.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def temporary_database() -> Iterator[str]:
    """Database temporaneo dedicato, mai quello di sviluppo."""
    name = f"replilab_test_{uuid4().hex}"
    base = make_url(get_settings().database_url.get_secret_value())
    admin = create_engine(base, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        yield base.set(database=name).render_as_string(hide_password=False)
    finally:
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()
