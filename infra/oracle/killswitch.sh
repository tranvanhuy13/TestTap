#!/usr/bin/env bash
# Emergency OCI Internet Gateway ON/OFF shortcut for TestTap.
# Usage: ./infra/oracle/killswitch.sh [status|off|on]
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="$ROOT/artifacts/oracle/cli-venv/bin/python"
[[ -x "$PY" ]] || { echo "ERROR: Isolated OCI venv not found at $PY" >&2; exit 1; }
exec "$PY" "$ROOT/infra/oracle/oci_ops.py" killswitch "${1:-status}"
