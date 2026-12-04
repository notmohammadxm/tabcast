from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"


def copy_common(destination: Path) -> None:
    shutil.copytree(ROOT / "extension", destination / "extension")
    shutil.copytree(
        ROOT / "server",
        destination / "server",
        ignore=shutil.ignore_patterns(".venv", ".tools", "__pycache__", "*.pyc", "*.log"),
    )
    shutil.copy2(ROOT / "README.md", destination / "README.md")
    shutil.copy2(ROOT / "LICENSE", destination / "LICENSE")


def make_bundle(name: str, launcher: str) -> Path:
    staging = DIST / name
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    copy_common(staging)
    shutil.copy2(ROOT / launcher, staging / Path(launcher).name)
    if launcher.endswith(".sh"):
        (staging / Path(launcher).name).chmod(0o755)
    archive_base = DIST / name
    archive = Path(shutil.make_archive(str(archive_base), "zip", root_dir=DIST, base_dir=name))
    return archive


def main() -> None:
    DIST.mkdir(exist_ok=True)
    win = make_bundle("TabCast-Windows-x64", "Start.bat")
    linux = make_bundle("TabCast-Linux-x64", "Start.sh")
    print(f"Created: {win}")
    print(f"Created: {linux}")


if __name__ == "__main__":
    main()
