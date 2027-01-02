from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import offline_migrate as om  # noqa: E402

IMAGE = 'ghcr.io/tranvanhuy13/testtap-api@sha256:' + 'a' * 64
FIXED_NOW = datetime(2026, 12, 27, 8, 0, 0, tzinfo=timezone.utc)


class OfflineMigrateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.shared = self.root / 'shared'
        self.shared.mkdir(parents=True)
        (self.shared / 'active-api.json').write_text(json.dumps({
            'container': 'testtap-api-old',
            'sha': 'b' * 40,
            'image': IMAGE,
            'database_ready': True,
        }))

    def test_rejects_unpinned_image_or_pending_journal(self):
        with self.assertRaises(ValueError):
            om.offline_migrate(self.root, 'ghcr.io/tranvanhuy13/testtap-api:latest')
        (self.shared / 'pending-api.json').write_text('{}')
        with self.assertRaisesRegex(RuntimeError, 'Pending blue-green journal'):
            om.offline_migrate(self.root, IMAGE)

    def test_dry_run_verifies_qa_copy_and_does_not_stop_writers(self):
        calls = []
        with patch.object(om, 'run', side_effect=lambda *a, **kw: calls.append(a)):
            result = om.offline_migrate(self.root, IMAGE, label='pr55', dry_run=True, now=FIXED_NOW)
        self.assertEqual(result['mode'], 'dry-run')
        self.assertTrue(result['qa_verified'])
        self.assertFalse(any(c[:2] == ('docker', 'stop') for c in calls))
        # QA copy is always cleaned up.
        self.assertTrue(any('rm' in c and '/var/lib/testtap/migration-qa-pr55-20261227T080000Z.sqlite' in c for c in calls))

    def test_apply_stops_writers_backs_up_migrates_verifies_and_restarts(self):
        calls = []

        def fake_run(*args, **kwargs):
            calls.append(args)
            if args[:3] == ('docker', 'inspect', om.WORKER_CONTAINER):
                return 'true'
            return ''

        with patch.object(om, 'run', side_effect=fake_run):
            result = om.offline_migrate(self.root, IMAGE, label='pr55', dry_run=False, now=FIXED_NOW)

        self.assertEqual(result['mode'], 'applied')
        self.assertEqual(result['backup'], '/var/lib/testtap/before-pr55-20261227T080000Z.sqlite')
        self.assertTrue(result['worker_restarted'])
        stop_worker = calls.index(('docker', 'stop', '--timeout', '30', om.WORKER_CONTAINER))
        stop_api = calls.index(('docker', 'stop', '--timeout', '30', 'testtap-api-old'))
        start_api = calls.index(('docker', 'start', 'testtap-api-old'))
        start_worker = calls.index(('docker', 'start', om.WORKER_CONTAINER))
        self.assertLess(stop_worker, stop_api)
        self.assertLess(stop_api, start_api)
        self.assertLess(start_api, start_worker)

    def test_runtime_migration_error_always_restarts_stopped_containers(self):
        calls = []

        def fake_run(*args, **kwargs):
            calls.append(args)
            if args[:3] == ('docker', 'inspect', om.WORKER_CONTAINER):
                return 'true'
            if any(a == f'DATABASE_URL=sqlite:///{om.DB_PATH}' for a in args):
                raise om.subprocess.CalledProcessError(1, args)
            return ''

        with patch.object(om, 'run', side_effect=fake_run):
            with self.assertRaises(om.subprocess.CalledProcessError):
                om.offline_migrate(self.root, IMAGE, label='failtest', dry_run=False, now=FIXED_NOW)

        self.assertIn(('docker', 'stop', '--timeout', '30', om.WORKER_CONTAINER), calls)
        self.assertIn(('docker', 'stop', '--timeout', '30', 'testtap-api-old'), calls)
        self.assertIn(('docker', 'start', 'testtap-api-old'), calls)
        self.assertIn(('docker', 'start', om.WORKER_CONTAINER), calls)

    def test_verify_script_runs_truly_read_only_and_detects_missing_tables(self):
        repo_root = Path(__file__).resolve().parents[3]
        venv_python = repo_root / '.venv/bin/python'
        python_bin = str(venv_python) if venv_python.is_file() else sys.executable
        check = om.subprocess.run(
            [python_bin, '-c', 'import sqlalchemy, backend.app.db.database'],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
        )
        if check.returncode != 0:
            self.skipTest('Backend Python dependencies not installed in this interpreter')

        db_dir = self.root / 'ro_db'
        db_dir.mkdir()
        db_file = db_dir / 'testtap.sqlite'
        backup_file = self.root / 'backup.sqlite'

        # Initialize full schema via backend CLI migrate.
        env = dict(om.os.environ, DATABASE_URL=f'sqlite:///{db_file}')
        om.subprocess.run([python_bin, '-m', 'backend.app.cli', 'migrate'], cwd=str(repo_root), env=env, check=True)

        # Test BACKUP_SCRIPT produces a readable 0o600 copy from read-only source.
        om.subprocess.run([python_bin, '-c', om.BACKUP_SCRIPT, str(db_file), str(backup_file)], cwd=str(repo_root), check=True)
        self.assertEqual(backup_file.stat().st_mode & 0o777, 0o600)

        # Make both the file and directory read-only to simulate Docker :readonly volume mount.
        db_file.chmod(0o444)
        db_dir.chmod(0o555)
        try:
            res = om.subprocess.run(
                [python_bin, '-c', om.VERIFY_SCRIPT, str(db_file)],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
        finally:
            db_dir.chmod(0o755)
            db_file.chmod(0o644)

        # Drop a table on the backup and verify VERIFY_SCRIPT fails cleanly.
        import sqlite3
        conn = sqlite3.connect(str(backup_file))
        conn.execute('DROP TABLE study_sessions')
        conn.commit()
        conn.close()
        bad = om.subprocess.run(
            [python_bin, '-c', om.VERIFY_SCRIPT, str(backup_file)],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(bad.returncode, 0)


if __name__ == '__main__':
    unittest.main()
