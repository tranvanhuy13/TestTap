"""Optional local Linux checks using disposable containers, never user databases."""
import json
from pathlib import Path
import subprocess
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]


def docker(*arguments, **kwargs):
    result = subprocess.run(['docker', *arguments], capture_output=True, **kwargs)
    if result.returncode:
        details = result.stderr if isinstance(result.stderr, str) else result.stderr.decode(errors='replace')
        raise RuntimeError(f'Disposable Docker check failed: {details}')
    return result


def main():
    prefix = f'testtap-oracle-qa-{uuid4().hex[:12]}'
    containers = []
    report = {'checks': {}, 'images': {}}
    output = ROOT / 'artifacts/oracle/linux-validation'
    output.mkdir(parents=True, exist_ok=True)
    try:
        for image in ('nginx:1.24', 'mysql:8.0.46'):
            docker('pull', image)
            metadata = json.loads(docker('image', 'inspect', image, text=True).stdout)[0]
            report['images'][image] = metadata['RepoDigests']
        result = docker('run', '--rm', '--network', 'none',
                        '--mount', f'type=bind,source={ROOT / "infra/oracle/nginx-internal.conf"},target=/etc/nginx/conf.d/testtap.conf,readonly',
                        'nginx:1.24', 'nginx', '-t', text=True)
        report['checks']['nginx_configuration'] = result.stdout + result.stderr
        for role in ('source', 'restore'):
            name = f'{prefix}-{role}'
            docker('run', '-d', '--name', name, '--network', 'none', '--memory', '1g',
                   '--cpus', '1', '-e', 'MYSQL_ROOT_PASSWORD=disposable-test-only',
                   'mysql:8.0.46', '--skip-log-bin', '--innodb-buffer-pool-size=64M')
            containers.append(name)
        for name in containers:
            for attempt in range(90):
                # mysqladmin ping can exit 0 on access denied or during the
                # temporary initialization server; require an authenticated TCP query.
                ready = subprocess.run(['docker', 'exec', name, 'mysql',
                                        '--protocol=TCP', '-h127.0.0.1',
                                        '-uroot', '-pdisposable-test-only', '-e', 'SELECT 1;'],
                                       capture_output=True)
                if ready.returncode == 0:
                    break
                time.sleep(1)
            else:
                raise RuntimeError('Disposable MySQL did not become ready.')
        source, restore = containers
        sql = ("CREATE DATABASE testtap; USE testtap; "
               "CREATE TABLE deployment_probe (id INT PRIMARY KEY, value VARCHAR(64)); "
               "INSERT INTO deployment_probe VALUES (1,'restore-verified');")
        docker('exec', '-i', source, 'mysql', '-uroot', '-pdisposable-test-only',
               input=sql, text=True)
        # The production backup command is exercised against an isolated fixture DB.
        dump = docker('exec', source, 'mysqldump', '-uroot', '-pdisposable-test-only',
                      '--single-transaction', '--no-tablespaces', '--databases', 'testtap').stdout
        docker('exec', '-i', restore, 'mysql', '-uroot', '-pdisposable-test-only', input=dump)
        actual = docker('exec', restore, 'mysql', '-uroot', '-pdisposable-test-only',
                        '--batch', '--skip-column-names', '-e',
                        'SELECT value FROM testtap.deployment_probe WHERE id=1;', text=True).stdout.strip()
        if actual != 'restore-verified':
            raise RuntimeError('Restored fixture data differs.')
        report['checks']['mysql_restore'] = 'MySQL 8.0.46 dump restored into a separate empty container; fixture value matches.'
        report['limitations'] = ['x86_64 containers; not ARM VM installation',
                                 'validates mysqldump/restore, not systemd timers, import archive or off-host backup']
        (output / 'results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report, indent=2))
    finally:
        # Only remove this invocation's containers, which have never mounted user data.
        for name in containers:
            if not name.startswith(prefix + '-'):
                raise RuntimeError('Refusing cleanup of unexpected container.')
            subprocess.run(['docker', 'rm', '-f', name], check=True, capture_output=True)


if __name__ == '__main__':
    main()
