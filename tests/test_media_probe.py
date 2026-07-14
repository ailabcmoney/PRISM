import unittest

from backend.adapters.media_probe import FfprobeMediaProbe, MediaProbeError


class FfprobeMediaProbeTests(unittest.TestCase):
    def test_rejects_missing_video_before_running_ffprobe(self) -> None:
        with self.assertRaisesRegex(MediaProbeError, "does not exist"):
            FfprobeMediaProbe().probe("/definitely/missing/video.mp4")

    def test_converts_fractional_duration_to_integer_milliseconds(self) -> None:
        self.assertEqual(1_235, FfprobeMediaProbe._duration_ms("1.2345"))


if __name__ == "__main__":
    unittest.main()
