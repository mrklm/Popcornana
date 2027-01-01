import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from app.database.repository import MediaRepository
from app.scanner.video_scanner import find_video_files, scan_videos
from app.ui import main_window
from app.ui.main_window import MainWindow
from app.utils.background import run_in_background
from app.utils.text_search import matches_search, search_words

FILES = (
    "Amélie Poulain - 2001/Amélie Poulain.mkv",
    "Dune - 2021/Dune.2021.1080p.mkv",
    "Don't Look Up - 2021/Dont.Look.Up.2021.mkv",
    "Harry Potter/Harry.Potter.and.the.Goblet.of.Fire.2005.mkv",
    "Harry Potter/Harry.Potter.and.the.Chamber.of.Secrets.2002.mkv",
    "series/Severance/Severance.S01E01.mkv",
    "series/Severance/Severance.S01E02.mkv",
    "Dune - 2021/._Dune.2021.1080p.mkv",
)


class TextSearchTests(unittest.TestCase):
    def test_accents_case_and_punctuation(self):
        self.assertTrue(matches_search(search_words("AMELIE"), ["Amélie Poulain"]))
        self.assertTrue(matches_search(search_words("dont look"), ["Don't Look Up"]))
        self.assertTrue(matches_search(search_words("coeur"), ["Un cœur en hiver"]))
        self.assertTrue(matches_search(search_words("poul ame"), ["Amélie Poulain"]))
        self.assertFalse(matches_search(search_words("dune 1984"), ["Dune 2021"]))

    def test_words_must_be_in_the_same_candidate(self):
        self.assertFalse(matches_search(search_words("alien dune"), ["Alien", "Dune"]))


class WindowTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "Films"
        for name in FILES:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        self.repository = MediaRepository(Path(directory.name) / "media.db")
        self.repository.add_media_source(self.root)
        self.repository.set_folder_category("Harry Potter", "movie_folder")
        with patch.object(main_window, "MediaRepository", return_value=self.repository):
            self.window = MainWindow()
        self.addCleanup(self.close_window)
        self.window.show()

    def close_window(self):
        self.app.removeEventFilter(self.window.remote)
        self.window.close()
        self.app.processEvents()
        self.window.deleteLater()

    def visible(self):
        grid = self.window.grid
        return [entry.title for row, entry in enumerate(self.window.entries) if not grid.isRowHidden(row)]


class LibrarySearchTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.window.refresh_current_folder()

    def test_filter_hides_other_titles_and_empty_sections(self):
        self.window.search_field.setText("dune")
        self.assertEqual(self.visible(), ["Films", "Dune"])
        self.assertEqual(self.window.current_item.title, "Dune")
        self.window.search_field.setText("severance")
        self.assertEqual(self.visible(), ["Séries", "Severance"])
        self.window.search_field.clear()
        self.assertEqual(len(self.visible()), len(self.window.entries))

    def test_film_inside_folder_shows_the_folder(self):
        self.window.search_field.setText("goblet")
        self.assertEqual(self.visible(), ["Films", "Harry Potter"])

    def test_no_result_then_clear(self):
        self.window.search_field.setText("zzz")
        self.assertEqual(self.visible(), [])
        self.assertEqual(self.window.title_label.text(), "Aucun résultat")
        self.assertFalse(self.window.play_button.isEnabled())
        self.window.navigate_library_back()
        self.assertEqual(self.window.search_field.text(), "")
        self.assertIsNotNone(self.window.current_entry)
        self.assertTrue(self.window.play_button.isEnabled())

    def test_search_is_restored_when_leaving_a_folder(self):
        self.window.search_field.setText("severance")
        self.window.activate_item(self.window.grid.currentItem())
        self.assertEqual(self.window.search_field.text(), "")
        self.assertEqual(len(self.visible()), 2)
        self.window.navigate_library_back()
        self.assertEqual(self.window.search_field.text(), "severance")
        self.assertEqual(self.visible(), ["Séries", "Severance"])

    def test_search_survives_a_library_refresh(self):
        self.window.search_field.setText("dune")
        self.window.refresh_library()
        self.assertEqual(self.visible(), ["Films", "Dune"])

    def test_home_shows_everything(self):
        self.window.search_field.setText("severance")
        self.window.go_library_home()
        self.assertEqual(len(self.visible()), len(self.window.entries))

    def test_arrows_skip_hidden_titles(self):
        self.window.search_field.setText("2021")
        titles = {self.window.current_entry.title}
        QTest.keyClick(self.window.grid, Qt.Key_Right)
        titles.add(self.window.current_entry.title)
        self.assertEqual(len(titles), 2)
        for _ in range(4):
            QTest.keyClick(self.window.grid, Qt.Key_Right)
            self.assertFalse(self.window.grid.isRowHidden(self.window.grid.currentRow()))


class ThemeTests(WindowTestCase):
    def test_checkbox_text_follows_the_theme(self):
        for name, theme in main_window.THEMES.items():
            self.window.apply_theme(name)
            for checkbox in (self.window.auto_fullscreen_checkbox, self.window.show_details_checkbox):
                color = checkbox.palette().color(QPalette.WindowText)
                self.assertEqual(color, QColor(theme["FG"]), name)


class BackgroundScanTests(WindowTestCase):
    def test_scan_runs_outside_the_interface_thread_and_keeps_it_alive(self):
        threads, ticks = [], []
        gate = threading.Event()

        def slow_scan(*args, **kwargs):
            threads.append(threading.current_thread())
            gate.wait(5)
            return scan_videos(*args, **kwargs)

        QTimer.singleShot(150, lambda: (ticks.append(1), gate.set()))
        with patch.object(main_window, "scan_videos", side_effect=slow_scan):
            self.window.refresh_current_folder()
        self.assertEqual(ticks, [1])
        self.assertIsNot(threads[0], threading.main_thread())
        self.assertEqual(len(self.window.items), 7)

    def test_cancel_keeps_the_library(self):
        self.window.refresh_current_folder()
        (self.root / FILES[1]).unlink()
        with patch.object(main_window.StartupDialog, "is_cancel_requested", return_value=True), \
             patch.object(main_window, "scan_videos", side_effect=lambda *a: (a[3]() or threading.Event().wait(.4), [])[1]):
            self.window.refresh_current_folder()
        self.assertEqual(len(self.repository.list_media()), 7)
        self.assertIn("annulée", self.window.statusBar().currentMessage())

    def test_unreadable_folder_removes_nothing(self):
        self.window.refresh_current_folder()

        def broken_scan(*args):
            args[4].append(OSError("réseau coupé"))
            return []

        with patch.object(main_window, "scan_videos", side_effect=broken_scan):
            self.window.refresh_current_folder()
        self.assertEqual(len(self.repository.list_media()), 7)
        self.assertIn("illisible", self.window.statusBar().currentMessage())

    def test_missing_file_is_removed_by_a_complete_scan(self):
        self.window.refresh_current_folder()
        (self.root / FILES[1]).unlink()
        self.window.refresh_current_folder()
        self.assertEqual(len(self.repository.list_media()), 6)

    def test_errors_reach_the_caller(self):
        def fail(_report, _should_stop):
            raise ValueError("erreur")
        with self.assertRaises(ValueError):
            run_in_background(fail)

    def test_finder_matches_previous_listing(self):
        previous = [p for p in sorted(self.root.rglob("*")) if main_window.is_video_file(p)]
        self.assertEqual(find_video_files(self.root), previous)
        self.assertEqual(len(previous), 7)


if __name__ == "__main__":
    unittest.main()
