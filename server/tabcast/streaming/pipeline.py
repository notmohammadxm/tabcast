from __future__ import annotations

import asyncio
import logging
from asyncio.subprocess import Process

from .ffmpeg import EncodingOptions, build_ffmpeg_command

log = logging.getLogger("tabcast.pipeline")


class StreamPipeline:
    def __init__(
        self,
        executable: str,
        options: EncodingOptions,
        destination: str,
        safe_destination: str,
        playpath: str,
    ):
        self.executable = executable
        self.options = options
        self.destination = destination
        self.safe_destination = safe_destination
        self.playpath = playpath
        self.process: Process | None = None
        self.stderr_task: asyncio.Task | None = None
        self.stderr_tail: list[str] = []

    def _redact(self, value: str) -> str:
        if self.playpath:
            value = value.replace(self.playpath, "[STREAM_KEY_REDACTED]")
        if self.destination:
            value = value.replace(self.destination, self.safe_destination)
        return value

    async def start(self) -> None:
        if self.process and self.process.returncode is None:
            raise RuntimeError("FFmpeg is already running.")
        command = build_ffmpeg_command(self.executable, self.options, self.destination, self.playpath)
        log.info("Starting FFmpeg output to %s", self.safe_destination)
        try:
            self.process = await asyncio.create_subprocess_exec(
                *command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError as exc:
            raise RuntimeError(f"Could not start FFmpeg ({self.executable}): {exc}") from exc
        self.stderr_task = asyncio.create_task(self._read_stderr())
        await asyncio.sleep(0.5)
        if self.process.returncode is not None:
            if self.stderr_task:
                await self.stderr_task
            detail = " | ".join(self.stderr_tail[-8:])
            exit_code = self.process.returncode
            self.process = None
            self.stderr_task = None
            raise RuntimeError(
                f"FFmpeg exited during startup (exit code {exit_code}). "
                f"{detail or 'No FFmpeg diagnostic was returned. Check the RTMP publish URL and FFmpeg build.'}"
            )

    async def _read_stderr(self) -> None:
        assert self.process and self.process.stderr
        while line := await self.process.stderr.readline():
            text = self._redact(line.decode("utf-8", errors="replace").strip())
            if text:
                self.stderr_tail.append(text[:500])
                self.stderr_tail = self.stderr_tail[-30:]
                log.warning("FFmpeg: %s", text[:500])

    async def write(self, data: bytes) -> None:
        if not self.process or self.process.returncode is not None or not self.process.stdin:
            detail = " | ".join(self.stderr_tail[-5:])
            raise RuntimeError(
                "FFmpeg is not running. Start the stream again."
                + (f" Last FFmpeg output: {detail}" if detail else "")
            )
        try:
            self.process.stdin.write(data)
            await self.process.stdin.drain()
        except (BrokenPipeError, ConnectionResetError) as exc:
            detail = " | ".join(self.stderr_tail[-5:])
            raise RuntimeError(
                "FFmpeg stopped accepting media data. "
                + (f"Last FFmpeg output: {detail}" if detail else "Check the RTMP destination and FFmpeg log.")
            ) from exc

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
