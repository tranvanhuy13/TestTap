#!/usr/bin/env bash
# Real Caddy graceful reload and rollback on an isolated Docker network.
set -euo pipefail
prefix="testtap-switch-qa-$$"
network="$prefix-net"
temp=$(mktemp -d)
cleanup() {
  docker rm -f "$prefix-edge" "$prefix-old" "$prefix-new" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
  rm -rf "$temp"
}
trap cleanup EXIT
mkdir -p "$temp/edge" "$temp/old" "$temp/new"
printf 'old\n' > "$temp/old/index.html"
printf 'new\n' > "$temp/new/index.html"
docker network create "$network" >/dev/null
for colour in old new; do
  docker run -d --name "$prefix-$colour" --network "$network" \
    -v "$temp/$colour:/srv:ro" -w /srv "${PYTHON_IMAGE:-python:3.12-slim-bookworm}" \
    python -m http.server 8000 >/dev/null
done
config() {
  printf '{\n admin unix//run/caddy-admin.sock\n}\n:8080 {\n reverse_proxy %s:8000\n}\n' "$1" > "$temp/edge/Caddyfile.next"
  mv "$temp/edge/Caddyfile.next" "$temp/edge/Caddyfile"
}
config "$prefix-old"
docker run -d --name "$prefix-edge" --network "$network" \
  -v "$temp/edge:/etc/caddy:ro" "${CADDY_IMAGE:-caddy:2.9-alpine}" >/dev/null
read_route() {
  docker exec "$prefix-old" python -c "import urllib.request; print(urllib.request.urlopen('http://$prefix-edge:8080',timeout=3).read().decode().strip())"
}
for attempt in $(seq 1 20); do
  if [[ $(read_route 2>/dev/null || true) == old ]]; then break; fi
  sleep 1
done
[[ $(read_route) == old ]]
edge_id=$(docker inspect "$prefix-edge" --format '{{.Id}}')
reload() {
  docker exec "$prefix-edge" caddy reload --address unix//run/caddy-admin.sock \
    --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null
}
config "$prefix-new"
reload
[[ $(read_route) == new ]]
[[ $(docker inspect "$prefix-old" --format '{{.State.Running}}') == true ]]
echo 'PASS switch sends traffic to new API while old remains running'
config "$prefix-old"
reload
[[ $(read_route) == old ]]
echo 'PASS rollback restores old API without restarting edge'
printf 'invalid configuration {\n' > "$temp/edge/Caddyfile"
if reload 2>/dev/null; then echo 'Invalid config unexpectedly accepted' >&2; exit 1; fi
[[ $(read_route) == old ]]
echo 'PASS rejected reload preserves last working traffic'
config "$prefix-new"
reload
[[ $(read_route) == new ]]
[[ $(docker inspect "$prefix-edge" --format '{{.Id}}') == "$edge_id" ]]
docker stop "$prefix-old" >/dev/null
[[ $(docker exec "$prefix-new" python -c "import urllib.request; print(urllib.request.urlopen('http://$prefix-edge:8080').read().decode().strip())") == new ]]
echo 'PASS stop old after successful switch; new API remains reachable'
