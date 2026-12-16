from logging.config import fileConfig
import os

from dotenv import load_dotenv
from sqlalchemy import engine_from_config
from sqlalchemy import pool

from alembic import context

import app.models  # noqa: F401
from app.db.database import Base

# Загружаем переменные из .env
load_dotenv()

# Alembic Config object
config = context.config

# Настройка логирования
if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# Получаем URL базы данных для Alembic
DATABASE_URL = os.getenv("ALEMBIC_DATABASE_URL")

if not DATABASE_URL:
    raise ValueError(
        "ALEMBIC_DATABASE_URL не найден в .env"
    )

# Передаём URL в Alembic
config.set_main_option(
    "sqlalchemy.url",
    DATABASE_URL
)


# Metadata всех SQLAlchemy-моделей
target_metadata = Base.metadata


def include_object(obj, name, type_, reflected, compare_to):
    # Alembic не умеет сравнивать индексы по выражению и видит изменение всегда.
    if type_ == "index" and name == "uq_sync_runs_single_active":
        return False
    # PostgreSQL search internals are migration-owned, not ORM attributes.
    if reflected and compare_to is None:
        if type_ == "column" and name == "search_vector" and obj.table.name in {"events", "news"}:
            return False
        if type_ == "index" and name in {"ix_events_search_vector", "ix_news_search_vector"}:
            return False
    return True


def run_migrations_offline() -> None:
    """Run migrations in offline mode."""

    url = config.get_main_option("sqlalchemy.url")

    context.configure(
        url=url,
        target_metadata=target_metadata,
        include_object=include_object,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in online mode."""

    connectable = engine_from_config(
        config.get_section(
            config.config_ini_section
        ),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
