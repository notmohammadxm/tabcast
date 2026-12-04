import unittest

from tabcast.streaming.ffmpeg import EncodingOptions, build_ffmpeg_command


class FfmpegCommandTests(unittest.TestCase):
    def test_command_has_webm_pipe_and_rtmp_flv_output(self):
        cmd = build_ffmpeg_command("ffmpeg", EncodingOptions(1920, 1080, 30, 4500, 128), "rtmp://host/live", "abc123")
        self.assertIn("pipe:0", cmd)
        self.assertIn("libx264", cmd)
        self.assertIn("aac", cmd)
        self.assertEqual(cmd[-1], "rtmp://host/live")
        self.assertEqual(cmd[cmd.index("-rtmp_playpath") + 1], "abc123")
        self.assertIn("1920:1080", cmd[cmd.index("-vf") + 1])

    def test_signed_key_is_passed_separately_and_unchanged(self):
        key = "e01f43f643bb1dec8c22c8a3926452467?s=3f812a06c5f44a02"
        cmd = build_ffmpeg_command("ffmpeg", EncodingOptions(1280, 720, 30, 3000, 128), "rtmps://host/app", key)
        self.assertEqual(cmd[cmd.index("-rtmp_playpath") + 1], key)
        self.assertEqual(cmd[-1], "rtmps://host/app")
        self.assertNotIn(key, cmd[-1])


if __name__ == "__main__":
    unittest.main()
