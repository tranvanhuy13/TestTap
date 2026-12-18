#!/usr/bin/env bash
set -euo pipefail
umask 077
backup_root=/var/backups/testtap
install -d -m 0700 "$backup_root"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
target="$backup_root/$stamp"
mkdir "$target"
trap 'echo "Backup failed; retain partial directory for inspection" >&2' ERR
mysqldump --user=root --single-transaction --no-tablespaces --databases testtap | gzip > "$target/database.sql.gz"
tar -C /var/lib/testtap -czf "$target/import.tar.gz" import
readlink -f /opt/testtap/current > "$target/release.txt"
(cd "$target" && sha256sum database.sql.gz import.tar.gz release.txt > SHA256SUMS)
touch "$target/COMPLETE"
echo "Backup complete: $target; copy encrypted off-host before public launch."
# No automatic deletion; monitor disk and apply an approved retention policy.
