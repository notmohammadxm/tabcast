from __future__ import annotations

import hashlib
import os
import platform
import re
import shutil
import subprocess
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / ".tools"


def pairing_code() -> str:
    import secrets
    return f"{secrets.randbelow(1_000_000):06d}"


def _check_ffmpeg(executable: str, require_rtmps: bool = False) -> tuple[bool, str]:
    try:
        encoders = subprocess.run([executable, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=20, check=False)
        protocols = subprocess.run([executable, "-hide_banner", "-protocols"], capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"Unable to inspect FFmpeg: {exc}"
    encoder_text = encoders.stdout + encoders.stderr
    protocol_text = protocols.stdout + protocols.stderr
    missing = []
    if "libx264" not in encoder_text:
        missing.append("libx264 encoder")
    required_protocols = ["rtmp"] + (["rtmps"] if require_rtmps else [])
    unsupported_protocols = [
        protocol for protocol in required_protocols
        if not re.search(rf"(?m)^\s*{protocol}\s*$", protocol_text)
    ]
    if unsupported_protocols:
        missing.append("required RTMP protocol support (missing " + ", ".join(unsupported_protocols) + ")")
    if missing:
        return False, "missing " + " and ".join(missing)
    return True, "ready"


def _download(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    print(f"[TabCast] Downloading {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "TabCast/0.1.0"})
    with urllib.request.urlopen(request, timeout=60) as response, destination.open("wb") as output:
        total = int(response.headers.get("Content-Length", "0") or 0)
        received = 0
        while block := response.read(1024 * 1024):
            output.write(block)
            received += len(block)
            if total:
                print(f"\r[TabCast] {received * 100 // total:3d}%", end="", flush=True)
    print()


def _ensure_windows_ffmpeg(require_rtmps: bool = False) -> str:
    if platform.machine().lower() not in {"amd64", "x86_64", "x64"}:
        raise RuntimeError("Automatic FFmpeg download currently supports Windows x64 only.")
    target = TOOLS_DIR / "ffmpeg" / "ffmpeg.exe"
    if target.exists():
        ok, _ = _check_ffmpeg(str(target), require_rtmps=require_rtmps)
        if ok:
            return str(target)

    archive = TOOLS_DIR / "ffmpeg-release-essentials.zip"
    checksum_file = TOOLS_DIR / "ffmpeg-release-essentials.zip.sha256"
    base = "https://www.gyan.dev/ffmpeg/builds/"
    _download(base + "ffmpeg-release-essentials.zip", archive)
    _download(base + "ffmpeg-release-essentials.zip.sha256", checksum_file)
    expected_match = re.search(r"\b([a-fA-F0-9]{64})\b", checksum_file.read_text(encoding="utf-8", errors="replace"))
    if not expected_match:
        raise RuntimeError("Could not read the FFmpeg SHA-256 checksum from the build provider.")
    actual = hashlib.sha256(archive.read_bytes()).hexdigest()
    if actual.lower() != expected_match.group(1).lower():
        archive.unlink(missing_ok=True)
        raise RuntimeError("FFmpeg archive checksum verification failed; the download was discarded.")

    with zipfile.ZipFile(archive) as zipped:
        executable_members = [
            name for name in zipped.namelist()
            if name.lower().endswith("/bin/ffmpeg.exe")
        ]
        if not executable_members:
            raise RuntimeError("Downloaded Windows FFmpeg archive did not contain ffmpeg.exe.")
        bin_prefix = executable_members[0][:-len("ffmpeg.exe")]
        target.parent.mkdir(parents=True, exist_ok=True)
        # Gyan's Essentials package is a shared build: keep its companion DLLs
        # beside ffmpeg.exe or the executable will fail to launch on Windows.
        for member_name in zipped.namelist():
            if not member_name.startswith(bin_prefix) or member_name.endswith("/"):
                continue
            relative_name = member_name[len(bin_prefix):]
            if not relative_name or Path(relative_name).name != relative_name:
                continue
            suffix = Path(relative_name).suffix.lower()
            if suffix not in {".exe", ".dll"}:
                continue
            (target.parent / relative_name).write_bytes(zipped.read(member_name))
    archive.unlink(missing_ok=True)
    checksum_file.unlink(missing_ok=True)
    return str(target)


def _ensure_linux_ffmpeg(require_rtmps: bool = False) -> str:
    machine = platform.machine().lower()
    if machine not in {"x86_64", "amd64"}:
        raise RuntimeError("Automatic FFmpeg download currently supports Linux x86_64 only; install a full FFmpeg build manually for this architecture.")
    target = TOOLS_DIR / "ffmpeg" / "ffmpeg"
    if target.exists():
        ok, _ = _check_ffmpeg(str(target), require_rtmps=require_rtmps)
        if ok:
            return str(target)

    archive = TOOLS_DIR / "ffmpeg-git-amd64-static.tar.xz"
    checksum_file = TOOLS_DIR / "ffmpeg-git-amd64-static.tar.xz.md5"
    base = "https://johnvansickle.com/ffmpeg/builds/"
    _download(base + archive.name, archive)
    _download(base + checksum_file.name, checksum_file)
    match = re.search(r"\b([a-fA-F0-9]{32})\b", checksum_file.read_text(encoding="utf-8", errors="replace"))
    if not match:
        raise RuntimeError("Could not read the FFmpeg MD5 checksum from the build provider.")
    digest = hashlib.md5(archive.read_bytes()).hexdigest()  # nosec: provider only publishes MD5; detects transfer corruption
    if digest.lower() != match.group(1).lower():
        archive.unlink(missing_ok=True)
        raise RuntimeError("FFmpeg archive checksum verification failed; the download was discarded.")

    target.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, mode="r:xz") as tar:
        ffmpeg_member = next((member for member in tar.getmembers() if member.isfile() and Path(member.name).name == "ffmpeg"), None)
        if ffmpeg_member is None:
            raise RuntimeError("Downloaded Linux FFmpeg archive did not contain the ffmpeg executable.")
        source = tar.extractfile(ffmpeg_member)
        if source is None:
            raise RuntimeError("Could not extract ffmpeg from the downloaded archive.")
        with source, target.open("wb") as output:
            shutil.copyfileobj(source, output)
    target.chmod(0o755)
    archive.unlink(missing_ok=True)
    checksum_file.unlink(missing_ok=True)
    return str(target)


def find_ffmpeg(require_rtmps: bool = False) -> str:
    """Find a suitable system/wheel binary, then download a platform build if needed."""
    candidates: list[str] = []
    system = shutil.which("ffmpeg")
    if system:
        candidates.append(system)
    try:
        import imageio_ffmpeg
        wheel_binary = imageio_ffmpeg.get_ffmpeg_exe()
        if wheel_binary not in candidates:
            candidates.append(wheel_binary)
    except Exception:
        pass

    failures: list[str] = []
    for candidate in candidates:
        ok, detail = _check_ffmpeg(candidate, require_rtmps=require_rtmps)
        if ok:
            return candidate
        failures.append(f"{candidate}: {detail}")

    print("[TabCast] No compatible FFmpeg found; downloading a platform build…")
    if os.name == "nt":
        downloaded = _ensure_windows_ffmpeg(require_rtmps=require_rtmps)
    elif sys_platform_linux():
        downloaded = _ensure_linux_ffmpeg(require_rtmps=require_rtmps)
    else:
        raise RuntimeError("Automatic FFmpeg setup supports Windows x64 and Linux x86_64. Install FFmpeg with libx264 and RTMP support on this platform.\n" + "\n".join(failures))
    ok, detail = _check_ffmpeg(downloaded, require_rtmps=require_rtmps)
    if not ok:
        raise RuntimeError(f"Downloaded FFmpeg is not suitable ({detail}). Install a full FFmpeg build with libx264 and RTMP support manually.")
    return downloaded


def sys_platform_linux() -> bool:
    return platform.system().lower() == "linux"


def verify_ffmpeg(executable: str, require_rtmps: bool = False) -> tuple[bool, str]:
    ok, detail = _check_ffmpeg(executable, require_rtmps=require_rtmps)
    if not ok:
        return False, f"FFmpeg {detail}. A full build with libx264 and the selected RTMP/RTMPS protocol is required."
    try:
        version = subprocess.run([executable, "-version"], capture_output=True, text=True, timeout=10, check=False)
        first_line = (version.stdout or version.stderr).splitlines()[0]
    except Exception:
        first_line = "FFmpeg"
    return True, first_line
