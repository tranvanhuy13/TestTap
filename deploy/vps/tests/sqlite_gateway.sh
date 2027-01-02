#!/usr/bin/env bash
# Exercise SQLite-mode gateway routing on an isolated Docker network.
set -euo pipefail
prefix="testtap-sqlite-qa-$$"
network="$prefix-net"
temp=$(mktemp -d)
cleanup() {
  docker rm -f "$prefix-edge" "$prefix-api" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
  rm -rf "$temp"
}
trap cleanup EXIT
mkdir -p "$temp/edge"
cat > "$temp/server.py" <<'PY'
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get('X-TestTap-Gateway'):
            self.send_error(500)
            return
        body = json.dumps([] if self.path == '/api/exams' else {
            'status': 'alive' if self.path.endswith('/live') else 'ready'}).encode()
        self.send_response(401 if self.path == '/admin/crawl' or self.path.startswith('/api/admin/') else 200)
        self.end_headers()
        self.wfile.write(body)
HTTPServer(('0.0.0.0', 8000), Handler).serve_forever()
PY
sed -e 's|api.testtap.io.vn|:8080|' -e "s|api:8000|$prefix-api:8000|g" \
  deploy/vps/gateway.sqlite.caddy > "$temp/edge/Caddyfile"
docker network create "$network" >/dev/null
docker run -d --name "$prefix-api" --network "$network" \
  -v "$temp/server.py:/server.py:ro" python:3.12-slim-bookworm python /server.py >/dev/null
docker run -d --name "$prefix-edge" --network "$network" \
  -e TESTTAP_GATEWAY_TOKEN=synthetic-gateway \
  -v "$temp/edge:/etc/caddy:ro" caddy:2.9-alpine >/dev/null
for attempt in $(seq 1 20); do
  if docker exec "$prefix-api" python -c "import urllib.request; urllib.request.urlopen('http://$prefix-edge:8080/api/health/live',timeout=2)" 2>/dev/null; then
    break
  fi
  # An unauthenticated 404 is expected; wait only for Caddy to be running.
  if docker logs "$prefix-edge" 2>&1 | grep -q 'serving initial configuration'; then break; fi
  sleep 1
done
docker exec -i "$prefix-api" python - "$prefix-edge" <<'PY'
import json
import sys
from urllib.request import Request, urlopen
from urllib.error import HTTPError
origin = 'http://' + sys.argv[1] + ':8080'
for path, token, expected in [
    ('/api/health/live', False, 404), ('/api/health/live', True, 200),
    ('/api/health/ready', True, 200), ('/api/exams', True, 200),
    ('/api/auth/me', True, 200), ('/admin/crawl', False, 404), ('/admin/crawl', True, 401),
    ('/api/admin/crawl/sources', False, 404), ('/api/admin/crawl/sources', True, 401),
    ('/api/admin/jobs', True, 404), ('/api/admin/ocr', True, 404),
    ('/api/admin/users', False, 404), ('/api/admin/users', True, 401),
    ('/api/admin/users/qa/status', True, 401),
    ('/api/admin/attempts', True, 401), ('/api/admin/audit', True, 401),
    ('/api/admin/feedback', False, 404), ('/api/admin/feedback', True, 401),
    ('/api/admin/question-reports', False, 404), ('/api/admin/question-reports', True, 401),
    ('/api/admin/question-reports/rep-123', True, 401),
    ('/api/question-reports', True, 200),
    ('/api/study-sessions', True, 200),
]:
    try:
        response = urlopen(Request(origin + path, headers={
            'X-TestTap-Gateway': 'synthetic-gateway'} if token else {}), timeout=5)
    except HTTPError as error:
        response = error
    with response:
        assert response.code == expected, (path, response.code)
        if path == '/api/exams' and expected == 200:
            assert json.load(response) == []
    print('PASS SQLite gateway', path, expected)
PY
