import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["SFOP_DATA_DIR"] = tempfile.mkdtemp()

import config  # noqa: E402
from utils import organizer, renamer, rules  # noqa: E402
from utils.rules import Rule, RuleError  # noqa: E402


def write(path: Path, text: str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


class TempCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        config.PRESETS_FILE.unlink(missing_ok=True)


class RuleTests(TempCase):
    def test_validation(self):
        bad = [Rule("", "A", extensions=[".x"]), Rule("r", "", extensions=[".x"]),
               Rule("r", "../escape", extensions=[".x"]), Rule("r", "A", name_regex="("),
               Rule("r", "A"), Rule("r", "A", min_size=10, max_size=1)]
        for rule in bad:
            with self.assertRaises(RuleError, msg=rule):
                rule.validate()
        Rule("ok", "Invoices", name_contains="invoice").validate()

    def test_matching_conditions(self):
        f = write(self.tmp / "Invoice_2026.pdf", "12345")
        self.assertTrue(Rule("a", "X", extensions=["pdf"], name_contains="invoice").matches(f))
        self.assertFalse(Rule("a", "X", extensions=[".docx"]).matches(f))
        self.assertTrue(Rule("a", "X", name_regex=r"\d{4}").matches(f))
        self.assertTrue(Rule("a", "X", min_size=5, max_size=5).matches(f))
        self.assertFalse(Rule("a", "X", min_size=6).matches(f))
        self.assertFalse(Rule("a", "X", extensions=["pdf"], enabled=False).matches(f))

    def test_organize_with_rules_first_match_wins(self):
        write(self.tmp / "invoice1.pdf")
        write(self.tmp / "notes.pdf")
        write(self.tmp / "pic.png")
        rs = [Rule("inv", "Finance/Invoices", name_contains="invoice", category="Documents"),
              Rule("pdfs", "AllPdfs", extensions=["pdf"])]
        result = organizer.organize(self.tmp, rules=rs)
        self.assertTrue((self.tmp / "Finance" / "Invoices" / "invoice1.pdf").exists())
        self.assertTrue((self.tmp / "AllPdfs" / "notes.pdf").exists())
        self.assertTrue((self.tmp / "Images" / "pic.png").exists())
        self.assertEqual(result.stats["Total"], 3)
        self.assertEqual(result.stats["Documents"], 1)

    def test_rules_dry_run_and_undo(self):
        write(self.tmp / "a.pdf")
        rs = [Rule("p", "P", extensions=["pdf"])]
        organizer.organize(self.tmp, rules=rs, dry_run=True)
        self.assertTrue((self.tmp / "a.pdf").exists())
        result = organizer.organize(self.tmp, rules=rs)
        organizer.undo(result.moves)
        self.assertTrue((self.tmp / "a.pdf").exists())

    def test_rule_never_overwrites(self):
        write(self.tmp / "P" / "a.pdf", "old")
        write(self.tmp / "a.pdf", "new")
        organizer.organize(self.tmp, rules=[Rule("p", "P", extensions=["pdf"])])
        self.assertEqual((self.tmp / "P" / "a.pdf").read_text(), "old")
        self.assertEqual((self.tmp / "P" / "a (1).pdf").read_text(), "new")

    def test_organize_with_rename_pattern(self):
        write(self.tmp / "a.png")
        write(self.tmp / "b.png")
        organizer.organize(self.tmp, rename_pattern="img_{n:03}.{ext}")
        self.assertTrue((self.tmp / "Images" / "img_001.png").exists())
        self.assertTrue((self.tmp / "Images" / "img_002.png").exists())

    def test_presets_roundtrip_and_skip_invalid(self):
        rules.save_preset("work", [Rule("p", "P", extensions=["pdf"])])
        self.assertEqual(rules.list_presets(), ["work"])
        self.assertEqual(rules.load_preset("work")[0].destination, "P")
        with self.assertRaises(RuleError):
            rules.save_preset("bad", [Rule("x", "../up", extensions=["a"])])
        self.assertEqual(rules.load_preset("missing"), [])
        config.PRESETS_FILE.write_text("{broken")
        self.assertEqual(rules.list_presets(), [])
        rules.save_preset("w", [Rule("p", "P", extensions=["pdf"])])
        self.assertTrue(rules.delete_preset("w"))
        self.assertFalse(rules.delete_preset("w"))


class RenameTests(TempCase):
    def test_pattern_tokens(self):
        f = write(self.tmp / "photo.JPG")
        self.assertEqual(renamer.apply_pattern("{name}_{n:03}.{ext}", f, 7), "photo_007.JPG")
        self.assertEqual(renamer.apply_pattern("{parent}-{name}", f), f"{self.tmp.name}-photo.JPG")
        self.assertRegex(renamer.apply_pattern("{date:%Y}_{name}", f), r"^\d{4}_photo\.JPG$")

    def test_plan_is_preview_only(self):
        f = write(self.tmp / "a.txt")
        plans = renamer.plan_rename([f], "new_{n}.{ext}")
        self.assertEqual(plans[0].target.name, "new_1.txt")
        self.assertTrue(f.exists())

    def test_execute_and_undo(self):
        a, b = write(self.tmp / "a.txt", "A"), write(self.tmp / "b.txt", "B")
        result = renamer.execute_rename(renamer.plan_rename([a, b], "doc_{n:02}.{ext}"))
        self.assertEqual(len(result.done), 2)
        self.assertEqual((self.tmp / "doc_02.txt").read_text(), "B")
        self.assertEqual(renamer.undo_rename(result.done), (2, 0))
        self.assertEqual(a.read_text(), "A")

    def test_find_replace_and_case(self):
        f = write(self.tmp / "My Draft.TXT")
        plan = renamer.plan_rename([f], find="Draft", replace="Final", case="lower")[0]
        self.assertEqual(plan.target.name, "my final.TXT")

    def test_collisions_flagged_not_overwritten(self):
        a, b = write(self.tmp / "a.txt", "A"), write(self.tmp / "b.txt", "B")
        existing = write(self.tmp / "same.txt", "E")
        plans = renamer.plan_rename([a, b], "same.txt")
        self.assertTrue(all(p.error for p in plans))
        renamer.execute_rename(plans)
        self.assertEqual(existing.read_text(), "E")
        self.assertTrue(a.exists() and b.exists())

    def test_duplicate_names_inside_batch(self):
        a, b = write(self.tmp / "a.txt"), write(self.tmp / "b.txt")
        plans = renamer.plan_rename([a, b], "x.{ext}")
        self.assertEqual(plans[0].error, "")
        self.assertIn("Same new name", plans[1].error)

    def test_illegal_and_reserved_names(self):
        f = write(self.tmp / "a.txt")
        self.assertEqual(renamer.plan_rename([f], "a:b?.{ext}")[0].target.name, "a_b_.txt")
        self.assertIn("Reserved", renamer.plan_rename([f], "CON.{ext}")[0].error)
        self.assertIn("empty", renamer.plan_rename([f], "")[0].error)

    def test_missing_source_and_permission_error(self):
        plans = renamer.plan_rename([self.tmp / "ghost.txt"], "x.txt")
        self.assertIn("missing", plans[0].error)
        f = write(self.tmp / "a.txt")
        with mock.patch("os.rename", side_effect=PermissionError):
            result = renamer.execute_rename(renamer.plan_rename([f], "b.txt"))
        self.assertIn("permission denied", result.errors[0])
        self.assertTrue(f.exists())

    def test_undo_skips_when_original_name_taken(self):
        a = write(self.tmp / "a.txt", "A")
        result = renamer.execute_rename(renamer.plan_rename([a], "b.txt"))
        write(a, "newcomer")
        self.assertEqual(renamer.undo_rename(result.done), (0, 1))
        self.assertEqual(a.read_text(), "newcomer")

    def test_large_batch(self):
        files = [write(self.tmp / f"f{i}.txt", str(i)) for i in range(1000)]
        result = renamer.execute_rename(renamer.plan_rename(files, "item_{n:04}.{ext}"))
        self.assertEqual((len(result.done), len(result.errors)), (1000, 0))


if __name__ == "__main__":
    unittest.main()
