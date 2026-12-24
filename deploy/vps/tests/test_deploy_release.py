"""Exercise rollout failures using the real shell script and isolated command stubs."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'deploy-release.sh'
SHA = 'a' * 40


@unittest.skipIf(sys.platform == 'win32', 'Run shell integration on Linux')
class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.release = self.root / 'releases' / f'ci-{SHA}-fixture'
        self.previous = self.root / 'releases' / 'previous'
        for path in (self.release, self.previous):
            (path / 'deploy/vps').mkdir(parents=True)
            (path / 'deploy/vps/compose.ci.yml').write_text('services: {}\n')
        (self.root / 'current').symlink_to(self.previous)
        shared = self.root / 'shared'
        shared.mkdir()
        (shared / 'app.env').write_text(
            'DATABASE_URL=\nAPP_ORIGIN=https://testtap.io.vn\nCOOKIE_SECURE=true\n')
        (shared / 'gateway.env').write_text('TESTTAP_GATEWAY_TOKEN=' + 'b' * 64 + '\n')
        self.smoke = self.release / 'deploy/vps/smoke_gateway.py'
        self.smoke.write_text('print("smoke passed")\n')
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.log = self.root / 'commands.log'
        self.stub('docker', '''#!/bin/bash
printf '%s|%s\\n' "$PWD" "$*" >> "$COMMAND_LOG"
if [[ ${FAIL_BUILD:-} == 1 && $1 == build ]]; then exit 1; fi
if [[ ${FAIL_UP:-} == 1 && $PWD == "$NEW_DIR" && " $* " == *" up "* ]]; then exit 1; fi
if [[ $1 == image ]]; then echo sha256:fixture; fi
''')
        self.stub('git', '#!/bin/bash\nprintf "%s\\trefs/heads/develop\\n" "${REMOTE_SHA}"\n')
        self.env = dict(os.environ, TESTTAP_DEPLOY_ROOT=str(self.root), RELEASE_SHA=SHA,
                        COMMAND_LOG=str(self.log), REMOTE_SHA=SHA,
                        NEW_DIR=str(self.release / 'deploy/vps'),
                        PATH=str(self.bin) + os.pathsep + os.environ['PATH'])
        # The production preflight still runs with a real Python interpreter.
        (self.bin / 'python3').symlink_to(sys.executable)

    def stub(self, name, content):
        path = self.bin / name
        path.write_text(content)
        path.chmod(0o755)

    def run_release(self, **extra):
        return subprocess.run(['bash', str(SCRIPT), str(self.release)],
                              env=dict(self.env, **extra), text=True,
                              capture_output=True, timeout=20)

    def commands(self):
        return self.log.read_text() if self.log.exists() else ''

    def test_success_advances_pointer_after_smoke(self):
        result = self.run_release()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / 'current').resolve(), self.release)
        self.assertNotIn('migrate', self.commands())
        self.assertNotIn('expiry-worker', self.commands())
        self.assertNotIn('down', self.commands())

    def test_failed_build_does_not_touch_running_release(self):
        result = self.run_release(FAIL_BUILD='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.root / 'current').resolve(), self.previous)
        self.assertNotIn(' up ', self.commands())

    def test_failed_rollout_restarts_previous_release(self):
        result = self.run_release(FAIL_UP='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.root / 'current').resolve(), self.previous)
        self.assertIn(str(self.previous / 'deploy/vps') + '|compose', self.commands())

    def test_failed_smoke_rolls_back_and_does_not_mark_success(self):
        self.smoke.write_text(
            'from pathlib import Path\nimport sys\n'
            f'sys.exit(1 if Path.cwd() == Path({str(self.release / "deploy/vps")!r}) else 0)\n')
        result = self.run_release()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.root / 'current').resolve(), self.previous)
        self.assertIn(str(self.previous / 'deploy/vps') + '|compose', self.commands())

    def test_configured_database_blocks_deploy_before_docker(self):
        path = self.root / 'shared/app.env'
        path.write_text(path.read_text().replace('DATABASE_URL=', 'DATABASE_URL=mysql://fixture'))
        result = self.run_release()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('no-database phase', result.stderr)
        self.assertEqual(self.commands(), '')

    def test_newer_develop_during_build_blocks_rollout(self):
        result = self.run_release(REMOTE_SHA='c' * 40)
        self.assertEqual(result.returncode, 75, result.stderr)
        self.assertEqual((self.root / 'current').resolve(), self.previous)
        self.assertNotIn(' up ', self.commands())


if __name__ == '__main__':
    unittest.main()
