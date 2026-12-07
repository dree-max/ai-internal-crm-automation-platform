"""Schema lifecycle tests: fresh installs and adoption of the pre-Alembic MVP DB."""

from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app.migrations import init_db
from app.models import Lead

LEGACY_SCHEMA = """
CREATE TABLE leads (
    id INTEGER PRIMARY KEY,
    company_name VARCHAR(200) NOT NULL,
    contact_name VARCHAR(150) NOT NULL,
    contact_email VARCHAR(200) NOT NULL,
    source VARCHAR(100),
    stage VARCHAR(50),
    estimated_value NUMERIC(12, 2),
    owner VARCHAR(100),
    notes TEXT,
    created_at DATETIME,
    updated_at DATETIME
);
CREATE TABLE activities (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER,
    kind VARCHAR(50),
    summary TEXT NOT NULL,
    actor VARCHAR(100),
    created_at DATETIME
);
CREATE TABLE documents (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER,
    filename VARCHAR(255) NOT NULL,
    storage_path VARCHAR(500) NOT NULL,
    raw_text TEXT,
    status VARCHAR(50),
    extracted_data JSON,
    missing_details JSON,
    created_at DATETIME
);
CREATE TABLE proposals (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER,
    title VARCHAR(255) NOT NULL,
    template_name VARCHAR(100),
    status VARCHAR(50),
    content_markdown TEXT NOT NULL,
    created_at DATETIME,
    updated_at DATETIME
);
CREATE TABLE follow_ups (
    id INTEGER PRIMARY KEY,
    lead_id INTEGER,
    step_number INTEGER,
    channel VARCHAR(50),
    subject VARCHAR(255) NOT NULL,
    body TEXT NOT NULL,
    status VARCHAR(50),
    scheduled_for DATETIME NOT NULL,
    created_at DATETIME
);
CREATE TABLE workflow_runs (
    id INTEGER PRIMARY KEY,
    event_name VARCHAR(100),
    workflow_name VARCHAR(100),
    lead_id INTEGER,
    status VARCHAR(50),
    payload JSON,
    result JSON,
    created_at DATETIME
);
"""


def _legacy_engine(path: Path):
    engine = create_engine(f"sqlite:///{path}", future=True)
    with engine.begin() as connection:
        for statement in LEGACY_SCHEMA.split(";"):
            if statement.strip():
                connection.execute(text(statement))
        connection.execute(
            text(
                "INSERT INTO leads (company_name, contact_name, contact_email, stage, estimated_value)"
                " VALUES ('Legacy Co', 'Old Contact', 'old@example.com', 'qualified', 1234.0)"
            )
        )
    return engine


def test_fresh_database_is_created_and_stamped(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}", future=True)

    result = init_db(engine)
    assert result["mode"] == "adopted"

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert {"users", "leads", "documents", "proposals", "follow_ups", "invoices", "workflow_runs"} <= tables
    assert "alembic_version" in tables

    lead_columns = {column["name"] for column in inspector.get_columns("leads")}
    assert "owner_id" in lead_columns

    follow_up_columns = {column["name"] for column in inspector.get_columns("follow_ups")}
    assert {"sequence_key", "attempts", "last_error", "sent_at"} <= follow_up_columns


def test_legacy_database_is_adopted_without_data_loss(tmp_path: Path):
    engine = _legacy_engine(tmp_path / "legacy.db")
    result = init_db(engine)

    assert result["mode"] == "adopted"
    assert "users" in inspect(engine).get_table_names()
    assert "invoices" in inspect(engine).get_table_names()

    added = set(result["columns_added"])
    assert "leads.owner_id" in added
    assert "documents.error_message" in added
    assert "proposals.ai_generated" in added
    assert "follow_ups.sequence_key" in added
    assert "workflow_runs.duration_ms" in added

    session = sessionmaker(bind=engine)()
    try:
        lead = session.query(Lead).one()
        assert lead.company_name == "Legacy Co"
        assert lead.owner_id is None
        assert lead.stage == "qualified"
    finally:
        session.close()


def test_init_db_is_idempotent(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'idempotent.db'}", future=True)
    first = init_db(engine)
    second = init_db(engine)

    assert first["mode"] == "adopted"
    assert second["mode"] == "upgrade"

    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version
