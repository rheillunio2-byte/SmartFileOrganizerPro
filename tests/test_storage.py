import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

os.environ["SFOP_DATA_DIR"] = tempfile.mkdtemp()

from utils import storage  # noqa: E402


def write(path: Path, size: int = 1, text: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text * size)
    return path


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_human_size(self):
        self.assertEqual(storage.human_size(500), "500 B")
        self.assertEqual(storage.human_size(2048), "2.0 KB")
        self.assertEqual(storage.human_size(5 * 1024 ** 2), "5.0 MB")

    def test_analyze_counts_and_sizes_by_category(self):
        write(self.tmp / "a.png", 100)
        write(self.tmp / "sub" / "b.png", 50)
        write(self.tmp / "c.pdf", 10)
        write(self.tmp / "d.xyz", 5)
        r = storage.analyze(self.tmp)
        self.assertEqual((r.total_files, r.total_bytes), (4, 165))
        self.assertEqual((r.count_by_category["Images"], r.bytes_by_category["Images"]), (2, 150))
        self.assertEqual(r.bytes_by_category["Others"], 5)
        self.assertEqual(r.largest[0], (str(self.tmp / "a.png"), 100))

    def test_non_recursive(self):
        write(self.tmp / "a.png")
        write(self.tmp / "sub" / "b.png")
        self.assertEqual(storage.analyze(self.tmp, recursive=False).total_files, 1)

    def test_unreadable_folder_is_reported_not_fatal(self):
        write(self.tmp / "ok.png")
        real = os.scandir

        def deny(path):
            if Path(path).name == "locked":
                raise PermissionError("denied")
            return real(path)
        (self.tmp / "locked").mkdir()
        with mock.patch("os.scandir", deny):
            r = storage.analyze(self.tmp)
        self.assertEqual(r.total_files, 1)
        self.assertEqual(len(r.errors), 1)

    def test_cancel_and_empty_folder(self):
        write(self.tmp / "a.png")
        self.assertTrue(storage.analyze(self.tmp, cancelled=lambda: True).cancelled)
        self.assertEqual(storage.analyze(Path(tempfile.mkdtemp())).total_files, 0)

    def test_symlinks_are_skipped(self):
        target = write(self.tmp / "a.png", 10)
        try:
            os.symlink(target, self.tmp / "link.png")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not available")
        self.assertEqual(storage.analyze(self.tmp).total_files, 1)

    def test_search_filters(self):
        write(self.tmp / "Report_2026.pdf", 100)
        write(self.tmp / "sub" / "photo.png", 10)
        write(self.tmp / "notes.txt", 1)
        names = lambda res: sorted(Path(p).name for p, _, _ in res)  # noqa: E731
        self.assertEqual(names(storage.search_files(self.tmp, name="report")), ["Report_2026.pdf"])
        self.assertEqual(names(storage.search_files(self.tmp, extension="png")), ["photo.png"])
        self.assertEqual(names(storage.search_files(self.tmp, min_size=50)), ["Report_2026.pdf"])
        self.assertEqual(names(storage.search_files(self.tmp, max_size=5)), ["notes.txt"])
        self.assertEqual(len(storage.search_files(self.tmp, recursive=False)), 2)
        self.assertEqual(len(storage.search_files(self.tmp, limit=1)), 1)

    def test_search_by_date(self):
        old = write(self.tmp / "old.txt")
        write(self.tmp / "new.txt")
        past = (datetime.now() - timedelta(days=30)).timestamp()
        os.utime(old, (past, past))
        cutoff = datetime.now() - timedelta(days=7)
        self.assertEqual([Path(p).name for p, _, _ in storage.search_files(self.tmp, modified_after=cutoff)], ["new.txt"])
        self.assertEqual([Path(p).name for p, _, _ in storage.search_files(self.tmp, modified_before=cutoff)], ["old.txt"])

    def test_file_info(self):
        info = storage.file_info(write(self.tmp / "a.png", 2048))
        self.assertEqual((info["Name"], info["Category"], info["Extension"]), ("a.png", "Images", ".png"))
        self.assertIn("2.0 KB", info["Size"])
        with self.assertRaises(OSError):
            storage.file_info(self.tmp / "ghost.txt")

    def test_large_directory(self):
        for i in range(2000):
            write(self.tmp / f"d{i % 40}" / f"f{i}.txt")
        r = storage.analyze(self.tmp)
        self.assertEqual(r.total_files, 2000)
        self.assertLessEqual(len(r.largest), 10)


if __name__ == "__main__":
    unittest.main()
