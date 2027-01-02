import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from app.utils.thumbnails import THUMBNAIL_SIZE, ThumbnailCache, ThumbnailLoader


class ThumbnailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.cache = ThumbnailCache(self.root / "thumbnails")

    def poster(self, name, color, width=1000, height=1500, alpha=False):
        image = QImage(width, height, QImage.Format_ARGB32 if alpha else QImage.Format_RGB32)
        image.fill(QColor(color))
        self.assertTrue(image.save(str(self.root / name)))
        return str(self.root / name)

    def test_thumbnail_is_small_and_reused(self):
        path = self.poster("cover.png", "red")
        self.assertIsNone(self.cache.load(path, THUMBNAIL_SIZE))
        self.assertTrue(self.cache.update(path))
        self.assertFalse(self.cache.update(path))
        self.assertEqual(ThumbnailCache(self.cache.directory).load(path, THUMBNAIL_SIZE).size(), QSize(288, 432))
        self.assertEqual(self.cache.load(path, QSize(144, 216)).size(), QSize(144, 216))

    def test_changed_poster_replaces_thumbnail(self):
        path = self.poster("cover.png", "red")
        self.cache.update(path)
        self.poster("cover.png", "blue")
        os.utime(path, ns=(1, 1))
        self.assertTrue(self.cache.update(path))
        self.assertGreater(self.cache.load(path, THUMBNAIL_SIZE).pixelColor(5, 5).blue(), 240)
        self.assertEqual(len(list(self.cache.directory.iterdir())), 1)

    def test_small_and_transparent_posters_are_kept(self):
        path = self.poster("cover.png", "transparent", 60, 90, alpha=True)
        self.cache.update(path)
        image = self.cache.load(path, THUMBNAIL_SIZE)
        self.assertEqual(image.size(), QSize(60, 90))
        self.assertEqual(image.pixelColor(5, 5).alpha(), 0)

    def test_loader_skips_unreadable_posters(self):
        broken = self.root / "broken.jpg"
        broken.write_bytes(b"pas une image")
        good = self.poster("cover.jpg", "green")
        loader = ThumbnailLoader(self.root / "thumbnails")
        self.addCleanup(loader.stop)
        received = []
        loader.ready.connect(lambda path, size, image: received.append((path, image.size())))
        loader.request([str(self.root / "absent.jpg"), str(broken), good], QSize(144, 216))
        loader.prioritize([good])
        deadline = time.monotonic() + 5
        while not received and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertEqual(received, [(good, QSize(144, 216))])


if __name__ == "__main__":
    unittest.main()
