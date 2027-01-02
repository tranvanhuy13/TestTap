"""Shared test database helpers for PostgreSQL (Neon/CI) and MySQL QA runs."""
from contextlib import contextmanager
import os

from sqlalchemy import delete, text

from app.db.database import Base, database, normalize_database_url
from app.db.migrations import migrate


def test_database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "TEST_DATABASE_URL is required; point it to a dedicated disposable "
            "PostgreSQL (Neon/local) or MySQL test database."
        )
    return normalize_database_url(url)


def clean_all_rows(engine) -> None:
    """Remove all rows across mapped tables in reverse foreign-key order."""
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(delete(table))


def open_test_database(*, clean: bool = False):
    engine, factory = database(test_database_url())
    migrate(engine)
    if clean:
        clean_all_rows(engine)
    return engine, factory


def float_sql_type(engine) -> str:
    return "DOUBLE PRECISION" if engine.dialect.name == "postgresql" else "DOUBLE"


@contextmanager
def isolated_schema_database():
    """Yield a fresh schema-less test database and restore full migrated schema on exit."""
    engine, factory = database(test_database_url())
    try:
        Base.metadata.drop_all(engine)
        yield engine, factory
    finally:
        with engine.begin() as connection:
            connection.execute(text("DROP TABLE IF EXISTS attempts_legacy"))
        Base.metadata.drop_all(engine)
        migrate(engine)
        engine.dispose()
