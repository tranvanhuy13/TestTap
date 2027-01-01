"""Copy a read-only MySQL snapshot into a new, verified SQLite database."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import make_url

from .database import Base, database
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
        canonical = json.dumps(normalized, sort_keys=True, ensure_ascii=False,
                               separators=(",", ":"), allow_nan=False).encode("utf-8")
        rows.append(hashlib.sha256(canonical).digest())
    # MySQL and SQLite may sort string primary keys differently (collation).
    for row_hash in sorted(rows):
        digest.update(row_hash)
    return {"rows": len(rows), "sha256": digest.hexdigest()}


def copy_snapshot(source, target):
    """Source transaction must already be a consistent read-only snapshot."""
    schema = inspect(source)
    known = set(Base.metadata.tables)
    extra = set(schema.get_table_names()) - known
    if extra:
        raise ValueError("Source contains unmapped tables; migration stopped")
    report = {}
    with target.begin() as destination:
        for table in Base.metadata.sorted_tables:
            if not schema.has_table(table.name):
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
                raise ValueError("Data verification failed; destination not published")
            report[table.name] = expected
        if destination.execute(text("PRAGMA foreign_key_check")).fetchall():
            raise ValueError("Foreign key verification failed")
        if destination.execute(text("PRAGMA integrity_check")).scalar() != "ok":
            raise ValueError("SQLite integrity verification failed")
    return report


def transfer(source_url, destination):
    if make_url(source_url).drivername != "mysql+pymysql":
        raise ValueError("Source must be MySQL/PyMySQL")
    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError("Destination already exists; refusing to overwrite")
    destination.parent.mkdir(parents=True, exist_ok=True)
    source_engine = create_engine(source_url, hide_parameters=True, pool_pre_ping=True,
                                  connect_args={"connect_timeout": 10})
    handle, name = tempfile.mkstemp(prefix=".sqlite-transfer-", suffix=".sqlite", dir=destination.parent)
    os.close(handle)
    staging = Path(name)
    target, _ = database("sqlite:///" + staging.as_posix())
    try:
        migrate(target)
        with source_engine.connect() as source:
            if any(table.get("ENGINE", "").lower() != "innodb" for table in source.execute(text(
                    "SELECT ENGINE FROM information_schema.tables WHERE table_schema=DATABASE() "
                    "AND TABLE_TYPE='BASE TABLE'")).mappings()):
                raise ValueError("All source tables must use InnoDB for a consistent snapshot")
            source.rollback()
            source.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            source.exec_driver_sql("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
            report = copy_snapshot(source, target)
            source.rollback()
        target.dispose()
        # A hard link publishes exclusively and atomically, never replacing an existing DB.
        os.link(staging, destination)
        return report
    finally:
        target.dispose()
        source_engine.dispose()
        staging.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--source-env", default="MYSQL_SOURCE_URL",
                        help="Environment variable containing the source URL; never pass credentials as arguments")
    args = parser.parse_args()
    try:
        report = transfer(os.environ[args.source_env], args.destination)
    except Exception as error:
        # DBAPI messages can contain credentials, SQL values or personal information.
        parser.exit(1, f"Transfer failed ({type(error).__name__}); source unchanged. Details hidden.\n")
    print(json.dumps({"verified": True, "tables": report}, indent=2))


if __name__ == "__main__":
    main()
