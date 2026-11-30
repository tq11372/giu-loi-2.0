"""Alembic Migration Environment wired directly to `app.db.models.Base` & `DATABASE_URL`."""

from __future__ import annotations

from alembic import context
from app.db.models import Base, database_engine, normalize_database_url

config = context.config
target_metadata = Base.metadata


def _get_url() -> str:
    cli_url = config.get_main_option("sqlalchemy.url")
    if cli_url and cli_url != "sqlite:///./giu_loi.db":
        return normalize_database_url(cli_url)
    return normalize_database_url()


def run_migrations_offline() -> None:
    context.configure(
        url=_get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = database_engine(_get_url())
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
