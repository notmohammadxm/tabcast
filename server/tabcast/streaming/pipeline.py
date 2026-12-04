from __future__ import annotations

import asyncio
import logging
from asyncio.subprocess import Process

from .ffmpeg import EncodingOptions, build_ffmpeg_command

log = logging.getLogger("tabcast.pipeline")


class StreamPipeline:
    def __init__(self, executable: str, options: EncodingOptions, destination: str, safe_destination: str):
        self.executable = executable
        self.options = options
        self.destination = destination
        self.safe_destination = safe_destination
        self.process: Process | None = None
        self.stderr_task: asyncio.Task | None = None

    async def start(self) -> None:
        if self.process and self.process.returncode is None:
            raise RuntimeError("FFmpeg is already running.")
        command = build_ffmpeg_command(self.executable, self.options, self.destination)
        log.info("Starting FFmpeg output to %s", self.safe_destination)
        try:
            self.process = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError as exc:
            raise RuntimeError(f"Could not start FFmpeg: {exc}") from exc
        self.stderr_task = asyncio.create_task(self._read_stderr())
        await asyncio.sleep(0.15)
        if self.process.returncode is not None:
            raise RuntimeError("FFmpeg exited immediately. Check the RTMP URL, Stream Key, and FFmpeg build.")

    async def _read_stderr(self) -> None:
        assert self.process and self.process.stderr
        while line := await self.process.stderr.readline():
            text = line.decode("utf-8", errors="replace").strip()
            if text:
                # Never print a destination URL or stream key from FFmpeg diagnostics.
                text = text.replace(self.destination, self.safe_destination)
                log.warning("FFmpeg: %s", text[:500])

    async def write(self, data: bytes) -> None:
        if not self.process or self.process.returncode is not None or not self.process.stdin:
            raise RuntimeError("FFmpeg is not running. Start the stream again.")
        try:
            self.process.stdin.write(data)
            await self.process.stdin.drain()
        except (BrokenPipeError, ConnectionResetError) as exc:
            raise RuntimeError("FFmpeg stopped accepting media data. Check its error output and RTMP destination.") from exc

    async def stop(self) -> None:
        process = self.process
        if not process:
            return
        self.process = None
        if process.stdin and not process.stdin.is_closing():
            try:
                process.stdin.close()
                await process.stdin.wait_closed()
            except (BrokenPipeError, ConnectionResetError):
                pass
        try:
            await asyncio.wait_for(process.wait(), timeout=8)
        except asyncio.TimeoutError:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), timeout=3)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
        if self.stderr_task:
            try:
                await asyncio.wait_for(self.stderr_task, timeout=1)
            except asyncio.TimeoutError:
                self.stderr_task.cancel()
            self.stderr_task = None
        log.info("FFmpeg stopped")
