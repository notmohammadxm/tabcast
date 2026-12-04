#!/usr/bin/env python3
"""Create an isolated environment, install dependencies once, and launch TabCast."""
from __future__ import annotations

import os
import platform
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
READY_MARKER = VENV / ".tabcast-dependencies-ready"


def venv_python() -> Path:
    if os.name == "nt":
        return VENV / "Scripts" / "python.exe"
    return VENV / "bin" / "python"


def main() -> int:
    if sys.version_info < (3, 10):
        print("TabCast requires Python 3.10 or newer. Detected:", platform.python_version())
        return 2

    executable = venv_python()
    if not executable.exists():
        print("[TabCast] Creating isolated Python environment…")
        venv.EnvBuilder(with_pip=True, clear=False).create(VENV)

    if not READY_MARKER.exists():
        print("[TabCast] Installing Python dependencies (first launch)…")
        command = [str(executable), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(ROOT / "requirements.txt")]
        try:
            subprocess.run(command, check=True)
            READY_MARKER.touch()
        except subprocess.CalledProcessError as exc:
            print("[TabCast] Dependency installation failed. Check your internet connection and Python/pip installation.")
            return exc.returncode or 1

    return subprocess.call([str(executable), str(ROOT / "run.py"), *sys.argv[1:]], cwd=ROOT)


if __name__ == "__main__":
    raise SystemExit(main())
