"""Neon PostgreSQL schema verification and additive migration for VPS deployments.

Workflow:
1. Validate that shared/app.env specifies a TLS PostgreSQL URL (sslmode=require,
   verify-ca or verify-full). Optional DIRECT_DATABASE_URL is preferred for DDL
   migrations when Neon PgBouncer pooling is used for runtime traffic.
2. Run read-only schema verification from the pinned GHCR image against all
   tables and columns declared in backend.app.db.database.Base.metadata.
3. If needed, run idempotent additive migration (`backend.app.db.migrations.migrate`)
   online without stopping the active API container, then re-verify schema.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import parse_qs, urlsplit

IMAGE_PATTERN = re.compile(r'^ghcr\.io/tranvanhuy13/testtap-api@sha256:[a-f0-9]{64}$')
POSTGRES_SCHEMES = {'postgres', 'postgresql', 'postgresql+psycopg'}
REQUIRED_SSL_MODES = {'require', 'verify-ca', 'verify-full'}

VERIFY_SCRIPT = (
    'import os\n'
    'from sqlalchemy import select, text\n'
    'from backend.app.db.database import Base, database\n'
    'url = os.environ.get("DIRECT_DATABASE_URL") or os.environ.get("DATABASE_URL")\n'
    'engine, factory = database(url)\n'
    'try:\n'
    '    with factory() as session:\n'
    '        session.execute(text("SELECT 1"))\n'
    '        for table in Base.metadata.sorted_tables:\n'
    '            session.execute(select(*table.columns).limit(0))\n'
    'finally:\n'
    '    engine.dispose()\n'
)

MIGRATE_SCRIPT = (
    'import os\n'
    'from backend.app.db.database import database\n'
    'from backend.app.db.migrations import migrate\n'
    'url = os.environ.get("DIRECT_DATABASE_URL") or os.environ.get("DATABASE_URL")\n'
    'engine, _ = database(url)\n'
    'try:\n'
    '    migrate(engine)\n'
    'finally:\n'
    '    engine.dispose()\n'
)


def run(*args, capture=False):
    result = subprocess.run(
        args, check=True, text=True,
        stdout=subprocess.PIPE if capture else None, timeout=900,
    )
    return result.stdout.strip() if capture else None


def env_values(path: Path) -> dict[str, str]:
    return dict(
        line.split('=', 1)
        for line in path.read_text().splitlines()
        if '=' in line and not line.lstrip().startswith('#')
    )


def is_valid_postgres_tls_url(url: str) -> bool:
    """Verify a production PostgreSQL/Neon URL enforces TLS and has a host/database."""
    cleaned = (url or '').strip()
    if not cleaned:
        return False
    parsed = urlsplit(cleaned)
    if parsed.scheme not in POSTGRES_SCHEMES:
        return False
    if not parsed.hostname or not parsed.path or parsed.path == '/':
        return False
    ssl_modes = parse_qs(parsed.query).get('sslmode', [])
    return any(mode.strip().lower() in REQUIRED_SSL_MODES for mode in ssl_modes)


def acquire_lock(lock_path: Path):
    if sys.platform == 'win32':
        return None
    import fcntl
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(lock_path, 'w')
    fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
    return handle


def verify_postgres_schema(image: str, env_file: Path, runner=None):
    exec_run = runner or run
    exec_run(
        'docker', 'run', '--rm',
        '--env-file', str(env_file),
        image, 'python', '-c', VERIFY_SCRIPT,
    )


def apply_postgres_migration(image: str, env_file: Path, runner=None):
    if not IMAGE_PATTERN.fullmatch(image):
        raise ValueError('Image must be a pinned ghcr.io/tranvanhuy13/testtap-api@sha256:... digest')
    exec_run = runner or run
    exec_run(
        'docker', 'run', '--rm',
        '--env-file', str(env_file),
        image, 'python', '-c', MIGRATE_SCRIPT,
    )
    verify_postgres_schema(image, env_file, runner=exec_run)
    return {'mode': 'applied', 'verified': True}


def postgres_migrate(root: Path, image: str, dry_run: bool = False):
    if not IMAGE_PATTERN.fullmatch(image):
        raise ValueError('Image must be a pinned ghcr.io/tranvanhuy13/testtap-api@sha256:... digest')
    shared = root / 'shared'
    env_file = shared / 'app.env'
    journal_path = shared / 'pending-api.json'
    lock_handle = acquire_lock(shared / 'deploy.lock')
    try:
        if journal_path.exists():
            raise RuntimeError('Pending blue-green journal exists; run recovery before migrating.')
        if not env_file.exists():
            raise RuntimeError('Missing shared/app.env; cannot read Neon PostgreSQL configuration.')
        app = env_values(env_file)
        url = app.get('DATABASE_URL', '').strip()
        if not is_valid_postgres_tls_url(url):
            raise RuntimeError('DATABASE_URL in shared/app.env must be a TLS PostgreSQL (Neon) URL.')
        direct_url = app.get('DIRECT_DATABASE_URL', '').strip()
        if direct_url and not is_valid_postgres_tls_url(direct_url):
            raise RuntimeError('DIRECT_DATABASE_URL in shared/app.env must be a TLS PostgreSQL (Neon) URL.')
        if dry_run:
            verify_postgres_schema(image, env_file)
            return {'mode': 'dry-run', 'verified': True}
        return apply_postgres_migration(image, env_file)
    finally:
        if lock_handle is not None:
            lock_handle.close()


def main():
    parser = argparse.ArgumentParser(description='Neon PostgreSQL schema migration for TestTap VPS')
    parser.add_argument('image', help='Pinned GHCR image digest (ghcr.io/tranvanhuy13/testtap-api@sha256:...)')
    parser.add_argument('--dry-run', action='store_true', help='Only verify schema compatibility without migrating')
    args = parser.parse_args()
    root = Path(os.environ.get('TESTTAP_DEPLOY_ROOT', '/home/deploy/testtap'))
    result = postgres_migrate(root, args.image, dry_run=args.dry_run)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
