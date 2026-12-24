#!/usr/bin/env bash
set -euo pipefail

if [[ ! ${SSH_ORIGINAL_COMMAND:-} =~ ^deploy\ ([a-f0-9]{40})$ ]]; then
  echo 'Only deploy <full commit SHA> is allowed for this SSH identity.' >&2
  exit 64
fi
sha=${BASH_REMATCH[1]}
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
test -f "$release/deploy/vps/deploy-release.sh"
export RELEASE_SHA="$sha"
export TESTTAP_DEPLOY_ROOT="$root"
bash "$release/deploy/vps/deploy-release.sh" "$release"
