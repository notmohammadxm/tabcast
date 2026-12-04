#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
cd "$SCRIPT_DIR/server"

find_usable_python() {
  local candidate
  for candidate in python3 python3.13 python3.12 python3.11 python3.10; do
    if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)' >/dev/null 2>&1; then
      command -v "$candidate"
      return 0
    fi
  done
  return 1
}

PYTHON_BIN="$(find_usable_python || true)"
if [[ -z "$PYTHON_BIN" ]]; then
  echo "[TabCast] Python 3.10+ not found. Trying the system package manager..."
  if command -v apt-get >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y python3 python3-venv python3-pip
  elif command -v dnf >/dev/null 2>&1; then
    sudo dnf install -y python3 python3-pip
  elif command -v zypper >/dev/null 2>&1; then
    sudo zypper --non-interactive install python3 python3-pip
  elif command -v pacman >/dev/null 2>&1; then
    sudo pacman -Sy --noconfirm python python-pip
  elif command -v apk >/dev/null 2>&1; then
    sudo apk add python3 py3-pip py3-virtualenv
  else
    echo "[TabCast] Unsupported package manager. Install Python 3.10+ and its venv/pip packages." >&2
    exit 1
  fi
  PYTHON_BIN="$(find_usable_python || true)"
fi

if [[ -z "$PYTHON_BIN" ]]; then
  echo "[TabCast] Python installation did not provide Python 3.10+. Install it manually and retry." >&2
  exit 1
fi

if ! "$PYTHON_BIN" -m ensurepip --version >/dev/null 2>&1; then
  echo "[TabCast] Python's venv/pip bootstrap component is missing. Trying to install it..."
  if command -v apt-get >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y python3-venv python3-pip
  elif command -v dnf >/dev/null 2>&1; then
    sudo dnf install -y python3-pip
  elif command -v zypper >/dev/null 2>&1; then
    sudo zypper --non-interactive install python3-pip
  else
    echo "[TabCast] Could not automatically install ensurepip/venv support. Install the matching Python venv package and retry." >&2
    exit 1
  fi
fi

if ! "$PYTHON_BIN" -m ensurepip --version >/dev/null 2>&1; then
  echo "[TabCast] Python venv/pip support is still unavailable. Check your distribution's python3-venv package." >&2
  exit 1
fi

exec "$PYTHON_BIN" bootstrap.py "$@"
