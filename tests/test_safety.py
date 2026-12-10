import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["SFOP_DATA_DIR"] = tempfile.mkdtemp()

import config  # noqa: E402
from utils import duplicates, safe_ops  # noqa: E402
from utils.safe_ops import FileOpError, UnsafePathError  # noqa: E402


def write(path: Path, text: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


class TempCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.rmtree(config.QUARANTINE_DIR, ignore_errors=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class PathSafetyTests(TempCase):
    def test_accepts_normal_folder(self):
        self.assertEqual(safe_ops.validate_folder(self.tmp), self.tmp.resolve())

    def test_rejects_root_home_and_missing(self):
        with self.assertRaises(UnsafePathError):
            safe_ops.validate_folder(Path(self.tmp.anchor))
        with self.assertRaises(UnsafePathError):
            safe_ops.validate_folder(Path.home())
        with self.assertRaises(FileOpError):
            safe_ops.validate_folder(self.tmp / "nope")

    def test_rejects_file_as_folder(self):
        with self.assertRaises(FileOpError):
            safe_ops.validate_folder(write(self.tmp / "a.txt"))


class MoveTests(TempCase):
    def test_never_overwrites(self):
        src = write(self.tmp / "a.txt", "new")
        write(self.tmp / "out" / "a.txt", "old")
        final = safe_ops.safe_move(src, self.tmp / "out" / "a.txt")
        self.assertEqual(final.name, "a (1).txt")
        self.assertEqual((self.tmp / "out" / "a.txt").read_text(), "old")

    def test_missing_source(self):
        with self.assertRaises(FileOpError):
            safe_ops.safe_move(self.tmp / "ghost.txt", self.tmp / "x.txt")

    def test_permission_error_is_reported_and_file_kept(self):
        src = write(self.tmp / "a.txt")
        with mock.patch("shutil.move", side_effect=PermissionError("denied")):
            with self.assertRaises(FileOpError) as ctx:
                safe_ops.safe_move(src, self.tmp / "out" / "a.txt")
        self.assertIn("Permission denied", str(ctx.exception))
        self.assertTrue(src.exists())


class QuarantineTests(TempCase):
    def test_quarantine_and_restore(self):
        a, b = write(self.tmp / "a.txt", "A"), write(self.tmp / "b.txt", "B")
        batch = safe_ops.quarantine([a, b])
        self.assertFalse(a.exists() or b.exists())
        self.assertEqual(len(safe_ops.list_batches()), 1)
        self.assertEqual(safe_ops.restore_batch(batch["id"]), (2, 0))
        self.assertEqual(a.read_text(), "A")
        self.assertEqual(safe_ops.list_batches(), [])

    def test_restore_does_not_overwrite_new_file(self):
        a = write(self.tmp / "a.txt", "old")
        batch = safe_ops.quarantine([a])
        write(a, "new")
        safe_ops.restore_batch(batch["id"])
        self.assertEqual(a.read_text(), "new")
        self.assertEqual((self.tmp / "a (1).txt").read_text(), "old")

    def test_missing_file_goes_to_errors_not_crash(self):
        batch = safe_ops.quarantine([self.tmp / "ghost.txt"])
        self.assertEqual(batch["items"], [])
        self.assertEqual(len(batch["errors"]), 1)

    def test_purge_needs_confirmation(self):
        batch = safe_ops.quarantine([write(self.tmp / "a.txt")])
        with self.assertRaises(FileOpError):
            safe_ops.purge_batch(batch["id"])
        with self.assertRaises(FileOpError):
            safe_ops.purge_batch(batch["id"], confirmed="yes")  # truthy is not enough
        self.assertEqual(len(safe_ops.list_batches()), 1)
        self.assertEqual(safe_ops.purge_batch(batch["id"], confirmed=True), 1)
        self.assertEqual(safe_ops.list_batches(), [])


class DuplicateTests(TempCase):
    def test_finds_by_content_not_name(self):
        write(self.tmp / "a.txt", "same")
        write(self.tmp / "sub" / "renamed.bin", "same")
        write(self.tmp / "other.txt", "diff!")
        report = duplicates.find_duplicates(self.tmp)
        self.assertEqual(len(report.groups), 1)
        self.assertEqual(len(report.groups[0].files), 2)
        self.assertEqual(report.duplicate_files, 1)
        self.assertEqual(report.wasted_bytes, 4)

    def test_same_size_different_content_not_grouped(self):
        write(self.tmp / "a.txt", "aaaa")
        write(self.tmp / "b.txt", "bbbb")
        self.assertEqual(duplicates.find_duplicates(self.tmp).groups, [])

    def test_differs_only_after_partial_hash_window(self):
        head = "z" * duplicates.PARTIAL
        write(self.tmp / "a.txt", head + "1")
        write(self.tmp / "b.txt", head + "2")
        self.assertEqual(duplicates.find_duplicates(self.tmp).groups, [])

    def test_keep_selection_and_removal_list(self):
        write(self.tmp / "a.txt", "same")
        write(self.tmp / "long_name_copy.txt", "same")
        group = duplicates.find_duplicates(self.tmp).groups[0]
        keep = duplicates.suggest_keep(group, "shortest")
        self.assertTrue(keep.endswith("a.txt"))
        self.assertEqual(len(duplicates.removal_list(group, keep)), 1)
        with self.assertRaises(ValueError):
            duplicates.removal_list(group, "/not/in/group")

    def test_detection_never_modifies_files(self):
        a, b = write(self.tmp / "a.txt", "same"), write(self.tmp / "b.txt", "same")
        duplicates.find_duplicates(self.tmp)
        self.assertTrue(a.exists() and b.exists())

    def test_unreadable_file_reported(self):
        write(self.tmp / "a.txt", "same")
        write(self.tmp / "b.txt", "same")
        with mock.patch.object(duplicates, "hash_file", side_effect=PermissionError("no")):
            report = duplicates.find_duplicates(self.tmp)
        self.assertEqual(report.groups, [])
        self.assertTrue(report.errors)

    def test_cancel(self):
        write(self.tmp / "a.txt", "same")
        write(self.tmp / "b.txt", "same")
        self.assertTrue(duplicates.find_duplicates(self.tmp, cancelled=lambda: True).cancelled)

    def test_large_directory(self):
        for i in range(1500):
            write(self.tmp / f"d{i % 30}" / f"f{i}.txt", f"unique-{i}")
        for i in range(10):
            write(self.tmp / "dups" / f"copy{i}.txt", "dup-content")
        report = duplicates.find_duplicates(self.tmp)
        self.assertEqual(report.scanned, 1510)
        self.assertEqual(len(report.groups), 1)
        self.assertEqual(len(report.groups[0].files), 10)

    def test_large_file_is_streamed(self):
        big = self.tmp / "big.bin"
        with open(big, "wb") as fh:
            fh.truncate(5 * 1024 * 1024)  # sparse 5 MB
        shutil.copy(big, self.tmp / "big2.bin")
        report = duplicates.find_duplicates(self.tmp)
        self.assertEqual(report.groups[0].size, 5 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
