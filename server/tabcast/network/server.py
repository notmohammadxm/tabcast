from __future__ import annotations

import asyncio
import hmac
import json
import logging
import re
from typing import Any

from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from ..streaming.ffmpeg import EncodingOptions
from ..streaming.pipeline import StreamPipeline

log = logging.getLogger("tabcast.network")


class TabCastServer:
    def __init__(
        self,
        host: str,
        port: int,
        code: str,
        ffmpeg: str,
        options: EncodingOptions,
        destination: str,
        safe_destination: str,
        playpath: str = "",
    ) -> None:
        self.host = host
        self.port = port
        self.code = code
        self.ffmpeg = ffmpeg
        self.options = options
        self.destination = destination
        self.safe_destination = safe_destination
        self.playpath = playpath
        self._stream_lock = asyncio.Lock()
        self._active_stream_owner: ServerConnection | None = None

    async def handler(self, websocket: ServerConnection) -> None:
        pipeline: StreamPipeline | None = None
        try:
            origin = websocket.request.headers.get("Origin", "")
            if origin and not re.fullmatch(r"chrome-extension://[a-p]{32}", origin):
                await websocket.close(code=1008, reason="Only Chrome Extension clients are accepted")
                return

            try:
                raw = await asyncio.wait_for(websocket.recv(), timeout=20)
            except asyncio.TimeoutError:
                await websocket.close(code=1008, reason="Pairing timeout")
                return
            if not isinstance(raw, str):
                await websocket.close(code=1008, reason="Pairing message required")
                return

            try:
                auth = json.loads(raw)
            except json.JSONDecodeError:
                auth = {}
            supplied = str(auth.get("code", "")) if auth.get("type") == "PAIR" else ""
            if not hmac.compare_digest(supplied, self.code):
                await websocket.send(json.dumps({
                    "type": "PAIR_FAILED",
                    "message": "Pairing code was not accepted.",
                }))
                await websocket.close(code=1008, reason="Pairing failed")
                return

            await websocket.send(json.dumps({"type": "READY", "status": "ready"}))
            log.info("Chrome Extension paired from %s", websocket.remote_address)

            async for message in websocket:
                if isinstance(message, bytes):
                    if pipeline is None:
                        await websocket.send(json.dumps({
                            "type": "ERROR",
                            "message": "Media arrived before STREAM_START.",
                        }))
                    else:
                        await pipeline.write(message)
                    continue

                try:
                    command: dict[str, Any] = json.loads(message)
                except json.JSONDecodeError:
                    await websocket.send(json.dumps({
                        "type": "ERROR",
                        "message": "Invalid control message.",
                    }))
                    continue

                kind = command.get("type")
                if kind == "STREAM_START":
                    async with self._stream_lock:
                        if self._active_stream_owner not in (None, websocket):
                            await websocket.send(json.dumps({
                                "type": "ERROR",
                                "message": "Another Extension is already streaming. Stop that stream first.",
                            }))
                            continue
                        if pipeline is not None:
                            await pipeline.stop()
                        candidate = StreamPipeline(
                            self.ffmpeg,
                            self.options,
                            self.destination,
                            self.safe_destination,
                            self.playpath,
                        )
                        await candidate.start()
                        pipeline = candidate
                        self._active_stream_owner = websocket
                    await websocket.send(json.dumps({"type": "STREAMING"}))
                    log.info("Stream started (%s)", command.get("mimeType", "WebM"))

                elif kind == "STOP":
                    async with self._stream_lock:
                        if self._active_stream_owner is websocket:
                            if pipeline is not None:
                                await pipeline.stop()
                                pipeline = None
                            self._active_stream_owner = None
                    await websocket.send(json.dumps({"type": "STOPPED"}))
                    log.info("Stream stopped by Extension")

                elif kind == "PING":
                    await websocket.send(json.dumps({"type": "PONG"}))
                else:
                    await websocket.send(json.dumps({
                        "type": "ERROR",
                        "message": "Unknown control message.",
                    }))

        except ConnectionClosed:
            log.info("Extension disconnected")
        except Exception as exc:
            log.exception("Client session failed")
            try:
                await websocket.send(json.dumps({
                    "type": "ERROR",
                    "message": str(exc)[:300],
                }))
            except Exception:
                pass
        finally:
            async with self._stream_lock:
                if self._active_stream_owner is websocket:
                    if pipeline is not None:
                        await pipeline.stop()
                    self._active_stream_owner = None

    async def run(self) -> None:
        log.info("WebSocket listening on ws://%s:%s", self.host, self.port)
        async with serve(
            self.handler,
            self.host,
            self.port,
            max_size=8 * 1024 * 1024,
            max_queue=8,
            ping_interval=20,
            ping_timeout=20,
            close_timeout=3,
        ):
            await asyncio.Future()
