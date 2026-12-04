from __future__ import annotations

import argparse
import asyncio
import getpass
import logging
import secrets
import sys
from pathlib import Path

from .config import (
    DEFAULT_CONFIG_PATH,
    StreamConfig,
    load_config,
    parse_resolution,
    save_config,
    validate_int,
    validate_rtmp_url,
    validate_stream_key,
)
from .network.server import TabCastServer
from .streaming.ffmpeg import EncodingOptions
from .utils import find_ffmpeg, verify_ffmpeg


def ask(prompt: str, default: str) -> str:
    value = input(f"{prompt} [{default}]: ").strip()
    return value or default


def build_config() -> StreamConfig:
    print("\n==========================================")
    print("                 TabCast")
    print("==========================================\n")
    while True:
        try:
            base_url = validate_rtmp_url(input("RTMP Publish URL (e.g. rtmp://live.example.com/live): "))
            break
        except ValueError as exc:
            print(f"[!] {exc}")
    while True:
        try:
            key = validate_stream_key(getpass.getpass("Stream Key (hidden): "))
            break
        except ValueError as exc:
            print(f"[!] {exc}")

    while True:
        try:
            width, height = parse_resolution(ask("Output resolution", "1920x1080"))
            break
        except ValueError as exc:
            print(f"[!] {exc}")
    fps = validate_int(ask("FPS", "30"), "FPS", 15, 60)
    video = validate_int(ask("Video bitrate (Kbps)", "4500"), "Video bitrate", 500, 20000)
    audio = validate_int(ask("Audio bitrate (Kbps)", "128"), "Audio bitrate", 64, 320)
    return StreamConfig(base_url, key, width, height, fps, video, audio, 8765)


async def run_server(config: StreamConfig) -> None:
    require_rtmps = config.rtmp_url.lower().startswith("rtmps://")
    ffmpeg = find_ffmpeg(require_rtmps=require_rtmps)
    ok, detail = verify_ffmpeg(ffmpeg, require_rtmps=require_rtmps)
    if not ok:
        raise RuntimeError(f"{detail}\nDetected FFmpeg: {ffmpeg}")
    code = secrets.token_hex(3)
    options = EncodingOptions(config.width, config.height, config.fps, config.video_bitrate_kbps, config.audio_bitrate_kbps)
    server = TabCastServer(
        "127.0.0.1",
        config.port,
        code,
        ffmpeg,
        options,
        config.destination,
        config.safe_destination,
        config.playpath,
    )

    print("\n==========================================")
    print("[OK] Configuration loaded (Stream Key is hidden)")
    print(f"[OK] FFmpeg: {ffmpeg}")
    print(f"[OK] Output: {config.width}x{config.height} @ {config.fps} FPS")
    print(f"[OK] WebSocket: ws://127.0.0.1:{config.port}")
    print("------------------------------------------")
    print(f"Pairing Code: {code}")
    print("Open the TabCast extension, enter this code, and press Connect.")
    print("Press Ctrl+C here to stop the backend.\n")
    print("==========================================\n")
    await server.run()


def main() -> None:
    parser = argparse.ArgumentParser(description="TabCast local RTMP streaming backend")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH, help="Path to the JSON configuration file")
    parser.add_argument("--configure", action="store_true", help="Re-enter settings and overwrite the JSON configuration")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s %(name)s: %(message)s", datefmt="%H:%M:%S")

    try:
        if args.configure or not args.config.exists():
            config = build_config()
            save_config(config, args.config)
            print(f"\n[OK] Configuration saved to: {args.config}")
        else:
            try:
                config = load_config(args.config)
                print(f"[OK] Loaded configuration: {args.config}")
            except ValueError as exc:
                print(f"[!] Saved configuration could not be loaded: {exc}")
                print("[TabCast] Please enter the settings again.")
                config = build_config()
                save_config(config, args.config)
                print(f"\n[OK] Configuration repaired and saved to: {args.config}")
        asyncio.run(run_server(config))
    except KeyboardInterrupt:
        print("\n[TabCast] Backend stopped.")
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"\n[TabCast] ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
