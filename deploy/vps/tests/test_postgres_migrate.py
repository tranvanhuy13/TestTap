"""Exercise Neon PostgreSQL migration validation and execution without Docker."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import postgres_migrate as pm  # noqa: E402

IMAGE = 'ghcr.io/tranvanhuy13/testtap-api@sha256:' + 'a' * 64
NEON_POOLED = 'postgresql://testtap_owner:synthetic@ep-cool-pooler.ap-southeast-1.aws.neon.tech/testtap?sslmode=require'
NEON_DIRECT = 'postgresql+psycopg://testtap_owner:synthetic@ep-cool.ap-southeast-1.aws.neon.tech/testtap?sslmode=require&channel_binding=require'


class PostgresMigrateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.shared = self.root / 'shared'
        self.shared.mkdir(parents=True)
        (self.shared / 'app.env').write_text(
            f'DATABASE_URL={NEON_POOLED}\n'
            f'DIRECT_DATABASE_URL={NEON_DIRECT}\n'
            'APP_ORIGIN=https://testtap.io.vn\n'
            'COOKIE_SECURE=true\n'
        )

    def test_validates_tls_postgres_urls_and_rejects_sqlite_or_plaintext(self):
        self.assertTrue(pm.is_valid_postgres_tls_url(NEON_POOLED))
        self.assertTrue(pm.is_valid_postgres_tls_url(NEON_DIRECT))
        self.assertTrue(pm.is_valid_postgres_tls_url('postgres://u:p@ep-x.neon.tech/db?sslmode=verify-full'))
        for bad in (
            '',
            'sqlite:////var/lib/testtap/testtap.sqlite',
            'mysql+pymysql://u:p@127.0.0.1:3306/testtap',
            'postgresql://u:p@ep-x.neon.tech/testtap',
            'postgresql://u:p@ep-x.neon.tech/testtap?sslmode=disable',
            'postgresql://u:p@ep-x.neon.tech/?sslmode=require',
        ):
            with self.subTest(bad=bad):
                self.assertFalse(pm.is_valid_postgres_tls_url(bad))

    def test_rejects_unpinned_image_or_pending_journal_or_invalid_url(self):
        with self.assertRaises(ValueError):
            pm.postgres_migrate(self.root, 'ghcr.io/tranvanhuy13/testtap-api:latest')
        (self.shared / 'pending-api.json').write_text('{}')
        with self.assertRaisesRegex(RuntimeError, 'Pending blue-green journal'):
            pm.postgres_migrate(self.root, IMAGE)
        (self.shared / 'pending-api.json').unlink()
        (self.shared / 'app.env').write_text('DATABASE_URL=sqlite:////var/lib/testtap/testtap.sqlite\n')
        with self.assertRaisesRegex(RuntimeError, 'TLS PostgreSQL'):
            pm.postgres_migrate(self.root, IMAGE)

    def test_dry_run_verifies_schema_via_env_file_without_running_migrate(self):
        calls = []
        with patch.object(pm, 'run', side_effect=lambda *a, **kw: calls.append(a)):
            result = pm.postgres_migrate(self.root, IMAGE, dry_run=True)
        self.assertEqual(result, {'mode': 'dry-run', 'verified': True})
        self.assertEqual(len(calls), 1)
        self.assertIn('--env-file', calls[0])
        self.assertIn(pm.VERIFY_SCRIPT, calls[0])
        self.assertNotIn('synthetic', ' '.join(calls[0]))

    def test_apply_runs_migrate_then_verify_without_stopping_containers(self):
        calls = []
        with patch.object(pm, 'run', side_effect=lambda *a, **kw: calls.append(a)):
            result = pm.postgres_migrate(self.root, IMAGE, dry_run=False)
        self.assertEqual(result, {'mode': 'applied', 'verified': True})
        self.assertEqual(len(calls), 2)
        self.assertIn(pm.MIGRATE_SCRIPT, calls[0])
        self.assertIn(pm.VERIFY_SCRIPT, calls[1])
        self.assertFalse(any(c[:2] == ('docker', 'stop') for c in calls))

    def test_verify_and_migrate_scripts_are_valid_python_syntax(self):
        compile(pm.VERIFY_SCRIPT, '<verify_script>', 'exec')
        compile(pm.MIGRATE_SCRIPT, '<migrate_script>', 'exec')


if __name__ == '__main__':
    unittest.main()
