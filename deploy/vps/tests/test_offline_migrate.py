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


if __name__ == '__main__':
    unittest.main()
