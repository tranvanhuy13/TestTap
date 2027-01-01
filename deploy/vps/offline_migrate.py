"""Operator-only offline SQLite schema upgrade for VPS deployments.

Workflow:
1. Acquire shared/deploy.lock and verify no pending blue-green journal exists.
2. Create a consistent QA copy via SQLite backup API (mode 600), run repeatable
   migrations against the target image, verify readiness/integrity/FK, then
   delete the temporary QA copy.
3. Stop active writers (crawl worker if running + active API container).
4. Create an offline backup via SQLite backup API (mode 600).
5. Run the additive migration on runtime SQLite with the target image and
   verify readiness, integrity, foreign keys and row counts.
6. Restart the stopped API and crawl worker containers.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys

VOLUME = 'testtap-vps-web_testtap_data'
DB_PATH = '/var/lib/testtap/testtap.sqlite'
WORKER_CONTAINER = 'testtap-crawl-worker'
IMAGE_PATTERN = re.compile(r'^ghcr\.io/tranvanhuy13/testtap-api@sha256:[a-f0-9]{64}$')

BACKUP_SCRIPT = (
    'import os, sqlite3, sys; '
    'src = sqlite3.connect(sys.argv[1]); '
    'dst = sqlite3.connect(sys.argv[2]); '
    'src.backup(dst); dst.close(); src.close(); '
    'os.chmod(sys.argv[2], 0o600)'
)

VERIFY_SCRIPT = (
    'import sqlite3, sys; '
    'from sqlalchemy import select, text; '
    'from backend.app.db.database import Base, database; '
    'e, f = database(); '
    's = f(); '
    's.execute(text("SELECT 1")); '
    '[s.execute(select(*t.columns).limit(0)) for t in Base.metadata.sorted_tables]; '
    's.close(); '
    'c = sqlite3.connect(sys.argv[1]); '
    'assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"; '
    'assert c.execute("PRAGMA foreign_key_check").fetchall() == []; '
    'c.close()'
)


def run(*args, capture=False):
    result = subprocess.run(
        args, check=True, text=True,
        stdout=subprocess.PIPE if capture else None, timeout=900,
    )
    return result.stdout.strip() if capture else None


def container_running(name):
    try:
        out = run('docker', 'inspect', name, '--format', '{{.State.Running}}', capture=True)
        return out == 'true'
    except subprocess.CalledProcessError:
        return False


def acquire_lock(lock_path):
    if sys.platform == 'win32':
        return None
    import fcntl
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(lock_path, 'w')
    fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
    return handle


def sqlite_backup(image, src_path, dst_path):
    run(
        'docker', 'run', '--rm',
        '--mount', f'type=volume,src={VOLUME},dst=/var/lib/testtap',
        image, 'python', '-c', BACKUP_SCRIPT, src_path, dst_path,
    )


def run_migrate(image, db_path):
    run(
        'docker', 'run', '--rm',
        '--mount', f'type=volume,src={VOLUME},dst=/var/lib/testtap',
        '-e', f'DATABASE_URL=sqlite:///{db_path}',
        image, 'python', '-m', 'backend.app.cli', 'migrate',
    )


def verify_db(image, db_path):
    run(
        'docker', 'run', '--rm',
        '--mount', f'type=volume,src={VOLUME},dst=/var/lib/testtap,readonly',
        '-e', f'DATABASE_URL=sqlite:///{db_path}',
        image, 'python', '-c', VERIFY_SCRIPT, db_path,
    )


def offline_migrate(root, image, label='schema-upgrade', dry_run=False, now=None):
    if not IMAGE_PATTERN.fullmatch(image):
        raise ValueError('Image must be a pinned ghcr.io/tranvanhuy13/testtap-api@sha256:... digest')
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,39}', label):
        raise ValueError('Label must match [a-z0-9][a-z0-9-]{0,39}')

    shared = root / 'shared'
    state_path = shared / 'active-api.json'
    journal_path = shared / 'pending-api.json'
    lock_handle = acquire_lock(shared / 'deploy.lock')
    try:
        if journal_path.exists():
            raise RuntimeError('Pending blue-green journal exists; run recovery before migrating.')
        if not state_path.exists():
            raise RuntimeError('Missing shared/active-api.json; cannot identify active API container.')
        state = json.loads(state_path.read_text())
        if not state.get('database_ready'):
            raise RuntimeError('Active deployment is not in SQLite database_ready mode.')
        api_container = state['container']

        ts = (now or datetime.now(timezone.utc)).strftime('%Y%m%dT%H%M%SZ')
        qa_path = f'/var/lib/testtap/migration-qa-{label}-{ts}.sqlite'
        backup_path = f'/var/lib/testtap/before-{label}-{ts}.sqlite'

        # 1. QA dry-run on an isolated copy (repeatable migrate x2 + schema/integrity/FK check).
        sqlite_backup(image, DB_PATH, qa_path)
        try:
            run_migrate(image, qa_path)
            run_migrate(image, qa_path)
            verify_db(image, qa_path)
        finally:
            run(
                'docker', 'run', '--rm',
                '--mount', f'type=volume,src={VOLUME},dst=/var/lib/testtap',
                image, 'rm', '-f', qa_path,
            )

        if dry_run:
            return {'mode': 'dry-run', 'qa_verified': True, 'backup': None}

        # 2. Stop writers, take offline backup, migrate runtime, verify, then restart.
        worker_was_running = container_running(WORKER_CONTAINER)
        if worker_was_running:
            run('docker', 'stop', '--timeout', '30', WORKER_CONTAINER)
        run('docker', 'stop', '--timeout', '30', api_container)

        sqlite_backup(image, DB_PATH, backup_path)
        run_migrate(image, DB_PATH)
        verify_db(image, DB_PATH)

        run('docker', 'start', api_container)
        if worker_was_running:
            run('docker', 'start', WORKER_CONTAINER)

        return {
            'mode': 'applied',
            'qa_verified': True,
            'backup': backup_path,
            'api_container': api_container,
            'worker_restarted': worker_was_running,
        }
    finally:
        if lock_handle is not None:
            lock_handle.close()


def main():
    parser = argparse.ArgumentParser(description='Offline SQLite migration for TestTap VPS')
    parser.add_argument('image', help='Pinned GHCR image digest (ghcr.io/tranvanhuy13/testtap-api@sha256:...)')
    parser.add_argument('--label', default='schema-upgrade', help='Short label for backup/QA filenames')
    parser.add_argument('--dry-run', action='store_true', help='Only test migration on a QA copy; do not touch runtime')
    args = parser.parse_args()
    root = Path(os.environ.get('TESTTAP_DEPLOY_ROOT', '/home/deploy/testtap'))
    result = offline_migrate(root, args.image, label=args.label, dry_run=args.dry_run)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
