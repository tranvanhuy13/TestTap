"""Pull a pinned API image, verify a candidate, then gracefully switch Caddy."""
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
from uuid import uuid4

from offline_migrate import DB_PATH, upgrade_sqlite_schema, verify_db
from smoke_gateway import probe

EDGE = 'testtap-vps-web-caddy-1'
NETWORK = 'testtap-vps-web_default'
SOCKET = 'unix//run/caddy-admin.sock'


def run(*args, capture=False):
    result = subprocess.run(args, check=True, text=True,
                            stdout=subprocess.PIPE if capture else None, timeout=900)
    return result.stdout.strip() if capture else None


def atomic(path, content):
    temporary = path.with_name(path.name + '.next')
    temporary.write_text(content)
    temporary.replace(path)


def env_values(path):
    return dict(line.split('=', 1) for line in path.read_text().splitlines()
                if '=' in line and not line.lstrip().startswith('#'))


def render(release, container, revision, database_ready=False):
    main = (release / 'deploy/vps' / ('Caddyfile.sqlite.web' if database_ready else 'Caddyfile.web')).read_text()
    gateway = (release / 'deploy/vps' / ('gateway.sqlite.caddy' if database_ready else 'gateway.caddy')).read_text()
    main = main.replace('admin off', 'admin ' + SOCKET)
    main = main.replace('api:8000', container + ':8000')
    gateway = gateway.replace('api:8000', container + ':8000')
    gateway = gateway.replace('X-Content-Type-Options nosniff',
                              'X-Content-Type-Options nosniff\n  X-TestTap-Release ' + revision)
    return main, gateway


class Deployer:
    def __init__(self, root, release, sha, image):
        self.root, self.release, self.sha, self.image = root, release, sha, image
        self.shared = root / 'shared'
        self.edge = self.shared / 'edge'
        self.state_path = self.shared / 'active-api.json'
        self.journal = self.shared / 'pending-api.json'
        self.candidate = 'testtap-api-' + sha[:12] + '-' + uuid4().hex[:8]
        self.database_ready = False

    def check_gateway(self, state):
        if state.get('database_ready', False):
            probe('https://api.testtap.io.vn', self.token, state['sha'], database_ready=True)
        else:
            probe('https://api.testtap.io.vn', self.token, state['sha'])

    def reload(self):
        run('docker', 'exec', EDGE, 'caddy', 'validate', '--config',
            '/etc/caddy/Caddyfile', '--adapter', 'caddyfile')
        run('docker', 'exec', EDGE, 'caddy', 'reload', '--address', SOCKET,
            '--config', '/etc/caddy/Caddyfile', '--adapter', 'caddyfile')

    def write_config(self, main, gateway):
        atomic(self.edge / 'Caddyfile', main)
        atomic(self.edge / 'sites/gateway.caddy', gateway)

    def healthy(self):
        for _ in range(60):
            state = json.loads(run('docker', 'inspect', self.candidate, capture=True))[0]['State']
            if state.get('Health', {}).get('Status') == 'healthy':
                run('docker', 'exec', self.candidate, 'python', '-c',
                    "import json,urllib.request,urllib.error; "
                    "assert json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/health/live'))['status']=='alive'")
                if self.database_ready:
                    try:
                        run('docker', 'exec', self.candidate, 'python', '-c',
                            "import json,urllib.request; "
                            "assert json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/health/ready'))['status']=='ready'")
                    except subprocess.CalledProcessError as error:
                        raise RuntimeError(
                            'Candidate database readiness failed; traffic unchanged. '
                            'Check database connectivity and schema. For a schema upgrade, '
                            'stop writers, back up SQLite and run the tested migration offline '
                            'before retrying deploy; see docs/engineering/sqlite-temporary.md. '
                            'The deploy pipeline does not migrate automatically.'
                        ) from error
                return
            if not state.get('Running'):
                break
            time.sleep(2)
        raise RuntimeError('Candidate did not become healthy; traffic unchanged')

    def recover(self):
        if not self.journal.exists():
            return
        pending = json.loads(self.journal.read_text())
        # On interruption, restore the old edge before removing the pending candidate.
        run('docker', 'start', pending['old']['container'])
        self.write_config(pending['main'], pending['gateway'])
        self.reload()
        self.check_gateway(pending['old'])
        atomic(self.state_path, json.dumps(pending['old']))
        pointer = self.root / 'current.next'
        pointer.unlink(missing_ok=True)
        pointer.symlink_to(Path(pending['old']['release']))
        pointer.replace(self.root / 'current')
        self.journal.unlink()
        run('docker', 'rm', '-f', pending['candidate'])

    def ensure_sqlite_schema(self, old):
        try:
            verify_db(self.image, DB_PATH, runner=run)
            return
        except subprocess.CalledProcessError:
            pass
        api_container = old['container'] if old.get('database_ready', False) else None
        result = upgrade_sqlite_schema(
            self.image,
            api_container,
            label='cd-' + self.sha[:12],
            dry_run=False,
            runner=run,
        )
        print(f"Applied QA-verified additive SQLite migration; backup={result['backup']}")

    def deploy(self):
        app = env_values(self.shared / 'app.env')
        url = app.get('DATABASE_URL', '').strip()
        if url not in {'', 'sqlite:////var/lib/testtap/testtap.sqlite'}:
            raise RuntimeError('Only no-database or the persistent SQLite path is supported')
        self.database_ready = bool(url)
        if app.get('APP_ORIGIN') != 'https://testtap.io.vn' or app.get('COOKIE_SECURE') != 'true':
            raise RuntimeError('Production origin and secure cookies are required')
        self.token = env_values(self.shared / 'gateway.env')['TESTTAP_GATEWAY_TOKEN']
        if not re.fullmatch('[a-f0-9]{64}', self.token):
            raise RuntimeError('Invalid gateway secret')
        self.recover()
        old = json.loads(self.state_path.read_text())
        if (old['sha'] == self.sha and old['image'] == self.image
                and old.get('database_ready', False) == self.database_ready):
            self.check_gateway(old)
            print('Requested image already active')
            return
        run('docker', 'pull', self.image)
        metadata = json.loads(run('docker', 'image', 'inspect', self.image, capture=True))[0]
        if metadata['Architecture'] != 'amd64' or metadata['Os'] != 'linux':
            raise RuntimeError('Expected linux/amd64 image')
        if metadata['Config']['Labels'].get('org.opencontainers.image.revision') != self.sha:
            raise RuntimeError('Image revision does not match tested commit')
        if self.database_ready:
            self.ensure_sqlite_schema(old)
        previous_main = (self.edge / 'Caddyfile').read_text()
        previous_gateway = (self.edge / 'sites/gateway.caddy').read_text()
        switched = False
        try:
            run('docker', 'run', '-d', '--name', self.candidate, '--restart', 'unless-stopped',
                '--network', NETWORK, '--memory', '768m', '--env-file', str(self.shared / 'app.env'),
                '--mount', 'type=volume,src=testtap-vps-web_testtap_data,dst=/var/lib/testtap',
                '--label', 'io.testtap.managed=blue-green', '--label', 'io.testtap.revision=' + self.sha,
                '--log-driver', 'json-file', '--log-opt', 'max-size=10m', '--log-opt', 'max-file=3', self.image)
            self.healthy()
            if self.database_ready:
                exams_dir = self.release / 'contracts/exams'
                if (exams_dir / 'withdrawn.json').is_file():
                    run('docker', 'exec', self.candidate, 'python', '-m', 'backend.app.cli',
                        'withdraw-list', 'contracts/exams/withdrawn.json')
                if exams_dir.is_dir() and any(p.name != 'withdrawn.json' for p in exams_dir.glob('*.json')):
                    run('docker', 'exec', self.candidate, 'python', '-m', 'backend.app.cli',
                        'publish-dir', 'contracts/exams')
            current = run('git', 'ls-remote', '--exit-code',
                          'https://github.com/tranvanhuy13/TestTap.git', 'refs/heads/develop', capture=True).split()[0]
            if current != self.sha:
                raise RuntimeError('Newer develop exists; candidate discarded before switch')
            pending = dict(old=old, main=previous_main, gateway=previous_gateway, candidate=self.candidate)
            atomic(self.journal, json.dumps(pending))
            main, gateway = render(self.release, self.candidate, self.sha, self.database_ready)
            switched = True
            self.write_config(main, gateway)
            self.reload()
            self.check_gateway(dict(sha=self.sha, database_ready=self.database_ready))
            # Proxy response timeout is 30s; retain old API while in-flight requests drain.
            time.sleep(35)
            self.check_gateway(dict(sha=self.sha, database_ready=self.database_ready))
            state = dict(container=self.candidate, sha=self.sha, image=self.image, release=str(self.release),
                         database_ready=self.database_ready)
            atomic(self.state_path, json.dumps(state))
            pointer = self.root / 'current.next'
            pointer.unlink(missing_ok=True)
            pointer.symlink_to(self.release)
            pointer.replace(self.root / 'current')
            self.journal.unlink()
        except BaseException:
            if switched:
                # Any rollback error propagates, preserving both containers and journal for recovery.
                self.write_config(previous_main, previous_gateway)
                self.reload()
                self.check_gateway(old)
                atomic(self.state_path, json.dumps(old))
                pointer = self.root / 'current.next'
                pointer.unlink(missing_ok=True)
                pointer.symlink_to(Path(old['release']))
                pointer.replace(self.root / 'current')
                self.journal.unlink(missing_ok=True)
            try:
                run('docker', 'rm', '-f', self.candidate)
            except subprocess.SubprocessError:
                print('WARNING: candidate cleanup needs review', file=sys.stderr)
            raise
        # From here the new release is committed. Failure to clean up must not undo success.
        try:
            run('docker', 'stop', '--time', '35', old['container'])
            run('docker', 'rm', old['container'])
        except subprocess.SubprocessError:
            print('WARNING: new API active; old container cleanup needs operator review', file=sys.stderr)
        print(f'Active API {self.sha} {self.image}; old image/release retained')


def main():
    root = Path(os.environ.get('TESTTAP_DEPLOY_ROOT', '/home/deploy/testtap'))
    release = Path(sys.argv[1]).resolve()
    sha, image = os.environ['RELEASE_SHA'], os.environ['IMAGE_REFERENCE']
    if not re.fullmatch('[a-f0-9]{40}', sha):
        raise ValueError('Invalid revision')
    if not re.fullmatch(r'ghcr\.io/tranvanhuy13/testtap-api@sha256:[a-f0-9]{64}', image):
        raise ValueError('Invalid immutable image reference')
    if release.parent != root / 'releases' or not release.name.startswith('ci-' + sha + '-'):
        raise ValueError('Invalid release directory')
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    Deployer(root, release, sha, image).deploy()


if __name__ == '__main__':
    main()
