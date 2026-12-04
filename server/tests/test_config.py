import unittest

from tabcast.config import StreamConfig, parse_resolution, validate_rtmp_url, validate_stream_key


class ConfigTests(unittest.TestCase):
    def test_rtmp_url_and_destination(self):
        url = validate_rtmp_url("rtmp://example.test/live/")
        key = validate_stream_key("abc123")
        cfg = StreamConfig(url, key)
        self.assertEqual(cfg.destination, "rtmp://example.test/live/abc123")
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

    def test_stream_key(self):
        self.assertEqual(validate_stream_key(" /key123/ "), "key123")
        with self.assertRaises(ValueError):
            validate_stream_key("key with spaces")


if __name__ == "__main__":
    unittest.main()
