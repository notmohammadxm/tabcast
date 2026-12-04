# TabCast

TabCast streams **one Chrome tab's video and audio** to an RTMP/RTMPS destination. It consists of a Chrome Manifest V3 extension and a local Python backend that relays browser-encoded WebM chunks into FFmpeg and publishes H.264/AAC in an FLV/RTMP stream.

## Downloads

The GitHub Release contains two portable bundles:

- `TabCast-Windows-x64.zip`
- `TabCast-Linux-x64.zip`

Each archive contains the Chrome extension, Python backend, a platform launcher, and this README. Python dependencies are installed into a private `.venv` on first launch. A compatible FFmpeg is detected or downloaded automatically.

## Requirements

- Google Chrome 116 or newer.
- Python 3.10 or newer. The launchers try to install it automatically when missing (Windows via winget; common Linux package managers via sudo).
- Windows 10/11 x64, or Linux x86_64 (glibc-based distribution).
- Internet access for the first backend launch (pip packages and, when needed, FFmpeg binary).
- An RTMP or RTMPS ingest endpoint and its stream key.

## Quick start

1. Extract the matching ZIP.
2. Start the backend:
   - Windows: double-click `Start.bat`.
   - Linux: run `./Start.sh` from a terminal. If needed, use `chmod +x Start.sh` first.
3. On first launch, enter the RTMP publish URL, the stream key, and output settings. Signed values such as `token?s=signature` are accepted and passed to FFmpeg as a separate RTMP playpath.
4. Copy the six-digit Pairing Code displayed by the backend.
5. Open `chrome://extensions`, enable **Developer mode**, choose **Load unpacked**, and select the `extension` folder inside the extracted bundle.
6. Open the tab that should be streamed. Click the TabCast extension icon, enter the Pairing Code, and click **Connect**.
7. Click **Start streaming**. Chrome's tab-capture indicator will be visible while capture is active. The tab's audio is also routed back to the local speakers.
8. Click **Stop** in the extension to end the stream. Press Ctrl+C in the backend terminal to shut down the server.

## Configuration

The JSON configuration contains `rtmp_url`, `stream_key`, `width`, `height`, `fps`, `video_bitrate_kbps`, `audio_bitrate_kbps`, and `port`. A template is provided as `server/config.example.json`. The real `server/config.json` is generated on first run and excluded from Git.

The initial setup prompts for:

| Setting | Default | Range |
|---|---:|---:|
| Output resolution | 1920x1080 | 320x240 to 3840x2160 |
| FPS | 30 | 15–60 |
| Video bitrate | 4500 Kbps | 500–20000 Kbps |
| Audio bitrate | 128 Kbps | 64–320 Kbps |

The local backend binds to `127.0.0.1:8765` only (fixed to match the extension). On first launch, settings are saved to `server/config.json` and loaded automatically on later launches. Run `Start.bat --configure` or `./Start.sh --configure` to replace them. The JSON file contains the stream key in plaintext: do not upload it, commit it, or share it. TabCast attempts to restrict its permissions to the current user on Linux/macOS. The extension receives only a temporary pairing code and media connection status. If port 8765 is already occupied, stop the other local service before starting TabCast.

## Architecture

```text
Chrome tab
  └─ chrome.tabCapture + Offscreen Document
       └─ MediaRecorder (WebM / VP8 + Opus)
            └─ WebSocket on 127.0.0.1
                 └─ Python asyncio backend
                      └─ FFmpeg (H.264 + AAC / FLV)
                           └─ RTMP / RTMPS ingest
```

FFmpeg reads a continuous WebM byte stream from stdin. It scales the captured tab into the configured canvas without cropping (aspect ratio preserved with padding), encodes H.264/AAC, and publishes FLV to the configured endpoint.

## FFmpeg setup

TabCast first checks for a usable system FFmpeg and the binary supplied by `imageio-ffmpeg`. It verifies that the executable provides both the `libx264` encoder and RTMP protocol support. If neither candidate is suitable, the backend downloads a platform build into `server/.tools/`:

- Windows x64: Gyan's FFmpeg Essentials ZIP, verified against the provider's SHA-256 file.
- Linux x86_64: John Van Sickle's static build, verified against the provider's MD5 sidecar (MD5 is used because that provider publishes an MD5 checksum).

The downloaded FFmpeg binary is not included in the ZIP; it is fetched on first run. Review the external binary provider's licensing and terms for your deployment. The Windows build is GPL-licensed; Linux static build licensing is specified by its provider.

## Operational notes and limitations

- Tab capture can only start from a user action in the extension popup.
- Only one tab is streamed at a time. This is tab capture, not full-desktop capture.
- Chrome internal pages, DRM-protected media, and some restricted pages may not be capturable.
- If the backend connection drops during capture, the extension stops the active recorder and attempts to reconnect. Start the stream again after the backend is ready.
- An invalid or unreachable RTMP destination is reported through the backend log and extension status; the stream key is never intentionally printed.
- Hardware encoding and multi-tab streaming are outside the 0.1.x scope.

## Development and tests

Backend tests:

```bash
cd server
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Package both bundles:

```bash
python scripts/package.py
```

The GitHub Actions workflows run Python unit tests on Ubuntu and Windows. A push to `main` runs the release workflow, which creates/updates the current tagged release and attaches both ZIP files.

## Security

- The WebSocket server listens only on loopback (`127.0.0.1`).
- The backend checks the Chrome extension Origin when present and requires a six-digit pairing code.
- The pairing code is newly generated each backend run.
- The stream key is stored in the local `server/config.json` for convenience, with restrictive file permissions on POSIX systems. It is also present in the local FFmpeg process arguments while streaming and may be visible to users/process-inspection tools on the same machine.
- Only one active RTMP stream is accepted at a time.
- Do not expose the backend port to a network interface or forward it through a router.

## License

The TabCast source code is distributed under the Apache License 2.0. See [LICENSE](LICENSE). Third-party FFmpeg binaries are separate components and retain their own licenses.
