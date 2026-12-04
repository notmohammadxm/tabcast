from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

_RESOLUTION = re.compile(r"^(\d{3,4})x(\d{3,4})$")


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
        return f"{self.rtmp_url.rstrip('/')}/{self.stream_key.lstrip('/')}"

    @property
    def safe_destination(self) -> str:
        parsed = urlsplit(self.rtmp_url)
        return f"{parsed.scheme}://{parsed.netloc}/[STREAM_KEY_REDACTED]"


def validate_rtmp_url(value: str) -> str:
    value = value.strip()
    parsed = urlsplit(value)
    if parsed.scheme not in {"rtmp", "rtmps"} or not parsed.netloc:
        raise ValueError("Enter a valid rtmp:// or rtmps:// publish URL.")
    if parsed.username or parsed.password:
        raise ValueError("Do not put credentials in the publish URL; use the Stream Key field.")
    if parsed.query or parsed.fragment:
        raise ValueError("Put the stream key in the separate Stream Key field, not in URL query parameters.")
    return value.rstrip("/")


def validate_stream_key(value: str) -> str:
    value = value.strip().strip("/")
    if not value:
        raise ValueError("Stream Key cannot be empty.")
    if any(ch.isspace() for ch in value) or any(ch in value for ch in "?#\\"):
        raise ValueError("Stream Key cannot contain whitespace or URL query/fragment characters.")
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


def validate_int(value: str, label: str, minimum: int, maximum: int) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a whole number.") from exc
    if not minimum <= result <= maximum:
        raise ValueError(f"{label} must be between {minimum} and {maximum}.")
    return result
