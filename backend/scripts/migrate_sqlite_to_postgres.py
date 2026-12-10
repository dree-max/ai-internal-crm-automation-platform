"""Copy all CRM data from the local SQLite database into PostgreSQL.

Usage (from the ``backend`` directory):

    .\\.venv\\Scripts\\python.exe scripts\\migrate_sqlite_to_postgres.py ^
        --target-url "postgresql+psycopg://crm:password@localhost:5432/crm"

``--target-url`` defaults to the ``DATABASE_URL`` setting / environment.
The target database must be empty (no CRM tables with rows) — the script
aborts rather than merging into a populated database. Row ids are preserved,
and PostgreSQL sequences are advanced past the copied ids so new records
don't collide with existing primary keys.

Typical flow for a fresh PostgreSQL instance:

    1. createdb / point DATABASE_URL at the new PostgreSQL database
    2. python scripts\\migrate_sqlite_to_postgres.py --target-url <url>
    3. set DATABASE_URL=<url> in backend/.env and restart the backend
"""

import argparse
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import create_engine, func, insert, inspect, select, text  # noqa: E402

from app import models  # noqa: E402,F401  (import registers all tables)
from app.config import settings  # noqa: E402
from app.database import Base  # noqa: E402


def _count(engine, table) -> int:
    with engine.connect() as connection:
        return int(connection.scalar(select(func.count()).select_from(table)) or 0)


def _reset_sequences(engine, tables) -> None:
    """Advance PostgreSQL id sequences past the copied max id per table."""
    if engine.dialect.name != "postgresql":
        return
    with engine.begin() as connection:
        for table in tables:
            if "id" not in table.columns:
                continue
            connection.execute(
                text(
                    f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                    f"COALESCE((SELECT MAX(id) FROM {table.name}), 0))"
                )
            )


def migrate(source_url: str, target_url: str) -> dict[str, int]:
    source = create_engine(source_url, future=True)
    target = create_engine(target_url, future=True)
    tables = list(Base.metadata.sorted_tables)

    existing = set(inspect(target).get_table_names())
    for table in tables:
        if table.name in existing and _count(target, table) > 0:
            raise SystemExit(
                f"Target database already contains rows in '{table.name}'. "
                "Refusing to merge into a populated database; point "
                "--target-url at an empty PostgreSQL database."
            )

    Base.metadata.create_all(target)

    counts: dict[str, int] = {}
    with source.connect() as source_conn, target.begin() as target_conn:
        for table in tables:
            rows = [dict(row) for row in source_conn.execute(select(table)).mappings()]
            if rows:
                target_conn.execute(insert(table), rows)
            counts[table.name] = len(rows)

    _reset_sequences(target, tables)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        default=str(BACKEND_DIR / "crm_automation.db"),
        help="Path to the source SQLite database file (default: backend/crm_automation.db).",
    )
    parser.add_argument(
        "--target-url",
        default=os.environ.get("DATABASE_URL") or settings.database_url,
        help="Target database URL, e.g. postgresql+psycopg://user:pw@host:5432/crm.",
    )
    args = parser.parse_args()

    if args.target_url.startswith("sqlite"):
        raise SystemExit("--target-url must point at PostgreSQL, not SQLite.")

    counts = migrate(f"sqlite:///{args.source}", args.target_url)
    total = sum(counts.values())
    for table_name, copied in counts.items():
        print(f"  {table_name}: {copied} row(s)")
    print(f"Done. Copied {total} row(s) into the target database.")


if __name__ == "__main__":
    main()
