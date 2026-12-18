#!/usr/bin/env bash
# Run as root on a fresh Ubuntu 24.04 VM after copying a prepared release.
set -euo pipefail
umask 027
[[ $EUID -eq 0 ]] || { echo 'Run as root' >&2; exit 1; }
release=$(realpath "${1:?Pass the extracted release directory}")
[[ $release == /opt/testtap/releases/* && -f $release/uv.lock && -f $release/frontend/dist/index.html ]] || exit 1
source /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 ]] || { echo 'Ubuntu 24.04 required' >&2; exit 1; }
[[ ! -e /opt/testtap/current && ! -e /etc/testtap/app.env ]] || { echo 'Fresh install only; use release/rollback runbook' >&2; exit 1; }
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y nginx mysql-server-8.0 python3.12 python3.12-venv ca-certificates curl
systemctl enable --now mysql
mysql --user=root --batch --skip-column-names -e 'SELECT VERSION();' | grep -E '^8\.0\.'
getent passwd testtap >/dev/null || useradd --system --home-dir /var/lib/testtap --shell /usr/sbin/nologin testtap
install -d -o testtap -g testtap -m 0700 /var/lib/testtap/import
install -d -m 0755 /opt/testtap/tools
python3.12 -m venv /opt/testtap/tools/venv
/opt/testtap/tools/venv/bin/pip install uv==0.12.1
cd "$release"
/opt/testtap/tools/venv/bin/uv sync --locked --no-dev --python /usr/bin/python3.12
chmod -R a+rX "$release"
python3.12 infra/oracle/initialize.py
ln -s "$release" /opt/testtap/current
install -m 0644 infra/oracle/testtap-*.service infra/oracle/testtap-*.timer /etc/systemd/system/
systemctl daemon-reload
systemctl start testtap-migrate.service
install -m 0644 infra/oracle/nginx-internal.conf /etc/nginx/conf.d/testtap.conf
# Remove only the stock site's enabled symlink; retain its source configuration.
if [[ -L /etc/nginx/sites-enabled/default ]]; then unlink /etc/nginx/sites-enabled/default; fi
nginx -t
systemctl enable --now testtap-api.service testtap-expiry.service testtap-backup.timer
# Import timer is deliberately opt-in until recovery and source rights are verified.
systemctl restart nginx
curl --fail --retry 10 --retry-delay 2 --retry-connrefused http://127.0.0.1:8080/api/health/ready
systemctl start testtap-backup.service
echo 'Internal preview installed. No public HTTP listener, OAuth client, exam publication or destructive cleanup enabled.'
