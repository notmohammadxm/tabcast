#!/usr/bin/env python3
"""Create an isolated environment, repair/install dependencies, and launch TabCast."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"


def venv_python() -> Path:
    if os.name == "nt":
        return VENV / "Scripts" / "python.exe"
    return VENV / "bin" / "python"


def main() -> int:
    if sys.version_info < (3, 10):
        print(f"[TabCast] Python 3.10 or newer is required. Detected: {platform.python_version()}")
        return 2

    executable = venv_python()
    if not executable.exists():
        print("[TabCast] Creating isolated Python environment…")
        try:
            venv.EnvBuilder(with_pip=True, clear=False).create(VENV)
        except (OSError, subprocess.SubprocessError) as first_error:
            if sys.platform.startswith("linux") and shutil.which("apt-get") and shutil.which("sudo"):
                print("[TabCast] Python venv support is missing. Trying to install python3-venv automatically…")
                try:
                    subprocess.run(["sudo", "apt-get", "update"], check=True)
                    subprocess.run(["sudo", "apt-get", "install", "-y", "python3-venv", "python3-pip"], check=True)
                    if VENV.exists():
                        shutil.rmtree(VENV, ignore_errors=True)
                    venv.EnvBuilder(with_pip=True, clear=False).create(VENV)
                except (OSError, subprocess.SubprocessError) as install_error:
                    print(f"[TabCast] Automatic venv setup failed: {install_error}")
                    return 1
            else:
                print(f"[TabCast] Could not create the virtual environment: {first_error}")
                print("[TabCast] Install the Python venv/pip package for your distribution, then run Start again.")
                return 1

    print("[TabCast] Checking/installing Python dependencies…")
    command = [
        str(executable), "-m", "pip", "install",
        "--disable-pip-version-check",
        "--retries", "3",
        "--timeout", "20",
        "-r", str(ROOT / "requirements.txt"),
    ]
    try:
        subprocess.run(command, check=True)
    except subprocess.CalledProcessError as exc:
        print("[TabCast] Dependency installation failed.")
        print("[TabCast] Check the internet connection, then run Start again; installation will be retried.")
        return exc.returncode or 1

    print("[TabCast] Launching backend…")
    return subprocess.call([str(executable), str(ROOT / "run.py"), *sys.argv[1:]], cwd=ROOT)


if __name__ == "__main__":
    raise SystemExit(main())
