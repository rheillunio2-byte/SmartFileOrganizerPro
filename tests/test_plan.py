import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["SFOP_DATA_DIR"] = tempfile.mkdtemp()

from utils import organizer  # noqa: E402
from utils.rules import Rule  # noqa: E402


def write(path: Path, text="x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


class TempCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())


class PlanTests(TempCase):
    def test_plan_matches_real_run_and_touches_nothing(self):
        for n in ("a.png", "b.pdf", "c.xyz"):
            write(self.tmp / n)
        plan = organizer.plan_moves(self.tmp)
        self.assertTrue(all(m.source.exists() for m in plan))
        result = organizer.organize(self.tmp)
        self.assertEqual({(str(m.source), str(m.destination)) for m in plan}, set(result.moves))

    def test_plan_gives_clashing_names_distinct_targets(self):
        write(self.tmp / "Images" / "a.png", "old")
        write(self.tmp / "a.png", "new")
        write(self.tmp / "sub" / "a.png", "other")
        plan = organizer.plan_moves(self.tmp, recursive=True)
        targets = [m.destination.name for m in plan]
        self.assertEqual(sorted(targets), ["a (1).png", "a (2).png"])

    def test_plan_reports_rule_name_and_rename(self):
        write(self.tmp / "invoice.pdf")
        plan = organizer.plan_moves(self.tmp, rules=[Rule("inv", "Fin", name_contains="invoice")],
                                    rename_pattern="x_{n}.{ext}")
        self.assertEqual((plan[0].rule, plan[0].destination), ("inv", self.tmp / "Fin" / "x_1.pdf"))

    def test_rule_matching_disabled_category_still_planned(self):
        write(self.tmp / "a.pdf")
        plan = organizer.plan_moves(self.tmp, enabled=["Images"], rules=[Rule("p", "P", extensions=["pdf"])])
        self.assertEqual(len(plan), 1)

    def test_file_already_in_destination_is_skipped(self):
        write(self.tmp / "a.pdf")
        plan = organizer.plan_moves(self.tmp, rules=[Rule("p", ".", extensions=["pdf"])])
        self.assertEqual(plan, [])

    def test_bad_folder(self):
        with self.assertRaises(NotADirectoryError):
            organizer.plan_moves(self.tmp / "missing")


class RecursiveTests(TempCase):
    def test_default_is_top_level_only(self):
        write(self.tmp / "a.png")
        write(self.tmp / "sub" / "b.png")
        self.assertEqual(len(organizer.plan_moves(self.tmp)), 1)
        self.assertEqual(organizer.scan(self.tmp)["Total"], 1)

    def test_recursive_picks_up_nested_files_and_undo_restores_them(self):
        write(self.tmp / "a.png")
        write(self.tmp / "sub" / "deep" / "b.png", "B")
        write(self.tmp / "sub" / "c.pdf")
        self.assertEqual(organizer.scan(self.tmp, recursive=True)["Total"], 3)
        result = organizer.organize(self.tmp, recursive=True)
        self.assertEqual(result.stats["Total"], 3)
        self.assertTrue((self.tmp / "Images" / "b.png").exists())
        self.assertTrue((self.tmp / "Documents" / "c.pdf").exists())
        self.assertEqual(organizer.undo(result.moves), (3, 0))
        self.assertEqual((self.tmp / "sub" / "deep" / "b.png").read_text(), "B")
        self.assertTrue((self.tmp / "a.png").exists())

    def test_already_organised_files_are_left_alone(self):
        write(self.tmp / "Images" / "done.png")
        write(self.tmp / "new.png")
        result = organizer.organize(self.tmp, recursive=True)
        self.assertEqual([Path(s).name for s, _ in result.moves], ["new.png"])
        self.assertTrue((self.tmp / "Images" / "done.png").exists())

    def test_rerun_is_idempotent(self):
        write(self.tmp / "sub" / "a.png")
        organizer.organize(self.tmp, recursive=True)
        self.assertEqual(organizer.organize(self.tmp, recursive=True).moves, [])

    def test_hidden_folders_and_symlinked_folders_are_skipped(self):
        write(self.tmp / ".git" / "x.png")
        real = write(self.tmp / "outside" / "y.png").parent
        link = self.tmp / "link"
        try:
            os.symlink(real, link)
        except (OSError, NotImplementedError):
            link = None
        names = [m.source.name for m in organizer.plan_moves(self.tmp, recursive=True)]
        self.assertNotIn("x.png", names)
        self.assertEqual(names.count("y.png"), 1)  # only via the real folder

    def test_unreadable_subfolder_is_reported_not_fatal(self):
        write(self.tmp / "ok.png")
        (self.tmp / "locked").mkdir()
        real = Path.iterdir

        def deny(path):
            if path.name == "locked":
                raise PermissionError("denied")
            return real(path)
        errors: list[str] = []
        with mock.patch.object(Path, "iterdir", deny):
            plan = organizer.plan_moves(self.tmp, recursive=True, errors=errors)
        self.assertEqual(len(plan), 1)
        self.assertEqual(len(errors), 1)

    def test_recursive_with_rules_and_large_tree(self):
        for i in range(1200):
            write(self.tmp / f"d{i % 25}" / f"s{i % 4}" / f"f{i}.{('png', 'pdf', 'txt')[i % 3]}", str(i))
        result = organizer.organize(self.tmp, recursive=True, rules=[Rule("p", "PDFs", extensions=["pdf"])])
        self.assertEqual((result.stats["Total"], result.errors), (1200, []))
        self.assertEqual(len(list((self.tmp / "PDFs").iterdir())), 400)
        self.assertEqual(organizer.undo(result.moves), (1200, 0))


if __name__ == "__main__":
    unittest.main()
