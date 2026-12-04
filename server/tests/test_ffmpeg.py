import unittest

from tabcast.streaming.ffmpeg import EncodingOptions, build_ffmpeg_command


class FfmpegCommandTests(unittest.TestCase):
    def test_command_has_webm_pipe_and_rtmp_flv_output(self):
        cmd = build_ffmpeg_command("ffmpeg", EncodingOptions(1920, 1080, 30, 4500, 128), "rtmp://host/app/key")
        self.assertIn("pipe:0", cmd)
        self.assertIn("libx264", cmd)
        self.assertIn("aac", cmd)
        self.assertEqual(cmd[-1], "rtmp://host/app/key")
        self.assertIn("1920:1080", cmd[cmd.index("-vf") + 1])


if __name__ == "__main__":
    unittest.main()
