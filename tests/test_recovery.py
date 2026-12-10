import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["SFOP_DATA_DIR"] = tempfile.mkdtemp()

import config  # noqa: E402
from utils import history_manager, journal, organizer, safe_ops  # noqa: E402
from utils.rules import Rule  # noqa: E402


def write(path: Path, text: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


class TempCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        config.HISTORY_FILE.unlink(missing_ok=True)
        shutil.rmtree(config.JOURNAL_DIR, ignore_errors=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def interrupt_after(self, n):
        """Make the (n+1)th real move 'crash' like a power cut / Ctrl+C."""
        real = safe_ops.safe_move
        calls = {"n": 0}

        def flaky(src, dst):
            calls["n"] += 1
            if calls["n"] > n:
                raise KeyboardInterrupt
            return real(src, dst)
        return mock.patch.object(safe_ops, "safe_move", flaky)


class OrganizeSafetyTests(TempCase):
    def test_protected_folder_refused(self):
        with self.assertRaises(safe_ops.UnsafePathError):
            organizer.organize(Path.home())

    def test_clean_run_leaves_no_journal(self):
        write(self.tmp / "a.png")
        organizer.organize(self.tmp)
        self.assertEqual(journal.pending(), [])

    def test_dry_run_creates_no_journal_and_moves_nothing(self):
        write(self.tmp / "a.png")
        organizer.organize(self.tmp, dry_run=True)
        self.assertFalse(config.JOURNAL_DIR.exists() and any(config.JOURNAL_DIR.iterdir()))
        self.assertTrue((self.tmp / "a.png").exists())

    def test_permission_error_on_one_file_does_not_stop_run(self):
        write(self.tmp / "a.png")
        write(self.tmp / "b.png")
        real = safe_ops.safe_move

        def deny_a(src, dst):
            if Path(src).name == "a.png":
                raise safe_ops.FileOpError("Permission denied: a.png")
            return real(src, dst)
        with mock.patch.object(safe_ops, "safe_move", deny_a):
            result = organizer.organize(self.tmp)
        self.assertEqual(result.stats["Total"], 1)
        self.assertEqual(len(result.errors), 1)
        self.assertTrue((self.tmp / "a.png").exists())

    def test_file_vanishing_mid_run_is_reported(self):
        a, b = write(self.tmp / "a.png"), write(self.tmp / "b.png")
        real = safe_ops.safe_move

        def vanish(src, dst):
            if Path(src).name == "a.png":
                Path(src).unlink()
            return real(src, dst)
        with mock.patch.object(safe_ops, "safe_move", vanish):
            result = organizer.organize(self.tmp)
        self.assertEqual(len(result.errors), 1)
        self.assertTrue((self.tmp / "Images" / "b.png").exists())

    def test_rule_into_protected_destination_is_blocked(self):
        write(self.tmp / "a.pdf")
        rule = Rule("bad", str(Path(self.tmp.anchor)), extensions=["pdf"])
        result = organizer.organize(self.tmp, rules=[rule])
        self.assertEqual(len(result.errors), 1)
        self.assertTrue((self.tmp / "a.pdf").exists())

    def test_cancel_stops_cleanly_and_is_undoable(self):
        for i in range(5):
            write(self.tmp / f"f{i}.png")
        seen = {"n": 0}

        def stop_after_two():
            seen["n"] += 1
            return seen["n"] > 3

        result = organizer.organize(self.tmp, cancelled=stop_after_two)
        self.assertTrue(result.cancelled)
        self.assertEqual(len(result.moves), 3)
        self.assertEqual(journal.pending(), [])
        organizer.undo(result.moves)
        self.assertEqual(len(list(self.tmp.glob("*.png"))), 5)

    def test_large_directory(self):
        for i in range(2000):
            write(self.tmp / f"file{i}.{('png', 'pdf', 'mp3', 'zip', 'xyz')[i % 5]}", str(i))
        result = organizer.organize(self.tmp)
        self.assertEqual((result.stats["Total"], result.errors), (2000, []))
        restored, skipped = organizer.undo(result.moves)
        self.assertEqual((restored, skipped), (2000, 0))
        self.assertEqual(len(list(self.tmp.iterdir())), 2000)


class RecoveryTests(TempCase):
    def crash(self, n=2):
        for i in range(5):
            write(self.tmp / f"f{i}.png", str(i))
        with self.interrupt_after(n):
            with self.assertRaises(KeyboardInterrupt):
                organizer.organize(self.tmp)

    def test_crash_leaves_journal_with_completed_moves(self):
        self.crash(2)
        pending = journal.pending()
        self.assertEqual(len(pending), 1)
        self.assertEqual(len(pending[0]["moves"]), 2)
        self.assertEqual(pending[0]["folder"], str(self.tmp.resolve()))

    def test_recover_by_undoing(self):
        self.crash(2)
        info = journal.pending()[0]
        self.assertEqual(history_manager.recover_interrupted(info["id"], keep=False), (2, 0))
        self.assertEqual(len(list(self.tmp.glob("*.png"))), 5)
        self.assertEqual(journal.pending(), [])

    def test_recover_by_keeping_adds_undoable_history(self):
        self.crash(2)
        info = journal.pending()[0]
        history_manager.recover_interrupted(info["id"], keep=True)
        self.assertEqual(journal.pending(), [])
        entry = history_manager.undoable_entries()[0]
        self.assertEqual(entry["stats"]["Images"], 2)
        self.assertEqual(history_manager.undo_entry(entry["id"]), (2, 0))

    def test_half_written_last_line_is_ignored(self):
        self.crash(2)
        path = next(config.JOURNAL_DIR.glob("*.jsonl"))
        with open(path, "a") as fh:
            fh.write('{"type": "move", "src": "/x')  # torn write
        self.assertEqual(len(journal.pending()[0]["moves"]), 2)

    def test_journal_with_no_moves_is_cleaned_up(self):
        j = journal.Journal(self.tmp)
        j._fh.close()
        self.assertEqual(journal.pending(), [])
        self.assertFalse(j.path.exists())

    def test_recover_when_file_already_gone_keeps_failed_move_in_history(self):
        self.crash(2)
        info = journal.pending()[0]
        Path(info["moves"][0][1]).unlink()
        restored, skipped = history_manager.recover_interrupted(info["id"], keep=False)
        self.assertEqual((restored, skipped), (1, 1))
        self.assertEqual(len(history_manager.undoable_entries()), 1)


class MultiUndoTests(TempCase):
    def run_and_save(self, name):
        write(self.tmp / name)
        res = organizer.organize(self.tmp)
        return history_manager.save_history(str(self.tmp), res.stats, res.moves)

    def test_undo_an_older_run_not_just_the_last(self):
        first, second = self.run_and_save("a.png"), self.run_and_save("b.png")
        self.assertEqual(len(history_manager.undoable_entries()), 2)
        self.assertEqual(history_manager.undo_entry(first["id"]), (1, 0))
        self.assertTrue((self.tmp / "a.png").exists())
        self.assertTrue((self.tmp / "Images" / "b.png").exists())
        self.assertEqual(history_manager.last_undoable()["id"], second["id"])

    def test_partial_undo_keeps_remaining_moves_for_retry(self):
        write(self.tmp / "a.png")
        write(self.tmp / "b.png")
        res = organizer.organize(self.tmp)
        entry = history_manager.save_history(str(self.tmp), res.stats, res.moves)
        (self.tmp / "Images" / "a.png").unlink()  # user deleted one meanwhile
        self.assertEqual(history_manager.undo_entry(entry["id"]), (1, 1))
        saved = history_manager.undoable_entries()[0]
        self.assertEqual(len(saved["moves"]), 1)
        self.assertFalse(saved["undone"])

    def test_undo_never_overwrites_a_new_file(self):
        write(self.tmp / "a.png", "original")
        res = organizer.organize(self.tmp)
        write(self.tmp / "a.png", "newer")
        organizer.undo(res.moves)
        self.assertEqual((self.tmp / "a.png").read_text(), "newer")
        self.assertEqual((self.tmp / "a (1).png").read_text(), "original")

    def test_undo_unknown_or_done_entry_is_noop(self):
        entry = self.run_and_save("a.png")
        history_manager.undo_entry(entry["id"])
        self.assertEqual(history_manager.undo_entry(entry["id"]), (0, 0))
        self.assertEqual(history_manager.undo_entry("nope"), (0, 0))


if __name__ == "__main__":
    unittest.main()
