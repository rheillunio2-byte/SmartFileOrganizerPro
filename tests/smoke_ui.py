"""Headless UI smoke test (run:  python -m tests.smoke_ui)."""

import os
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ["SFOP_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests import stub_tk  # noqa: E402

tk, ctk = stub_tk.install()

import config  # noqa: E402
from ui import anim, theme, wordmark, cursor_fx  # noqa: E402
from ui.main_window import MainWindow  # noqa: E402
from utils import history_manager, settings_manager  # noqa: E402

wordmark.ImageTk = None  # no real Tk imaging here

adv, fire = stub_tk.advance, stub_tk.fire


def check(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        raise SystemExit(1)


settings_manager.load(); settings_manager.set_value("auto_open_folder", False)
app = MainWindow()
adv(0.5)
check(app.current == "dashboard", "main window builds and shows the dashboard")

# canvases get a size event -> build glyphs / folder / bar chart / drop zone
for w in list(stub_tk.Widget.registry):
    if w._binds.get("<Configure>") and not w._destroyed:
        fire(w, "<Configure>", width=w.kw.get("width_px", 900), height=w.kw.get("height_px", 400))
adv(3.0)

wm = app.dashboard.wordmark
check(len(wm.glyphs) == 9, f"wordmark built {len(wm.glyphs)} glyphs (SmartFile)")
check(all(g.off == [0.0, 0.0] for g in wm.glyphs), "wordmark intro settled to home positions")

# hover a letter, drag it, release, click-kick it
g0 = wm.glyphs[3]
x1, y1, x2, y2 = g0.ink()
cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
fire(wm, "<Motion>", x=cx, y=cy)
adv(0.6)
check(wm._focus == 3 and g0.outline > 0.9, "hovering a letter selects it and turns it into an outline")
fire(wm, "<ButtonPress-1>", x=cx, y=cy)
fire(wm, "<Motion>", x=cx + 40, y=cy - 30)
adv(0.3)
check(g0.off[0] > 20, "dragging moves the letter")
fire(wm, "<ButtonRelease-1>", x=cx + 40, y=cy - 30)
adv(3.0)
check(abs(g0.off[0]) < 1 and abs(g0.off[1]) < 1, "dragged letter springs back home")
fire(wm, "<ButtonPress-1>", x=cx, y=cy)
fire(wm, "<ButtonRelease-1>", x=cx, y=cy)
adv(0.12)
check(any(abs(g.off[1]) > 1 for g in wm.glyphs), "clicking kicks the letter and ripples to neighbours")
adv(3.0)
fire(wm, "<Leave>")
adv(5.0)  # idle sweep
check(wm.inside is False, "idle sweep runs without errors")

# all pages
for key in ("organize", "history", "settings", "about", "dashboard"):
    app.show_page(key)
    adv(0.6)
check(app.current == "dashboard", "navigation through all five pages")

# organize flow with a real temp folder
work = Path(tempfile.mkdtemp())
for name in ("a.png", "b.jpg", "c.pdf", "d.mp3", "e.zip", "f.weird", "g.mp4"):
    (work / name).write_text(name)
org = app.organize_page
app.show_page("organize")
adv(0.3)
ff = org.folder
fire(ff, "<Configure>", width=500, height=340)
adv(3.5)
org.set_folder(str(work))
check(org.counts["Images"] == 2 and org.counts["Others"] == 1, "folder scan fills category counts")
check(all(p.mode == "free" for p in ff.pills), "folder pills left the folder and entered the floating world")

pill = ff.pills[1]  # Documents: toggle off by clicking
fire(ff, "<ButtonPress-1>", x=pill.x, y=pill.y)
fire(ff, "<ButtonRelease-1>", x=pill.x, y=pill.y)
check("Documents" not in ff.get_selected(), "clicking a pill disables its category")
fire(ff, "<ButtonPress-1>", x=pill.x, y=pill.y)
fire(ff, "<ButtonRelease-1>", x=pill.x, y=pill.y)
check("Documents" in ff.get_selected(), "clicking again re-enables it")

pill = ff.pills[0]  # drag + throw
fire(ff, "<ButtonPress-1>", x=pill.x, y=pill.y)
fire(ff, "<Motion>", x=pill.x + 50, y=pill.y - 40)
adv(0.1)
fire(ff, "<ButtonRelease-1>", x=pill.x + 50, y=pill.y - 40)
adv(2.0)
zone_ok = all(0 <= p.x <= ff._geo["W"] and 0 <= p.y <= ff._geo["H"] for p in ff.pills)
check(zone_ok, "thrown pills stay inside the world")

# collapse / reopen the folder
g = ff._geo
fire(ff, "<ButtonPress-1>", x=g["fx"] + 20, y=g["fy"] + g["fh"] - 10)
adv(2.0)
check(not ff.open and all(p.mode == "hidden" for p in ff.pills), "clicking the folder closes it and pills return")
fire(ff, "<ButtonPress-1>", x=g["fx"] + 20, y=g["fy"] + g["fh"] - 10)
adv(3.0)
check(ff.open and all(p.mode == "free" for p in ff.pills), "reopening floats the pills out again")

# organize only Images + Others (turn off Music) with a real worker thread
mus = [p for p in ff.pills if p.key == "Music"][0]
fire(ff, "<ButtonPress-1>", x=mus.x, y=mus.y)
fire(ff, "<ButtonRelease-1>", x=mus.x, y=mus.y)
org.organize_files()
for _ in range(200):
    adv(0.05)
    if not org.running:
        break
    time.sleep(0.01)
check(not org.running, "organize finished")
check((work / "Images" / "a.png").exists() and (work / "d.mp3").exists(), "disabled category left untouched")
entries = history_manager.load_history()
check(len(entries) == 1 and entries[0]["stats"]["Images"] == 2 and entries[0]["moves"], "run saved to history with undo data")
check(app.dashboard.stats["Total"] == 6, "dashboard updated after the run")
check(org.undo_button.kw.get("state") == "normal", "undo button enabled")

# preview-only mode moves nothing
org.preview_only._value = 1
before = sorted(p.name for p in work.rglob("*"))
org.rescan()
org.organize_files()
for _ in range(100):
    adv(0.05)
    if not org.running:
        break
    time.sleep(0.01)
check(sorted(p.name for p in work.rglob("*")) == before, "preview-only does not move files")
org.preview_only._value = 0

# undo
org.undo_last()
check((work / "a.png").exists() and not (work / "Images").exists(), "undo restores files and tidies folders")
check(history_manager.last_undoable() is None and app.dashboard.stats["Total"] == 0, "dashboard/history reflect the undo")

# history page: render, search, export
hp = app.history_page
hp.load_history()
hp.search_entry._value = "images"
hp.search_history()
adv(1.0)
hp.search_entry._value = "zzz"
hp.search_history()

# settings
sp = app.settings_page
sp._on_mode("Light"); adv(0.2)
check(ctk._mode == "Light", "light mode applied")
sp._on_mode("Dark"); adv(0.2)
sp._on_accent("Emerald")
check(settings_manager.get("accent") == "Emerald", "accent persisted")
sp.switches["animations"]._value = 0
sp._on_switch("animations", sp._on_animations)
check(anim.ENABLED is False, "animations can be turned off")
app.show_page("about"); adv(0.5)  # instant tweens with animations off
sp.reset_settings()
check(anim.ENABLED is True and settings_manager.get("accent") == "Indigo", "reset restores defaults")

# cursor overlay on a pretend Windows machine
cursor_fx.CursorFX.supported = staticmethod(lambda: True)
cursor_fx.CursorFX._make_click_through = staticmethod(lambda w: True)
app.cursor_fx = cursor_fx.CursorFX(app)
check(app.cursor_fx.enable(), "cursor overlay enables")
for i in range(40):
    stub_tk.POINTER[:] = [100 + i * 9, 200 + i * 4]
    adv(0.016)
fire(app, "<ButtonPress-1>")
app.cursor_fx._on_press(stub_tk.Event(x_root=300, y_root=300))
adv(1.0)
app.cursor_fx.disable()
check(not app.cursor_fx.active, "cursor overlay disables cleanly")

# ---- Stage 4 pages: duplicates, storage, recovery, per-run undo -------------------------------
import sys as _sys  # noqa: E402
from utils import journal, safe_ops  # noqa: E402

mb = _sys.modules["tkinter.messagebox"]


def wait(task):
    for _ in range(400):
        adv(0.05)
        if not task.running:
            return
        time.sleep(0.01)


app.show_page("duplicates"); adv(0.5)
dd = Path(tempfile.mkdtemp())
(dd / "one.txt").write_text("same content"); (dd / "two.txt").write_text("same content"); (dd / "other.txt").write_text("different")
dp = app.duplicates_page
dp.folder = str(dd)
dp.scan(); wait(dp.task)
check(dp.report and len(dp.report.groups) == 1 and dp.report.duplicate_files == 1, "duplicates page finds one group by content")
check(len(dp.keep) == 1, "a copy to keep is pre-selected")
mb.askyesno = lambda *a, **k: False
dp.quarantine_selected()
check(sum(1 for f in dd.iterdir()) == 3, "declining the confirmation moves nothing")
mb.askyesno = lambda *a, **k: True
dp.quarantine_selected(); wait(dp.task)
check(sum(1 for f in dd.iterdir()) == 2 and len(safe_ops.list_batches()) == 1, "extras go to quarantine, one copy stays")
check(not dp.report.groups, "resolved group disappears from the list")
dp.restore_last()
check(sum(1 for f in dd.iterdir()) == 3 and not safe_ops.list_batches(), "restore puts the quarantined file back")
dp.scan(); wait(dp.task); dp.quarantine_selected(); wait(dp.task)
mb.askyesno = lambda *a, **k: False
dp.empty_quarantine()
check(len(safe_ops.list_batches()) == 1, "declining permanent deletion keeps the quarantine")
mb.askyesno = lambda *a, **k: True
dp.empty_quarantine()
check(not safe_ops.list_batches(), "confirmed permanent deletion empties the quarantine")

app.show_page("storage"); adv(0.5)
sp = app.storage_page
sp.folder = str(dd)
sp.analyze(); wait(sp.task)
check("2 files" in sp.status._text, "storage page analyzes the folder")
check(len(sp.largest_rows.winfo_children()) == 2, "largest files are listed")
sp.q_name._value = "other"
sp.search(); wait(sp.task)
check(len(sp.results.winfo_children()) == 1, "search finds the file by name")
sp.q_min._value = "abc"
before = len(sp.results.winfo_children())
sp.search()
check(not sp.task.running and len(sp.results.winfo_children()) == before, "bad filter input is rejected without running")

# interrupted-run recovery on start-up
rd = Path(tempfile.mkdtemp())
(rd / "x.png").write_text("x")
moved = safe_ops.safe_move(rd / "x.png", rd / "Images" / "x.png")
j = journal.Journal(rd); j.record(rd / "x.png", moved, "Images"); j.abandon()
mb.askyesno = lambda *a, **k: True   # Yes = undo
app._recover_interrupted()
check((rd / "x.png").exists() and not journal.pending(), "start-up recovery can undo an interrupted run")
moved = safe_ops.safe_move(rd / "x.png", rd / "Images" / "x.png")
j = journal.Journal(rd); j.record(rd / "x.png", moved, "Images"); j.abandon()
mb.askyesno = lambda *a, **k: False  # No = keep
app._recover_interrupted()
kept = history_manager.undoable_entries()[0]
check(not journal.pending() and kept["stats"]["Images"] == 1, "start-up recovery can keep it in History")
mb.askyesno = lambda *a, **k: True
app.history_page.undo_entry(kept["id"])
check((rd / "x.png").exists(), "any history entry can be undone from the History page")

# ---- Stage 5: tools page (rules, rename, watch) and dashboard scan info -----------------------
from utils import rules as rules_mod  # noqa: E402

check("Duplicates" in app.dashboard.meta._text and "Scanned" in app.dashboard.meta._text,
      "dashboard shows scan and duplicate savings")

app.show_page("tools"); adv(0.5)
tp = app.tools_page
for entry, text in ((tp.r_name, "inv"), (tp.r_dest, "Docs"), (tp.r_ext, "pdf"), (tp.r_contains, ""), (tp.r_regex, ""),
                    (tp.r_min, ""), (tp.r_max, "")):
    entry._value = text
tp.add_rule()
check(len(app.rules) == 1 and rules_mod.load_active()[0].destination == "Docs", "rule added and saved between runs")
tp.r_name._value, tp.r_dest._value = "bad", "../escape"
msgs = len(stub_tk.MESSAGES)
tp.add_rule()
check(len(app.rules) == 1 and len(stub_tk.MESSAGES) == msgs + 1, "unsafe rule is rejected with a message")
tp.r_dest._value, tp.r_ext._value = "More", "png"
tp.r_name._value = "second"
tp.add_rule(); tp.move_rule(1)
check([r.name for r in app.rules] == ["second", "inv"], "rules can be reordered")
tp.preset_name._value = "work"; tp.save_preset()
app.rules.clear(); tp.preset_menu.set("work"); tp.load_preset()
check(len(app.rules) == 2, "preset saved and loaded")
tp.remove_rule(0); tp.remove_rule(0)
check(app.rules == [] and rules_mod.load_active() == [], "rules removed")

# organize page uses the active rules
settings_manager.set_value("auto_open_folder", False)
app.rules.append(rules_mod.Rule("inv", "Docs", extensions=["pdf"]))
od = Path(tempfile.mkdtemp()); (od / "x.pdf").write_text("x")
app.show_page("organize"); adv(0.5)
org.set_folder(str(od)); org.preview_only._value = 0
org.organize_files()
for _ in range(200):
    adv(0.05)
    if not org.running:
        break
    time.sleep(0.01)
check((od / "Docs" / "x.pdf").exists(), "organize page applies custom rules")
app.rules.clear()

# bulk rename: preview -> rename -> undo
app.show_page("tools"); adv(0.5)
rn = Path(tempfile.mkdtemp())
for name in ("a.txt", "b.txt"):
    (rn / name).write_text(name)
tp.rename_folder = str(rn)
tp.p_pattern._value, tp.p_start._value, tp.p_ext._value, tp.p_find._value, tp.p_replace._value = "doc_{n:02}.{ext}", "", "", "", ""
tp.preview_rename()
check(len([p for p in tp.plans if p.changed and not p.error]) == 2 and tp.rename_button.kw.get("state") == "normal",
      "rename preview lists the changes")
check((rn / "a.txt").exists(), "preview does not rename anything")
tp.run_rename(); wait(tp.task)
check((rn / "doc_01.txt").exists() and (rn / "doc_02.txt").exists(), "rename runs")
check(history_manager.load_history()[-1]["kind"] == "rename", "rename is recorded in History")
tp.undo_rename()
check((rn / "a.txt").read_text() == "a.txt" and (rn / "b.txt").exists(), "rename can be undone")

# watch mode: protected folder refused, then a real watch over a temp folder
tp.watch_folder = str(Path.home()); tp.watch_switch._value = 1
tp.toggle_watch()
check(tp.watcher is None and tp.watch_switch.get() == 0, "watching a protected folder is refused")
wd = Path(tempfile.mkdtemp()); (wd / "new.png").write_text("x"); (wd / "movie.mp4.part").write_text("x")
tp.watch_folder = str(wd); tp.watch_switch._value = 1
tp.toggle_watch()
check(tp.watcher is not None, "watch mode starts after confirmation")
for _ in range(60):
    adv(1.0)
    time.sleep(0.02)
    if (wd / "Images" / "new.png").exists():
        break
adv(0.5)  # let the UI thread pick up the finished result
check((wd / "Images" / "new.png").exists() and (wd / "movie.mp4.part").exists(), "watch moves the finished file, leaves the partial download")
check(any(e.get("kind") == "watch" for e in history_manager.load_history()), "watch run is saved to History")
tp.watch_switch._value = 0; tp.toggle_watch()
check(tp.watcher is None, "watching can be stopped")

# ---- planned-moves table + subfolders ----------------------------------------------------------
pw_dir = Path(tempfile.mkdtemp())
(pw_dir / "top.png").write_text("x"); (pw_dir / "sub").mkdir(); (pw_dir / "sub" / "deep.pdf").write_text("x")
app.show_page("organize"); adv(0.5)
org.set_folder(str(pw_dir))
check(org.counts["Images"] == 1 and org.counts["Documents"] == 0, "scan is top-level by default")
org.recursive_switch._value = 1; org._on_recursive()
check(org.counts["Documents"] == 1, "'Include subfolders' counts nested files")
org.show_plan()
check(org.plan_window.rows == 2 and (pw_dir / "top.png").exists(), "planned-moves window lists the moves and moves nothing")
org.plan_window.destroy()
app.rules.append(rules_mod.Rule("pdfs", "PDFs", extensions=["pdf"]))
pill_docs = [p for p in ff.pills if p.key == "Documents"][0]
if "Documents" in ff.get_selected():
    fire(ff, "<ButtonPress-1>", x=pill_docs.x, y=pill_docs.y); fire(ff, "<ButtonRelease-1>", x=pill_docs.x, y=pill_docs.y)
check(len(org._plan()) == 2, "a rule still plans files whose category is switched off")
org.preview_only._value = 0
org.organize_files()
for _ in range(200):
    adv(0.05)
    if not org.running:
        break
    time.sleep(0.01)
check((pw_dir / "PDFs" / "deep.pdf").exists() and (pw_dir / "Images" / "top.png").exists(), "recursive organize with rules runs")
app.rules.clear()

app._close()
print("ALL SMOKE CHECKS PASSED")
