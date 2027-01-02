"""Exercise traffic-switch order and recovery without touching production Docker."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

DIRECTORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DIRECTORY))
spec = importlib.util.spec_from_file_location('blue_green', DIRECTORY / 'blue_green.py')
bg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bg)
SHA = 'a' * 40
IMAGE = 'ghcr.io/tranvanhuy13/testtap-api@sha256:' + 'b' * 64
NEON_URL = 'postgresql://testtap_owner:synthetic@ep-cool-pooler.ap-southeast-1.aws.neon.tech/testtap?sslmode=require'
NEON_DIRECT = 'postgresql://testtap_owner:synthetic@ep-cool.ap-southeast-1.aws.neon.tech/testtap?sslmode=require'


class CandidateReadinessTests(unittest.TestCase):
    def test_database_failure_explains_neon_readiness_without_switching(self):
        deployer = bg.Deployer(Path('fixture-root'), Path('fixture-release'), SHA, IMAGE)
        deployer.database_ready = True

        def command(*args, **kwargs):
            if args[:2] == ('docker', 'inspect'):
                return json.dumps([{'State': {'Running': True, 'Health': {'Status': 'healthy'}}}])
            if '/api/health/ready' in str(args):
                raise subprocess.CalledProcessError(1, args)

        with patch.object(bg, 'run', side_effect=command) as run:
            with self.assertRaisesRegex(RuntimeError, 'traffic unchanged.*Neon PostgreSQL') as error:
                deployer.healthy()
        self.assertIsInstance(error.exception.__cause__, subprocess.CalledProcessError)
        self.assertFalse(any('migrate' in call.args for call in run.call_args_list))


@unittest.skipIf(sys.platform == 'win32', 'Linux symlink/traffic lifecycle; exercised in Linux CI')
class BlueGreenTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.release = self.root / 'releases' / ('ci-' + SHA + '-fixture')
        (self.release / 'deploy/vps').mkdir(parents=True)
        for name in ('Caddyfile.web', 'gateway.caddy', 'Caddyfile.db.web', 'gateway.db.caddy'):
            (self.release / 'deploy/vps' / name).write_text((DIRECTORY / name).read_text())
        self.shared = self.root / 'shared'
        (self.shared / 'edge/sites').mkdir(parents=True)
        (self.shared / 'app.env').write_text('DATABASE_URL=\nAPP_ORIGIN=https://testtap.io.vn\nCOOKIE_SECURE=true\n')
        (self.shared / 'gateway.env').write_text('TESTTAP_GATEWAY_TOKEN=' + 'c' * 64)
        self.old = dict(container='testtap-old', sha='d' * 40, image='old-image', release=str(self.root / 'old'))
        (self.shared / 'active-api.json').write_text(json.dumps(self.old))
        (self.shared / 'edge/Caddyfile').write_text('old-main')
        (self.shared / 'edge/sites/gateway.caddy').write_text('old-gateway')
        self.events = []
        self.fail = None
        self.remote_sha = SHA
        self.metadata = dict(Architecture='amd64', Os='linux', Config={'Labels': {'org.opencontainers.image.revision': SHA}})
        self.deployer = bg.Deployer(self.root, self.release, SHA, IMAGE)
        self.patchers = [patch.object(bg, 'run', side_effect=self.command),
                         patch.object(bg, 'probe', side_effect=self.probe),
                         patch.object(bg.time, 'sleep', side_effect=lambda n: self.events.append(('sleep', n)))]
        for item in self.patchers:
            item.start()
            self.addCleanup(item.stop)

    def command(self, *args, **kwargs):
        self.events.append(args)
        if self.fail and self.fail(args):
            raise subprocess.CalledProcessError(1, args)
        if args[:3] == ('docker', 'image', 'inspect'):
            return json.dumps([self.metadata])
        if args[:2] == ('docker', 'inspect'):
            return json.dumps([{'State': {'Running': True, 'Health': {'Status': 'healthy'}}}])
        if args[:2] == ('git', 'ls-remote'):
            return self.remote_sha + '\trefs/heads/develop'
        return ''

    def probe(self, origin, token, revision, database_ready=False):
        self.events.append(('probe', revision))
        if database_ready:
            self.events.append(('database_ready', revision))

    def test_pull_then_start_then_switch_probe_drain_and_drop_old(self):
        self.deployer.deploy()
        positions = {key: next(i for i, x in enumerate(self.events) if x[:len(key)] == key)
                     for key in [('docker', 'pull'), ('docker', 'run'), ('docker', 'exec', bg.EDGE, 'caddy', 'reload'),
                                 ('probe', SHA), ('sleep', 35), ('docker', 'stop'), ('docker', 'rm', self.old['container'])]}
        self.assertEqual(list(positions.values()), sorted(positions.values()))
        self.assertEqual(json.loads((self.shared / 'active-api.json').read_text())['image'], IMAGE)
        self.assertEqual((self.root / 'current').resolve(), self.release)
        self.assertFalse((self.shared / 'pending-api.json').exists())
        self.assertFalse(any(x[:2] == ('docker', 'build') for x in self.events))
        start = next(x for x in self.events if x[:2] == ('docker', 'run'))
        self.assertNotIn('-p', start)
        self.assertNotIn('--publish', start)
        self.assertEqual(start[-1], IMAGE)

    def test_pull_failure_keeps_old_traffic(self):
        self.fail = lambda a: a[:2] == ('docker', 'pull')
        with self.assertRaises(subprocess.CalledProcessError):
            self.deployer.deploy()
        self.assertEqual((self.shared / 'edge/Caddyfile').read_text(), 'old-main')
        self.assertFalse(any(x[:2] == ('docker', 'stop') for x in self.events))

    def test_wrong_image_revision_never_starts_candidate(self):
        self.metadata['Config']['Labels']['org.opencontainers.image.revision'] = 'f' * 40
        with self.assertRaisesRegex(RuntimeError, 'revision'):
            self.deployer.deploy()
        self.assertFalse(any(x[:2] == ('docker', 'run') for x in self.events))

    def test_wrong_architecture_never_starts_candidate(self):
        self.metadata['Architecture'] = 'arm64'
        with self.assertRaisesRegex(RuntimeError, 'amd64'):
            self.deployer.deploy()

    def test_failed_candidate_health_never_switches(self):
        with patch.object(self.deployer, 'healthy', side_effect=RuntimeError('unhealthy')):
            with self.assertRaisesRegex(RuntimeError, 'unhealthy'):
                self.deployer.deploy()
        self.assertFalse(any('reload' in x or x[:2] == ('docker', 'stop') for x in self.events))
        self.assertIn(('docker', 'rm', '-f', self.deployer.candidate), self.events)

    def test_stale_commit_after_pull_never_switches(self):
        self.remote_sha = 'e' * 40
        with self.assertRaisesRegex(RuntimeError, 'Newer develop'):
            self.deployer.deploy()
        self.assertFalse(any('reload' in x or x[:2] == ('docker', 'stop') for x in self.events))

    def test_failed_post_switch_probe_restores_old_before_removing_candidate(self):
        def fail_new(origin, token, revision):
            self.events.append(('probe', revision))
            if revision == SHA:
                raise RuntimeError('new route failed')
        with patch.object(bg, 'probe', side_effect=fail_new):
            with self.assertRaisesRegex(RuntimeError, 'new route'):
                self.deployer.deploy()
        self.assertEqual((self.shared / 'edge/Caddyfile').read_text(), 'old-main')
        self.assertLess(self.events.index(('probe', self.old['sha'])),
                        self.events.index(('docker', 'rm', '-f', self.deployer.candidate)))
        self.assertFalse(any(x[:2] == ('docker', 'stop') for x in self.events))

    def test_failed_rollback_preserves_both_containers_and_journal(self):
        with patch.object(bg, 'probe', side_effect=RuntimeError('gateway failed')):
            with self.assertRaisesRegex(RuntimeError, 'gateway failed'):
                self.deployer.deploy()
        self.assertTrue((self.shared / 'pending-api.json').exists())
        self.assertFalse(any(x[:2] in [('docker', 'stop'), ('docker', 'rm')] for x in self.events))

    def test_interrupted_switch_recovered_before_next_pull(self):
        pending = dict(old=self.old, main='old-main', gateway='old-gateway', candidate='testtap-pending')
        (self.shared / 'pending-api.json').write_text(json.dumps(pending))
        self.deployer.deploy()
        self.assertLess(self.events.index(('probe', self.old['sha'])), self.events.index(('docker', 'pull', IMAGE)))
        self.assertIn(('docker', 'rm', '-f', 'testtap-pending'), self.events)

    def test_database_guard_rejects_sqlite_mysql_and_non_tls_postgres_before_pull(self):
        path = self.shared / 'app.env'
        for bad_url in (
            'sqlite:////var/lib/testtap/testtap.sqlite',
            'mysql+pymysql://fixture@127.0.0.1/testtap',
            'postgresql://fixture@ep-x.neon.tech/testtap',
        ):
            with self.subTest(bad_url=bad_url):
                self.events.clear()
                path.write_text(f'DATABASE_URL={bad_url}\nAPP_ORIGIN=https://testtap.io.vn\nCOOKIE_SECURE=true\n')
                with self.assertRaisesRegex(RuntimeError, 'TLS PostgreSQL'):
                    self.deployer.deploy()
                self.assertEqual(self.events, [])

    def test_neon_postgres_candidate_checks_readiness_and_records_mode(self):
        path = self.shared / 'app.env'
        path.write_text(f'DATABASE_URL={NEON_URL}\nDIRECT_DATABASE_URL={NEON_DIRECT}\n'
                        'APP_ORIGIN=https://testtap.io.vn\nCOOKIE_SECURE=true\n')
        self.deployer.deploy()
        self.assertIn(('database_ready', SHA), self.events)
        state = json.loads((self.shared / 'active-api.json').read_text())
        self.assertTrue(state['database_ready'])
        self.assertTrue(any('/api/health/ready' in str(event) for event in self.events))
        gateway = (self.shared / 'edge/sites/gateway.caddy').read_text()
        self.assertNotIn('respond `', gateway)
        self.assertIn('header_up -X-TestTap-Gateway', gateway)

    def test_neon_failed_readiness_never_switches(self):
        path = self.shared / 'app.env'
        path.write_text(f'DATABASE_URL={NEON_URL}\nAPP_ORIGIN=https://testtap.io.vn\nCOOKIE_SECURE=true\n')
        self.fail = lambda a: a[:2] == ('docker', 'exec') and '/api/health/ready' in str(a)
        with self.assertRaisesRegex(RuntimeError, 'readiness failed.*Neon PostgreSQL'):
            self.deployer.deploy()
        self.assertFalse(any('reload' in event for event in self.events))
        self.assertFalse(any(event[:2] == ('docker', 'stop') for event in self.events))
        self.assertIn(('docker', 'rm', '-f', self.deployer.candidate), self.events)

    def test_neon_rollback_probes_previous_database_mode(self):
        path = self.shared / 'app.env'
        path.write_text(f'DATABASE_URL={NEON_URL}\nAPP_ORIGIN=https://testtap.io.vn\nCOOKIE_SECURE=true\n')
        self.old['database_ready'] = True
        (self.shared / 'active-api.json').write_text(json.dumps(self.old))

        def fail_new(origin, token, revision, database_ready=False):
            self.events.append(('probe_database_mode', revision, database_ready))
            if revision == SHA:
                raise RuntimeError('new route failed')
        with patch.object(bg, 'probe', side_effect=fail_new):
            with self.assertRaisesRegex(RuntimeError, 'new route'):
                self.deployer.deploy()
        self.assertIn(('probe_database_mode', self.old['sha'], True), self.events)
        self.assertEqual((self.shared / 'edge/Caddyfile').read_text(), 'old-main')

    def test_cleanup_failure_does_not_rollback_successful_switch(self):
        self.fail = lambda a: a[:2] == ('docker', 'stop')
        self.deployer.deploy()
        self.assertEqual(json.loads((self.shared / 'active-api.json').read_text())['sha'], SHA)

    def test_render_changes_both_listeners_and_uses_private_admin(self):
        main, gateway = bg.render(self.release, 'testtap-candidate', SHA)
        self.assertIn('admin unix//run/caddy-admin.sock', main)
        self.assertNotIn('api:8000', main + gateway)
        self.assertIn('testtap-candidate:8000', main)
        self.assertIn('X-TestTap-Release ' + SHA, gateway)

    def test_neon_auto_publishes_approved_exams_only_when_database_ready(self):
        exams_dir = self.release / 'contracts/exams'
        exams_dir.mkdir(parents=True)
        (exams_dir / 'withdrawn.json').write_text('["english-thpt-practice-01"]')
        (exams_dir / 'official-sample.json').write_text('{}')
        # No-database mode must not run withdraw-list or publish-dir.
        self.deployer.deploy()
        self.assertFalse(any('publish-dir' in event or 'withdraw-list' in event for event in self.events))

        # Neon Postgres mode runs idempotent withdraw-list and publish-dir before switching traffic.
        self.events.clear()
        (self.shared / 'active-api.json').write_text(json.dumps(self.old))
        path = self.shared / 'app.env'
        path.write_text(f'DATABASE_URL={NEON_URL}\nAPP_ORIGIN=https://testtap.io.vn\nCOOKIE_SECURE=true\n')
        self.deployer.deploy()
        withdraw_cmd = ('docker', 'exec', self.deployer.candidate, 'python', '-m',
                        'backend.app.cli', 'withdraw-list', 'contracts/exams/withdrawn.json')
        publish_cmd = ('docker', 'exec', self.deployer.candidate, 'python', '-m',
                       'backend.app.cli', 'publish-dir', 'contracts/exams')
        self.assertIn(withdraw_cmd, self.events)
        self.assertIn(publish_cmd, self.events)
        reload_cmd = ('docker', 'exec', bg.EDGE, 'caddy', 'reload', '--address',
                      bg.SOCKET, '--config', '/etc/caddy/Caddyfile', '--adapter', 'caddyfile')
        self.assertLess(self.events.index(withdraw_cmd), self.events.index(reload_cmd))
        self.assertLess(self.events.index(publish_cmd), self.events.index(reload_cmd))

    def test_neon_schema_already_compatible_skips_migration_zero_downtime(self):
        path = self.shared / 'app.env'
        path.write_text(f'DATABASE_URL={NEON_URL}\nAPP_ORIGIN=https://testtap.io.vn\nCOOKIE_SECURE=true\n')
        self.old['database_ready'] = True
        (self.shared / 'active-api.json').write_text(json.dumps(self.old))
        self.deployer.deploy()
        self.assertFalse(any('migrate(engine)' in str(event) for event in self.events))
        stop_idx = next(i for i, e in enumerate(self.events) if e[:2] == ('docker', 'stop'))
        reload_idx = next(i for i, e in enumerate(self.events) if 'reload' in e)
        self.assertGreater(stop_idx, reload_idx)

    def test_neon_schema_upgrade_runs_online_additive_migration_without_stopping_old_api(self):
        path = self.shared / 'app.env'
        path.write_text(f'DATABASE_URL={NEON_URL}\nDIRECT_DATABASE_URL={NEON_DIRECT}\n'
                        'APP_ORIGIN=https://testtap.io.vn\nCOOKIE_SECURE=true\n')
        self.old['database_ready'] = True
        (self.shared / 'active-api.json').write_text(json.dumps(self.old))
        verify_calls = 0

        def fail_first_verify(args):
            nonlocal verify_calls
            if args[:3] == ('docker', 'run', '--rm') and 'SELECT 1' in str(args):
                verify_calls += 1
                return verify_calls == 1
            return False

        self.fail = fail_first_verify
        self.deployer.deploy()

        migrate_idx = next(i for i, e in enumerate(self.events) if 'migrate(engine)' in str(e))
        start_candidate = next(i for i, e in enumerate(self.events) if e[:4] == ('docker', 'run', '-d', '--name'))
        stop_old = next(i for i, e in enumerate(self.events) if e[:2] == ('docker', 'stop'))
        reload_idx = next(i for i, e in enumerate(self.events) if 'reload' in e)
        self.assertLess(migrate_idx, start_candidate)
        self.assertLess(start_candidate, reload_idx)
        self.assertLess(reload_idx, stop_old)
        self.assertEqual(json.loads((self.shared / 'active-api.json').read_text())['sha'], SHA)

    def test_neon_migration_failure_aborts_without_starting_candidate_or_stopping_old(self):
        path = self.shared / 'app.env'
        path.write_text(f'DATABASE_URL={NEON_URL}\nAPP_ORIGIN=https://testtap.io.vn\nCOOKIE_SECURE=true\n')
        self.old['database_ready'] = True
        (self.shared / 'active-api.json').write_text(json.dumps(self.old))

        def fail_verify_and_migrate(args):
            if args[:3] == ('docker', 'run', '--rm') and ('SELECT 1' in str(args) or 'migrate(engine)' in str(args)):
                return True
            return False

        self.fail = fail_verify_and_migrate
        with self.assertRaises(subprocess.CalledProcessError):
            self.deployer.deploy()
        self.assertFalse(any(e[:2] == ('docker', 'stop') for e in self.events))
        self.assertFalse(any(e[:4] == ('docker', 'run', '-d', '--name') for e in self.events))
        self.assertFalse(any('reload' in e for e in self.events))


if __name__ == '__main__':
    unittest.main()
