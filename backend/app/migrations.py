"""Schema lifecycle: Alembic for fresh databases, safe adoption for existing ones.

``init_db`` has two paths:

1. Database already tracked by Alembic -> ``upgrade head``.
2. Database without ``alembic_version`` (fresh, or the pre-migration MVP) ->
   ``create_all`` for missing tables, additive ``ALTER TABLE`` for missing
   columns, then ``stamp head`` so future migrations apply cleanly.

Path 2 is what makes this deployable onto the existing SQLite file without a
rebuild, and mirrors how you would adopt Alembic on a live PostgreSQL instance.
"""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.schema import CreateColumn

from app.database import Base, engine as default_engine

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _alembic_config(url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    config.attributes["configure_logger"] = False
    config.attributes["sqlalchemy_url"] = url
    return config


def _default_literal(column) -> str | None:
    default = getattr(column, "default", None)
    if default is None or not getattr(default, "is_scalar", False):
        return None
    value = default.arg
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    return None


def _add_missing_columns(engine: Engine) -> list[str]:
    """Additive, non-destructive column backfill for legacy databases."""
    added: list[str] = []
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    for table in Base.metadata.sorted_tables:
        if table.name not in existing_tables:
            continue
        existing_columns = {column["name"] for column in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in existing_columns:
                continue

            ddl = str(CreateColumn(column).compile(dialect=engine.dialect))
            literal = _default_literal(column)
            if "NOT NULL" in ddl:
                if literal is None:
                    # Cannot backfill a required column safely; add it nullable.
                    ddl = ddl.replace(" NOT NULL", "")
                else:
                    ddl = f"{ddl} DEFAULT {literal}"
            with engine.begin() as connection:
                connection.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN {ddl}'))
            added.append(f"{table.name}.{column.name}")

    return added


def init_db(engine: Engine | None = None) -> dict:
    """Bring the database up to the current schema. Idempotent."""
    target = engine or default_engine
    # ``str(engine.url)`` percent-encodes Windows paths, which ConfigParser rejects.
    if target.dialect.name == "sqlite":
        database = target.url.database or ""
        if database == ":memory:" or ":memory:" in database:
            Base.metadata.create_all(target)
            return {"mode": "memory_create_all", "columns_added": []}
        url = f"sqlite:///{database}"
    else:
        url = target.url.render_as_string(hide_password=False)

    inspector = inspect(target)
    tables = set(inspector.get_table_names())
    config = _alembic_config(url)

    if "alembic_version" in tables:
        command.upgrade(config, "head")
        return {"mode": "upgrade", "columns_added": []}

    Base.metadata.create_all(target)
    added = _add_missing_columns(target)
    command.stamp(config, "head")
    logger.info("Adopted existing database and stamped Alembic head (%s columns added)", len(added))
    return {"mode": "adopted", "columns_added": added}
