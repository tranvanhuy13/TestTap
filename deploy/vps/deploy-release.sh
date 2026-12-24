#!/usr/bin/env bash
set -euo pipefail

root=${TESTTAP_DEPLOY_ROOT:-/home/deploy/testtap}
release=${1:?Release directory required}
[[ ${RELEASE_SHA:-} =~ ^[a-f0-9]{40}$ ]]
[[ "$release" == "$root/releases/ci-${RELEASE_SHA}-"* ]]
[[ -d "$release" && ! -L "$release" ]]
cd "$release"
export TESTTAP_SHARED_DIR="$root/shared"

python3 - <<'PY'
from pathlib import Path
import os
import re
shared = Path(os.environ['TESTTAP_SHARED_DIR'])
def values(name):
    return dict(line.split('=', 1) for line in (shared / name).read_text().splitlines()
                if '=' in line and not line.lstrip().startswith('#'))
app = values('app.env')
if app.get('DATABASE_URL', '').strip().strip('\"\''):
    raise SystemExit('This pipeline only supports the no-database phase.')
if app.get('APP_ORIGIN') != 'https://testtap.io.vn' or app.get('COOKIE_SECURE') != 'true':
    raise SystemExit('Production origin and secure cookies are required.')
if not re.fullmatch(r'[a-f0-9]{64}', values('gateway.env').get('TESTTAP_GATEWAY_TOKEN', '')):
    raise SystemExit('Gateway secret is missing or invalid.')
PY

previous=$(readlink -f "$root/current" 2>/dev/null || true)
docker image inspect sha256:bcf827a02d06eeb4e25a21ebaef430be535b865899b1d81a73990531192c05f8 >/dev/null
docker build --platform linux/amd64 --target runtime -t "testtap-api:$RELEASE_SHA" .
printf 'RELEASE_SHA=%s\n' "$RELEASE_SHA" > deploy/vps/.env
cd deploy/vps
docker compose -f compose.ci.yml config --quiet
docker compose -f compose.ci.yml run --rm --no-deps caddy \
  caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile

head_sha=$(git ls-remote --exit-code https://github.com/tranvanhuy13/TestTap.git refs/heads/develop | cut -f1)
[[ "$head_sha" == "$RELEASE_SHA" ]] || { echo 'Newer develop exists; rollout skipped.' >&2; exit 75; }

rollback() {
  echo 'Rollout failed; attempting previous application release.' >&2
  if [[ "$previous" != "$root/releases/"* || ! -d "$previous/deploy/vps" ]]; then
    echo 'No usable previous release; manual recovery required.' >&2
    return 1
  fi
  (
    unset RELEASE_SHA
    cd "$previous/deploy/vps"
    if [[ -f compose.ci.yml ]]; then
      docker compose -f compose.ci.yml up -d --wait --wait-timeout 120 api caddy
    else
      docker compose -f compose.web.yml -f compose.gateway.yml up -d --wait --wait-timeout 120 api caddy
    fi
    python3 "$release/deploy/vps/smoke_gateway.py"
  )
}

if ! docker compose -f compose.ci.yml up -d --wait --wait-timeout 120 api caddy; then
  rollback || true
  exit 1
fi
if ! python3 smoke_gateway.py; then
  rollback || true
  exit 1
fi

docker image inspect "testtap-api:$RELEASE_SHA" --format '{{.Id}}' > deployed-image.txt
ln -sfn "$release" "$root/current.next"
mv -Tf "$root/current.next" "$root/current"
printf 'Deployed API commit %s; DB and workers remain disabled.\n' "$RELEASE_SHA"
