#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/server"
if ! command -v python3 >/dev/null 2>&1; then
  echo "[TabCast] Python 3.10+ (python3) was not found. Install Python first." >&2
  exit 1
fi
exec python3 bootstrap.py "$@"
