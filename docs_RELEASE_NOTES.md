# TabCast v0.2.0

- Accept signed RTMP stream identifiers such as `stream-key?s=signature` and pass them to FFmpeg through `-rtmp_playpath`, separate from the publish URL.
- Save RTMP settings to a local JSON configuration file and load them automatically on subsequent launches.
- Improve FFmpeg startup diagnostics and redact stream key values from backend logs.
- Check only the RTMP protocol required by the selected publish URL.
- Retry dependency installation/repair on each launch and add Python installation attempts to the Windows and Linux launchers.
- Add regression tests for signed stream keys, FFmpeg command construction, and JSON configuration.
