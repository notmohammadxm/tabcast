# TabCast v0.1.0

Initial cross-platform MVP release.

- Chrome MV3 extension with active-tab capture, offscreen MediaRecorder, local audio monitoring, and Start/Stop controls.
- Python asyncio WebSocket backend with six-digit pairing.
- FFmpeg H.264/AAC RTMP pipeline with configurable output dimensions, FPS, and bitrates.
- First-run dependency bootstrap and platform FFmpeg detection/download.
- Windows x64 and Linux x86_64 ZIP bundles.

Known limitations: one active tab at a time; no hardware-encoder selection; reconnect stops the active capture and requires the user to start it again.
