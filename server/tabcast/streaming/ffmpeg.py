from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EncodingOptions:
    width: int
    height: int
    fps: int
    video_bitrate_kbps: int
    audio_bitrate_kbps: int


def build_ffmpeg_command(
    executable: str,
    options: EncodingOptions,
    destination: str,
    playpath: str | None = None,
) -> list[str]:
    width, height = options.width, options.height
    scale_filter = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1"
    )
    command = [
        executable,
        "-hide_banner", "-loglevel", "warning", "-nostats",
        "-thread_queue_size", "512",
        "-f", "webm", "-i", "pipe:0",
        "-map", "0:v:0", "-map", "0:a:0?",
        "-vf", scale_filter,
        "-r", str(options.fps),
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-tune", "zerolatency",
        "-pix_fmt", "yuv420p",
        "-profile:v", "high",
        "-g", str(options.fps * 2),
        "-keyint_min", str(options.fps * 2),
        "-b:v", f"{options.video_bitrate_kbps}k",
        "-maxrate", f"{options.video_bitrate_kbps}k",
        "-bufsize", f"{options.video_bitrate_kbps * 2}k",
        "-c:a", "aac",
        "-b:a", f"{options.audio_bitrate_kbps}k",
        "-ar", "44100", "-ac", "2",
        "-flvflags", "no_duration_filesize",
        "-f", "flv",
    ]
    # A signed playpath may contain '?s=...' or other URL-looking characters.
    # Pass it as a protocol option instead of concatenating it onto the RTMP URL.
    if playpath is not None:
        command.extend(["-rtmp_playpath", playpath])
    command.append(destination)
    return command
