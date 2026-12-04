import json
import unittest
from unittest.mock import AsyncMock, patch

from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from tabcast.network.server import TabCastServer
from tabcast.streaming.ffmpeg import EncodingOptions


class PairingTests(unittest.IsolatedAsyncioTestCase):
    async def test_rejects_wrong_pairing_code(self):
        app = TabCastServer(
            "127.0.0.1", 0, "123456", "ffmpeg",
            EncodingOptions(1280, 720, 30, 2500, 128),
            "rtmp://example.invalid/live/key", "rtmp://example.invalid/[STREAM_KEY_REDACTED]",
        )
        async with serve(app.handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            async with connect(f"ws://127.0.0.1:{port}") as websocket:
                await websocket.send(json.dumps({"type": "PAIR", "code": "000000"}))
                response = json.loads(await websocket.recv())
                self.assertEqual(response["type"], "PAIR_FAILED")
                with self.assertRaises(ConnectionClosed):
                    await websocket.recv()

    async def test_allows_only_one_active_stream(self):
        app = TabCastServer(
            "127.0.0.1", 0, "123456", "ffmpeg",
            EncodingOptions(1280, 720, 30, 2500, 128),
            "rtmp://example.invalid/live/key", "rtmp://example.invalid/[STREAM_KEY_REDACTED]",
        )
        with patch("tabcast.network.server.StreamPipeline.start", new_callable=AsyncMock), \
             patch("tabcast.network.server.StreamPipeline.stop", new_callable=AsyncMock):
            async with serve(app.handler, "127.0.0.1", 0) as server:
                port = server.sockets[0].getsockname()[1]
                async with connect(f"ws://127.0.0.1:{port}") as first, connect(f"ws://127.0.0.1:{port}") as second:
                    await first.send(json.dumps({"type": "PAIR", "code": "123456"}))
                    await second.send(json.dumps({"type": "PAIR", "code": "123456"}))
                    self.assertEqual(json.loads(await first.recv())["type"], "READY")
                    self.assertEqual(json.loads(await second.recv())["type"], "READY")

                    await first.send(json.dumps({"type": "STREAM_START", "mimeType": "video/webm"}))
                    self.assertEqual(json.loads(await first.recv())["type"], "STREAMING")
                    await second.send(json.dumps({"type": "STREAM_START", "mimeType": "video/webm"}))
                    rejected = json.loads(await second.recv())
                    self.assertEqual(rejected["type"], "ERROR")
                    self.assertIn("already streaming", rejected["message"])

                    await first.send(json.dumps({"type": "STOP"}))
                    self.assertEqual(json.loads(await first.recv())["type"], "STOPPED")
                    await second.send(json.dumps({"type": "STREAM_START", "mimeType": "video/webm"}))
                    self.assertEqual(json.loads(await second.recv())["type"], "STREAMING")
                    await second.send(json.dumps({"type": "STOP"}))
                    self.assertEqual(json.loads(await second.recv())["type"], "STOPPED")


if __name__ == "__main__":
    unittest.main()
