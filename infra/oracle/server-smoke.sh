#!/usr/bin/env bash
# Read-only verification after install; never prints environment/secrets.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo 'Run as root' >&2; exit 1; }
for service in mysql nginx testtap-api testtap-expiry; do
  systemctl is-active --quiet "$service"
done
systemctl is-enabled --quiet testtap-backup.timer
curl --fail --silent --show-error http://127.0.0.1:8080/api/health/ready
curl --fail --silent --show-error http://127.0.0.1:8080/history >/dev/null
mysql --user=root --batch --skip-column-names -e 'SELECT VERSION();' | grep -E '^8\.0\.'
listeners=$(ss -H -lnt)
for port in 3306 8000 8080; do
  addresses=$(awk -v port=":$port" '$4 ~ (port "$") { print $4 }' <<< "$listeners")
  [[ -n "$addresses" ]] || { echo "Missing listener $port" >&2; exit 1; }
  while IFS= read -r address; do
    [[ $address == "127.0.0.1:$port" || $address == "[::1]:$port" ]] || {
      echo "Non-loopback listener on protected port $port" >&2; exit 1;
    }
  done <<< "$addresses"
done
[[ $(stat -c '%a' /etc/testtap/app.env) == 600 ]]
[[ $(stat -c '%U' /etc/testtap/app.env) == root ]]
latest=$(find /var/backups/testtap -mindepth 2 -maxdepth 2 -name COMPLETE -printf '%h\n' | sort | tail -1)
[[ -n "$latest" ]]
(cd "$latest" && sha256sum --check SHA256SUMS)
echo 'Server smoke passed; not a substitute for guest/account E2E or off-host restore.'
