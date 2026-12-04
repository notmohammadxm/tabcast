import json
import tempfile
import unittest
from pathlib import Path

from tabcast.config import (
    StreamConfig,
    load_config,
    parse_resolution,
    save_config,
    validate_rtmp_url,
    validate_stream_key,
)


class ConfigTests(unittest.TestCase):
    def test_rtmp_url_and_destination(self):
        url = validate_rtmp_url("rtmp://example.test/live/")
        key = validate_stream_key("abc123")
        cfg = StreamConfig(url, key)
        self.assertEqual(cfg.destination, "rtmp://example.test/live")
        self.assertEqual(cfg.playpath, "abc123")
        self.assertNotIn("abc123", cfg.safe_destination)

    def test_rejects_non_rtmp_url(self):
        with self.assertRaises(ValueError):
            validate_rtmp_url("https://example.test/live")

    def test_rejects_query_on_publish_url(self):
        with self.assertRaises(ValueError):
            validate_rtmp_url("rtmp://example.test/live?key=secret")

    def test_resolution(self):
        self.assertEqual(parse_resolution("1280x720"), (1280, 720))
        with self.assertRaises(ValueError):
            parse_resolution("99999x99999")

    def test_signed_stream_key_with_query_is_supported_verbatim(self):
        key = "e01f43f643bb1dec8c22c8a3926452467?s=3f812a06c5f44a02"
        self.assertEqual(validate_stream_key(key), key)
        cfg = StreamConfig("rtmp://example.test/live", key)
        self.assertEqual(cfg.playpath, key)
        self.assertEqual(cfg.destination, "rtmp://example.test/live")

    def test_stream_key_rejects_whitespace_but_allows_url_like_characters(self):
        self.assertEqual(validate_stream_key(" /key123/ "), "/key123/")
        self.assertEqual(validate_stream_key("key#fragment?sig=a&b=c"), "key#fragment?sig=a&b=c")
        with self.assertRaises(ValueError):
            validate_stream_key("key with spaces")

    def test_json_config_round_trip(self):
        config = StreamConfig("rtmps://stream.example.test/app", "secret?s=signature", 1280, 720, 30, 4500, 128)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            save_config(config, path)
            loaded = load_config(path)
            self.assertEqual(loaded, config)
            stored = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(stored["stream_key"], "secret?s=signature")


if __name__ == "__main__":
    unittest.main()
