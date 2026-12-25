#!/usr/bin/env bash
set -euo pipefail

if [[ ! ${SSH_ORIGINAL_COMMAND:-} =~ ^deploy\ ([a-f0-9]{40})\ (sha256:[a-f0-9]{64})\ ([a-zA-Z0-9_-]+)$ ]]; then
  echo 'Only deploy <full SHA> <sha256:digest> <registry user> is allowed.' >&2
  exit 64
fi
sha=${BASH_REMATCH[1]}
digest=${BASH_REMATCH[2]}
registry_user=${BASH_REMATCH[3]}
root=/home/deploy/testtap
repository=https://github.com/tranvanhuy13/TestTap.git
mkdir -p "$root/releases"
exec 9>"$root/shared/deploy.lock"
flock -w 900 9

head_sha=$(git ls-remote --exit-code "$repository" refs/heads/develop | cut -f1)
if [[ "$head_sha" != "$sha" ]]; then
  echo 'Refusing a commit that is not current develop.' >&2
  exit 75
fi

release=$(mktemp -d "$root/releases/ci-${sha}-XXXXXX")
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
  --connect-timeout 15 --max-time 300 --retry 3 \
  "https://codeload.github.com/tranvanhuy13/TestTap/tar.gz/$sha" -o "$release/source.tar.gz"
tar --extract --gzip --file "$release/source.tar.gz" --directory "$release" \
  --strip-components=1 --no-same-owner --no-same-permissions
test -f "$release/deploy/vps/blue_green.py"
export RELEASE_SHA="$sha"
export IMAGE_REFERENCE="ghcr.io/tranvanhuy13/testtap-api@$digest"
export TESTTAP_DEPLOY_ROOT="$root"
export DOCKER_CONFIG
DOCKER_CONFIG=$(mktemp -d "$root/shared/registry-auth-XXXXXX")
trap 'rm -f "$DOCKER_CONFIG/config.json"; rmdir "$DOCKER_CONFIG"' EXIT
# Short-lived Actions token arrives on stdin, never as an argument or log line.
docker login ghcr.io -u "$registry_user" --password-stdin >/dev/null
python3 "$release/deploy/vps/blue_green.py" "$release"
