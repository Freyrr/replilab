from alembic import context

from app.core.config import get_settings
from app.persistence.database import build_engine
from app.persistence.models import Base

# I test passano un URL esplicito, per non toccare mai il database di sviluppo.
url = context.config.attributes.get("url") or get_settings().database_url.get_secret_value()

engine = build_engine(url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
