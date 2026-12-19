"""Initialize a fresh server DB without exposing generated credentials."""
import os
from pathlib import Path
import secrets
import subprocess


def initialize(destination):
    if destination.exists():
        raise SystemExit('Existing configuration found; refusing to replace credentials.')
    existing = subprocess.run(
        ['mysql', '--user=root', '--batch', '--skip-column-names'],
        input="SELECT SCHEMA_NAME FROM INFORMATION_SCHEMA.SCHEMATA WHERE SCHEMA_NAME='testtap';",
        text=True, check=True, capture_output=True,
    )
    if existing.stdout.strip():
        raise SystemExit('Existing testtap database found; use migration runbook.')
    password = secrets.token_hex(32)
    # Generated hex characters cannot escape SQL or the environment-file value.
    sql = (
        "CREATE DATABASE testtap CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
        f"CREATE USER 'testtap'@'127.0.0.1' IDENTIFIED BY '{password}';"
        "GRANT ALL PRIVILEGES ON testtap.* TO 'testtap'@'127.0.0.1';"
    )
    subprocess.run(['mysql', '--user=root'], input=sql, text=True, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        stream.write(
            f'DATABASE_URL=mysql+pymysql://testtap:{password}@127.0.0.1:3306/testtap?charset=utf8mb4\n'
            'APP_ORIGIN=http://127.0.0.1:8080\nCOOKIE_SECURE=false\n'
            'IMPORT_DATA_ROOT=/var/lib/testtap/import\n'
            f'ADMIN_CRAWL_TOKEN={secrets.token_hex(32)}\n'
        )
    print('Fresh database and internal-preview configuration initialized; credentials not displayed.')


if __name__ == '__main__':
    initialize(Path('/etc/testtap/app.env'))
