import os

from alembic import context
from app.config import database_url
from sqlalchemy import create_engine
from sqlalchemy.pool import NullPool

if os.environ.get("APP_ENV") not in {"development", "test"} or context.is_offline_mode():
    raise RuntimeError("Only local online migrations are enabled")

engine = create_engine(database_url(os.environ), poolclass=NullPool, hide_parameters=True)
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
