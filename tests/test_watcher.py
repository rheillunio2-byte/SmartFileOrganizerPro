import os
import tempfile
import unittest
from pathlib import Path

os.environ["SFOP_DATA_DIR"] = tempfile.mkdtemp()

import config  # noqa: E402
from utils import history_manager, organizer, rules, safe_ops, statistics, watcher  # noqa: E402
from utils.rules import Rule  # noqa: E402


def write(path: Path, text="x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


class WatcherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        config.HISTORY_FILE.unlink(missing_ok=True)
        config.PRESETS_FILE.unlink(missing_ok=True)

    def test_needs_two_stable_polls(self):
        write(self.tmp / "a.png")
        w = watcher.Watcher(self.tmp)
        self.assertIsNone(w.poll())                       # first sighting: wait
        self.assertTrue((self.tmp / "a.png").exists())
        result = w.poll()                                 # unchanged: now it is moved
        self.assertEqual(result.stats["Total"], 1)
        self.assertTrue((self.tmp / "Images" / "a.png").exists())
        self.assertIsNone(w.poll())

    def test_growing_file_is_not_moved(self):
        f = write(self.tmp / "big.zip", "a")
        w = watcher.Watcher(self.tmp)
        w.poll()
        f.write_text("aaaa")                              # still being written
        self.assertIsNone(w.poll())
        self.assertTrue(f.exists())

    def test_partial_downloads_ignored(self):
        write(self.tmp / "movie.mp4.part")
        write(self.tmp / "x.crdownload")
        w = watcher.Watcher(self.tmp)
        w.poll()
        self.assertIsNone(w.poll())
        self.assertEqual(len(list(self.tmp.iterdir())), 2)

    def test_only_new_stable_files_move(self):
        write(self.tmp / "a.png")
        w = watcher.Watcher(self.tmp)
        w.poll()
        write(self.tmp / "b.png")                         # arrives later
        result = w.poll()
        self.assertEqual([Path(s).name for s, _ in result.moves], ["a.png"])
        self.assertTrue((self.tmp / "b.png").exists())

    def test_uses_rules_and_enabled_categories(self):
        write(self.tmp / "invoice.pdf")
        write(self.tmp / "pic.png")
        w = watcher.Watcher(self.tmp, enabled=["Images"], rules=[Rule("inv", "Invoices", name_contains="invoice")])
        w.poll()
        w.poll()
        self.assertTrue((self.tmp / "Invoices" / "invoice.pdf").exists())
        self.assertTrue((self.tmp / "Images" / "pic.png").exists())

    def test_protected_folder_refused(self):
        with self.assertRaises(safe_ops.UnsafePathError):
            watcher.Watcher(Path.home())

    def test_folder_deleted_while_watching_raises_clean_error(self):
        w = watcher.Watcher(self.tmp)
        os.rmdir(self.tmp)
        with self.assertRaises(OSError):
            w.poll()


class IncludeAndHistoryKindTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        config.HISTORY_FILE.unlink(missing_ok=True)
        config.PRESETS_FILE.unlink(missing_ok=True)

    def test_include_filter(self):
        write(self.tmp / "a.png")
        write(self.tmp / "b.png")
        organizer.organize(self.tmp, include=lambda p: p.name == "a.png")
        self.assertTrue((self.tmp / "b.png").exists())

    def test_rename_entries_do_not_count_as_organized_files(self):
        history_manager.save_history("f", {"Images": 3, "Total": 3}, [("a", "b")])
        history_manager.save_history("f", {"Others": 9, "Total": 9}, [("c", "d")], kind="rename")
        self.assertEqual(statistics.get_latest_statistics()["Total"], 3)
        life = statistics.get_lifetime_statistics()
        self.assertEqual((life["runs"], life["totals"]["Total"]), (1, 3))

    def test_rename_entry_is_undoable(self):
        from utils import renamer
        f = write(self.tmp / "a.txt", "A")
        done = renamer.execute_rename(renamer.plan_rename([f], "b.txt")).done
        entry = history_manager.save_history(str(self.tmp), {"Total": 1}, done, kind="rename")
        self.assertEqual(history_manager.undo_entry(entry["id"]), (1, 0))
        self.assertEqual(f.read_text(), "A")

    def test_active_rules_persist_and_are_hidden_from_presets(self):
        rules.save_active([Rule("p", "P", extensions=["pdf"])])
        rules.save_preset("mine", [Rule("q", "Q", extensions=["png"])])
        self.assertEqual(rules.list_presets(), ["mine"])
        self.assertEqual(rules.load_active()[0].destination, "P")
        with self.assertRaises(rules.RuleError):
            rules.save_preset(rules.ACTIVE, [])


if __name__ == "__main__":
    unittest.main()
