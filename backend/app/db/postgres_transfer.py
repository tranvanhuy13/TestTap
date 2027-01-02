"""Copy a verified read-only SQLite snapshot into an empty PostgreSQL (Neon) database."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import sqlite3

from sqlalchemy import create_engine, inspect, select, text

from .database import Base, database, is_postgres_url, normalize_database_url
from .migrations import migrate


def _serialize_cell(value):
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"__bytes_b64__": base64.b64encode(bytes(value)).decode("ascii")}
    return value


def fingerprint(connection, table, names):
    digest = hashlib.sha256()
    rows = []
    query = select(*(table.c[name] for name in names)).order_by(*table.primary_key.columns)
    for row in connection.execute(query).mappings():
        normalized = {key: _serialize_cell(value) for key, value in dict(row).items()}
        canonical = json.dumps(
            normalized,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        rows.append(hashlib.sha256(canonical).digest())
    # SQLite and PostgreSQL may sort string primary keys differently (collation).
    for row_hash in sorted(rows):
        digest.update(row_hash)
    return {"rows": len(rows), "sha256": digest.hexdigest()}


def copy_snapshot(source, target):
    """Copy all mapped tables from a read-only source connection into an empty target engine."""
    schema = inspect(source)
    known = set(Base.metadata.tables)
    source_tables = {name for name in schema.get_table_names() if not name.startswith("sqlite_")}
    extra = source_tables - known
    if extra:
        raise ValueError("Source contains unmapped tables; migration stopped")

    report = {}
    with target.begin() as destination:
        for table in Base.metadata.sorted_tables:
            existing = destination.execute(select(table.primary_key.columns[0]).limit(1)).first()
            if existing is not None:
                raise RuntimeError("Target database is not empty; refusing to overwrite or duplicate rows")

        for table in Base.metadata.sorted_tables:
            if table.name not in source_tables:
                report[table.name] = {"rows": 0, "new_table": True}
                continue
            names = [column["name"] for column in schema.get_columns(table.name)]
            if set(names) - set(table.columns.keys()):
                raise ValueError("Source contains unmapped columns; migration stopped")
            for column in table.columns:
                if column.name not in names and not column.nullable and column.default is None:
                    raise ValueError("Source lacks a required column; migration stopped")
            query = select(*(table.c[name] for name in names)).order_by(*table.primary_key.columns)
            result = source.execute(query).mappings()
            while batch := result.fetchmany(200):
                destination.execute(table.insert(), [dict(row) for row in batch])
            expected = fingerprint(source, table, names)
            if fingerprint(destination, table, names) != expected:
                raise ValueError("Data verification failed; target transaction rolled back")
            report[table.name] = expected
    return report


def _open_readonly_sqlite(source_path: Path):
    resolved = source_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError("SQLite source file does not exist")
    uri = f"file:{resolved.as_posix()}?mode=ro"

    def connect():
        conn = sqlite3.connect(uri, uri=True, timeout=30)
        conn.execute("PRAGMA query_only=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        return conn

    return create_engine("sqlite://", creator=connect, hide_parameters=True)


def transfer_sqlite_to_postgres(source_path: Path | str, target_url: str):
    """Migrate a verified offline SQLite file into an empty PostgreSQL/Neon database."""
    if not is_postgres_url(target_url):
        raise ValueError("Target must be a PostgreSQL (Neon) URL")
    normalized_target = normalize_database_url(target_url)
    source_engine = _open_readonly_sqlite(Path(source_path))
    target_engine, _ = database(normalized_target)
    try:
        with source_engine.connect() as source:
            if source.execute(text("PRAGMA integrity_check")).scalar() != "ok":
                raise ValueError("SQLite source integrity verification failed")
            if source.execute(text("PRAGMA foreign_key_check")).fetchall():
                raise ValueError("SQLite source foreign key verification failed")
            migrate(target_engine)
            return copy_snapshot(source, target_engine)
    finally:
        target_engine.dispose()
        source_engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Path to the offline SQLite snapshot file")
    parser.add_argument(
        "--target-env",
        default="POSTGRES_TARGET_URL",
        help="Environment variable containing the target PostgreSQL/Neon URL; never pass credentials as arguments",
    )
    args = parser.parse_args()
    try:
        target_url = os.environ[args.target_env]
        report = transfer_sqlite_to_postgres(args.source, target_url)
    except Exception as error:
        # DBAPI messages can contain credentials, SQL values or personal information.
        parser.exit(1, f"Transfer failed ({type(error).__name__}); target rolled back, source unchanged. Details hidden.\n")
    print(json.dumps({"verified": True, "tables": report}, indent=2))


if __name__ == "__main__":
    main()
