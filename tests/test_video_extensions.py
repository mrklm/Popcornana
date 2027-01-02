import tempfile
import unittest
from pathlib import Path

from app.scanner.video_scanner import scan_videos


class VideoExtensionsTests(unittest.TestCase):
    def test_only_video_files_are_scanned(self):
        videos = {"a.flv", "b.mpg", "Episode 01.ogm", "D.MPG", "e.mkv"}
        others = {"Popinfo.txt", "cover.jpg", "a.srt", "son.ogg", "._a.flv"}
        with tempfile.TemporaryDirectory() as folder:
            for name in videos | others:
                (Path(folder) / name).touch()
            found = {item.filepath.name for item in scan_videos(folder)}
        self.assertEqual(found, videos)


if __name__ == "__main__":
    unittest.main()
