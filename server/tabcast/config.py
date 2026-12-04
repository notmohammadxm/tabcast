from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlsplit

_RESOLUTION = re.compile(r"^(\d{3,4})x(\d{3,4})$")
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.json"


@dataclass(frozen=True)
class StreamConfig:
    rtmp_url: str
    stream_key: str
    width: int = 1920
    height: int = 1080
    fps: int = 30
    video_bitrate_kbps: int = 4500
    audio_bitrate_kbps: int = 128
    port: int = 8765

    @property
    def destination(self) -> str:
        # Keep the RTMP application URL separate from the stream identifier.
        return self.rtmp_url.rstrip("/")

    @property
    def playpath(self) -> str:
        return self.stream_key

    @property
    def safe_destination(self) -> str:
        parsed = urlsplit(self.rtmp_url)
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}/[STREAM_KEY_REDACTED]"


def validate_rtmp_url(value: str) -> str:
    value = value.strip()
    parsed = urlsplit(value)
    if parsed.scheme.lower() not in {"rtmp", "rtmps"} or not parsed.netloc:
        raise ValueError("Enter a valid rtmp:// or rtmps:// publish URL.")
    if parsed.username or parsed.password:
        raise ValueError("Do not put credentials in the publish URL; use the Stream Key field.")
    if parsed.query or parsed.fragment:
        raise ValueError("Put the stream key in the separate Stream Key field, not in the publish URL query.")
    return value.rstrip("/")


def validate_stream_key(value: str) -> str:
    # Do not parse this value as a URL. Some ingest providers issue signed
    # playpaths such as <token>?s=<signature>; FFmpeg receives it via
    # -rtmp_playpath so '?' is data, not a URL query delimiter.
    value = value.strip()
    if not value:
        raise ValueError("Stream Key cannot be empty.")
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ValueError("Stream Key cannot contain whitespace or control characters.")
    return value


def parse_resolution(value: str) -> tuple[int, int]:
    match = _RESOLUTION.fullmatch(value.strip().lower())
    if not match:
        raise ValueError("Resolution must look like 1920x1080.")
    width, height = map(int, match.groups())
    if not (320 <= width <= 3840 and 240 <= height <= 2160):
        raise ValueError("Resolution must be between 320x240 and 3840x2160.")
    if width % 2 or height % 2:
        raise ValueError("Width and height must be even numbers for yuv420p H.264 output.")
    return width, height


def validate_int(value: str | int, label: str, minimum: int, maximum: int) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a whole number.") from exc
    if not minimum <= result <= maximum:
        raise ValueError(f"{label} must be between {minimum} and {maximum}.")
    return result


def config_from_dict(data: dict) -> StreamConfig:
    if not isinstance(data, dict):
        raise ValueError("The JSON configuration must contain an object.")
    rtmp_url = validate_rtmp_url(str(data.get("rtmp_url", "")))
    stream_key = validate_stream_key(str(data.get("stream_key", "")))
    width, height = parse_resolution(f'{data.get("width", 1920)}x{data.get("height", 1080)}')
    return StreamConfig(
        rtmp_url=rtmp_url,
        stream_key=stream_key,
        width=width,
        height=height,
        fps=validate_int(data.get("fps", 30), "FPS", 15, 60),
        video_bitrate_kbps=validate_int(data.get("video_bitrate_kbps", 4500), "Video bitrate", 500, 20000),
        audio_bitrate_kbps=validate_int(data.get("audio_bitrate_kbps", 128), "Audio bitrate", 64, 320),
        port=8765,
    )


def load_config(path: str | Path = DEFAULT_CONFIG_PATH) -> StreamConfig:
    config_path = Path(path)
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{config_path} is not valid JSON (line {exc.lineno}, column {exc.colno}).") from exc
    except OSError as exc:
        raise ValueError(f"Could not read configuration file {config_path}: {exc}") from exc
    return config_from_dict(data)


def save_config(config: StreamConfig, path: str | Path = DEFAULT_CONFIG_PATH) -> Path:
    config_path = Path(path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = config_path.with_name(config_path.name + ".tmp")
    payload = json.dumps(asdict(config), ensure_ascii=False, indent=2) + "\n"
    try:
        temporary.write_text(payload, encoding="utf-8")
        if os.name != "nt":
            os.chmod(temporary, 0o600)
        temporary.replace(config_path)
        if os.name != "nt":
            os.chmod(config_path, 0o600)
    finally:
        temporary.unlink(missing_ok=True)
    return config_path
