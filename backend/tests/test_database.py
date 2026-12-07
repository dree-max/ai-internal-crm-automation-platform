import pytest
from sqlalchemy import create_engine

from app.database import get_db
from app.migrations import _default_literal, init_db
from app.models import Lead


def test_get_db_yields_and_closes_a_session():
    generator = get_db()
    session = next(generator)
    assert session is not None
    with pytest.raises(StopIteration):
        next(generator)


def test_init_db_handles_in_memory_databases():
    engine = create_engine("sqlite:///:memory:", future=True)
    result = init_db(engine)
    assert result["mode"] == "memory_create_all"
    from sqlalchemy import inspect

    assert Lead.__table__.name in set(inspect(engine).get_table_names())


def test_default_literal_renders_scalars_only():
    assert _default_literal(Lead.__table__.c.id) is None
    assert _default_literal(Lead.__table__.c.source) == "'inbound'"
    assert _default_literal(Lead.__table__.c.stage) == "'new_lead'"
    assert _default_literal(Lead.__table__.c.estimated_value) == "0.0"
    assert _default_literal(Lead.__table__.c.owner) == "'unassigned'"


def test_init_db_rejects_unreachable_directory(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'sub' / 'x.db'}", future=True)
    # SQLite cannot create a parent directory that does not exist.
    with pytest.raises(Exception):
        init_db(engine)
