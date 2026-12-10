"""Tools page: custom rules + presets, bulk rename (with preview and undo) and watch mode."""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from utils import history_manager, renamer, rules as rules_mod, safe_ops
from utils.file_types import CATEGORIES
from utils.rules import Rule, RuleError
from utils.watcher import Watcher

from . import theme
from .tasks import BackgroundTask
from .widgets import PageHeader, button, card, elide

MAX_PREVIEW = 100
WATCH_INTERVAL_MS = 10_000
CASES = {"No change": "", "lowercase": "lower", "UPPERCASE": "upper", "Title Case": "title"}


def _entry(master, placeholder: str, width: int, **grid):
    entry = ctk.CTkEntry(master, placeholder_text=placeholder, width=width, height=34, corner_radius=10,
                         border_width=1, border_color=theme.PALETTE["border"], fg_color=theme.PALETTE["surface2"],
                         font=theme.font(13))
    entry.pack(side="left", padx=4)
    return entry


def _title(master, text: str, hint: str = "") -> None:
    ctk.CTkLabel(master, text=text, font=theme.font(15, "bold"), text_color=theme.PALETTE["text"], anchor="w"
                 ).pack(fill="x", padx=18, pady=(14, 0 if hint else 6))
    if hint:
        ctk.CTkLabel(master, text=hint, font=theme.font(12), text_color=theme.PALETTE["muted"], anchor="w",
                     justify="left", wraplength=700).pack(fill="x", padx=18, pady=(0, 8))


def _menu(master, values, width):
    return ctk.CTkOptionMenu(master, values=values, width=width, height=34, corner_radius=10, font=theme.font(13),
                             fg_color=theme.PALETTE["surface2"], button_color=theme.PALETTE["border"],
                             button_hover_color=theme.PALETTE["accent"], text_color=theme.PALETTE["text"],
                             dropdown_fg_color=theme.PALETTE["surface"], dropdown_text_color=theme.PALETTE["text"],
                             dropdown_hover_color=theme.PALETTE["surface2"], dropdown_font=theme.font(13))


def _row(master) -> ctk.CTkFrame:
    row = ctk.CTkFrame(master, fg_color="transparent")
    row.pack(fill="x", padx=14, pady=3)
    return row


class ToolsPage(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=theme.PALETTE["bg"], corner_radius=0)
        self.app = app
        self.task = BackgroundTask(self)
        self.rename_folder = ""
        self.watch_folder = ""
        self.watcher: Watcher | None = None
        self.watch_task = BackgroundTask(self)
        self.plans: list[renamer.RenamePlan] = []
        self.last_rename_id = ""

        self.header = PageHeader(self, "Tools", "Custom rules, bulk rename and automatic watching")
        self.header.pack(fill="x", padx=32, pady=(28, 14))
        body = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0,
                                      scrollbar_button_color=theme.PALETTE["border"])
        body.pack(fill="both", expand=True, padx=26, pady=(0, 20))
        self._build_rules(card(body))
        self._build_rename(card(body))
        self._build_watch(card(body))
        for frame in body.winfo_children():
            frame.pack(fill="x", padx=6, pady=6)
        self._render_rules()

    def on_show(self) -> None:
        self.header.play()
        self._refresh_presets()

    # ================================================================== custom rules
    def _build_rules(self, box) -> None:
        _title(box, "Custom organization rules",
               "Checked top to bottom, first match wins. Files that match no rule use the normal categories. "
               "Rules apply to the Organize page and watch mode.")
        self.rules_list = ctk.CTkFrame(box, fg_color="transparent", height=0)
        self.rules_list.pack(fill="x", padx=14, pady=(0, 6))
        r1, r2 = _row(box), _row(box)
        self.r_name = _entry(r1, "Rule name", 150)
        self.r_dest = _entry(r1, "Destination folder (e.g. Invoices)", 250)
        self.r_ext = _entry(r1, "Types: pdf, docx", 150)
        self.r_contains = _entry(r2, "Name contains", 150)
        self.r_regex = _entry(r2, "Regex", 120)
        self.r_min = _entry(r2, "Min MB", 70)
        self.r_max = _entry(r2, "Max MB", 70)
        button(r2, "Add rule", self.add_rule, width=90, height=34).pack(side="left", padx=6)
        r3 = _row(box)
        self.preset_menu = _menu(r3, ["(none)"], 170)
        self.preset_menu.pack(side="left", padx=4)
        button(r3, "Load", self.load_preset, kind="secondary", width=70, height=34).pack(side="left", padx=2)
        button(r3, "Delete", self.delete_preset, kind="secondary", width=70, height=34).pack(side="left", padx=2)
        self.preset_name = _entry(r3, "Save current rules as…", 190)
        button(r3, "Save preset", self.save_preset, kind="secondary", width=100, height=34).pack(side="left", padx=2)
        ctk.CTkFrame(box, height=10, fg_color="transparent").pack()
        self._refresh_presets()

    def _render_rules(self) -> None:
        for child in self.rules_list.winfo_children():
            child.destroy()
        if not self.app.rules:
            ctk.CTkLabel(self.rules_list, text="No custom rules yet.", font=theme.font(13),
                         text_color=theme.PALETTE["muted"]).pack(anchor="w", padx=4, pady=6)
        for index, rule in enumerate(self.app.rules):
            row = ctk.CTkFrame(self.rules_list, fg_color=theme.PALETTE["surface2"], corner_radius=10)
            row.pack(fill="x", pady=3)
            parts = [", ".join(rule.extensions)] if rule.extensions else []
            if rule.name_contains:
                parts.append(f'name has "{rule.name_contains}"')
            if rule.name_regex:
                parts.append(f"regex {rule.name_regex}")
            if rule.min_size is not None:
                parts.append(f"≥ {rule.min_size / 1024 ** 2:g} MB")
            if rule.max_size is not None:
                parts.append(f"≤ {rule.max_size / 1024 ** 2:g} MB")
            ctk.CTkLabel(row, text=f"{index + 1}. {rule.name}", font=theme.font(13, "bold"),
                         text_color=theme.PALETTE["text"], width=150, anchor="w").pack(side="left", padx=(12, 4), pady=8)
            ctk.CTkLabel(row, text=elide(" • ".join(parts) + f"   →   {rule.destination}", 80), font=theme.font(12),
                         text_color=theme.PALETTE["muted"], anchor="w").pack(side="left", fill="x", expand=True)
            button(row, "Remove", lambda i=index: self.remove_rule(i), kind="secondary", width=70, height=26,
                   font=theme.font(12)).pack(side="right", padx=(2, 10))
            if index:
                button(row, "↑", lambda i=index: self.move_rule(i), kind="secondary", width=34, height=26,
                       font=theme.font(12)).pack(side="right", padx=2)

    def _persist_rules(self) -> None:
        try:
            rules_mod.save_active(self.app.rules)
        except (RuleError, OSError):
            pass
        self._render_rules()

    @staticmethod
    def _mb(entry):
        text = entry.get().strip()
        return int(float(text) * 1024 ** 2) if text else None

    def add_rule(self) -> None:
        try:
            exts = [e.strip() for e in self.r_ext.get().replace(";", ",").split(",") if e.strip()]
            rule = Rule(self.r_name.get().strip(), self.r_dest.get().strip(), extensions=exts,
                        name_contains=self.r_contains.get().strip(), name_regex=self.r_regex.get().strip(),
                        min_size=self._mb(self.r_min), max_size=self._mb(self.r_max))
            rule.validate()
        except ValueError as exc:  # RuleError is a ValueError; bad numbers land here too
            messagebox.showwarning("Check the rule", str(exc) if isinstance(exc, RuleError) else "Sizes must be numbers.")
            return
        self.app.rules.append(rule)
        for entry in (self.r_name, self.r_dest, self.r_ext, self.r_contains, self.r_regex, self.r_min, self.r_max):
            entry.delete(0, "end")
        self._persist_rules()
        self.app.toast.show(f"Rule '{rule.name}' added", "success")

    def remove_rule(self, index: int) -> None:
        if 0 <= index < len(self.app.rules):
            del self.app.rules[index]
            self._persist_rules()

    def move_rule(self, index: int) -> None:
        r = self.app.rules
        if 0 < index < len(r):
            r[index - 1], r[index] = r[index], r[index - 1]
            self._persist_rules()

    def _refresh_presets(self) -> None:
        names = rules_mod.list_presets()
        self.preset_menu.configure(values=names or ["(none)"])
        self.preset_menu.set(names[0] if names else "(none)")

    def save_preset(self) -> None:
        try:
            rules_mod.save_preset(self.preset_name.get().strip(), self.app.rules)
        except RuleError as exc:
            messagebox.showwarning("Cannot save preset", str(exc))
            return
        self._refresh_presets()
        self.app.toast.show("Preset saved", "success")

    def load_preset(self) -> None:
        loaded = rules_mod.load_preset(self.preset_menu.get())
        if not loaded:
            self.app.toast.show("That preset is empty or missing", "info")
            return
        self.app.rules[:] = loaded
        self._persist_rules()
        self.app.toast.show(f"Loaded {len(loaded)} rule(s)", "success")

    def delete_preset(self) -> None:
        name = self.preset_menu.get()
        if name != "(none)" and messagebox.askyesno("Delete preset", f"Delete the saved preset '{name}'?\n"
                                                    "Your files are not affected."):
            rules_mod.delete_preset(name)
            self._refresh_presets()

    # ================================================================== bulk rename
    def _build_rename(self, box) -> None:
        _title(box, "Bulk rename",
               "Tokens: {name} {ext} {n} / {n:03} {date} / {date:%Y%m%d} {parent}.  Preview first — nothing changes "
               "until you press Rename, and it never overwrites.")
        r1, r2, r3 = _row(box), _row(box), _row(box)
        button(r1, "Choose folder…", lambda: self._pick("rename"), kind="secondary", width=140, height=34).pack(side="left")
        self.rename_label = ctk.CTkLabel(r1, text="No folder selected", font=theme.font(13),
                                         text_color=theme.PALETTE["muted"], anchor="w")
        self.rename_label.pack(side="left", padx=10)
        self.p_pattern = _entry(r2, "Pattern, e.g. photo_{n:03}.{ext}", 260)
        self.p_pattern.insert(0, "{name}.{ext}")
        self.p_start = _entry(r2, "Start #", 70)
        self.p_ext = _entry(r2, "Only type (optional)", 150)
        self.p_find = _entry(r3, "Find text", 150)
        self.p_replace = _entry(r3, "Replace with", 150)
        self.p_case = _menu(r3, list(CASES), 130)
        self.p_case.pack(side="left", padx=4)
        self.p_case.set("No change")
        button(r3, "Preview", self.preview_rename, kind="secondary", width=90, height=34).pack(side="left", padx=(10, 2))
        self.rename_button = button(r3, "Rename", self.run_rename, width=90, height=34, state="disabled")
        self.rename_button.pack(side="left", padx=2)
        self.undo_rename_button = button(r3, "Undo last rename", self.undo_rename, kind="secondary", width=140,
                                         height=34, state="disabled")
        self.undo_rename_button.pack(side="left", padx=2)
        self.rename_status = ctk.CTkLabel(box, text="", font=theme.font(12), text_color=theme.PALETTE["muted"], anchor="w")
        self.rename_status.pack(fill="x", padx=18, pady=(4, 0))
        self.preview_frame = ctk.CTkFrame(box, fg_color="transparent", height=0)
        self.preview_frame.pack(fill="x", padx=14, pady=(0, 12))

    def _pick(self, which: str) -> None:
        chosen = filedialog.askdirectory(title="Choose a folder")
        if not chosen:
            return
        if which == "rename":
            self.rename_folder = chosen
            self.rename_label.configure(text=elide(chosen, 70))
            self.plans = []
            self.rename_button.configure(state="disabled")
        else:
            self.watch_folder = chosen
            self.watch_label.configure(text=elide(chosen, 70))

    def _rename_files(self) -> list[Path]:
        ext = self.p_ext.get().strip().lower().lstrip(".")
        files = [p for p in Path(self.rename_folder).iterdir()
                 if p.is_file() and not p.is_symlink() and not p.name.startswith(".")
                 and (not ext or p.suffix.lower() == "." + ext)]
        return sorted(files, key=lambda p: p.name.lower())

    def preview_rename(self) -> None:
        if not self.rename_folder or not Path(self.rename_folder).is_dir():
            messagebox.showwarning("Warning", "Please choose an existing folder first.")
            return
        try:
            start = int(self.p_start.get().strip() or "1")
        except ValueError:
            messagebox.showwarning("Check your input", "Start # must be a whole number.")
            return
        self.plans = renamer.plan_rename(self._rename_files(), self.p_pattern.get(), start, self.p_find.get(),
                                         self.p_replace.get(), CASES.get(self.p_case.get(), ""))
        for child in self.preview_frame.winfo_children():
            child.destroy()
        changes = [p for p in self.plans if p.changed and not p.error]
        errors = [p for p in self.plans if p.error]
        for plan in [p for p in self.plans if p.changed or p.error][:MAX_PREVIEW]:
            text = f"{plan.source.name}   →   {plan.target.name}" + (f"      ⚠ {plan.error}" if plan.error else "")
            ctk.CTkLabel(self.preview_frame, text=elide(text, 110), font=theme.font(12), anchor="w",
                         text_color=theme.PALETTE["danger"] if plan.error else theme.PALETTE["text"]
                         ).pack(fill="x", padx=4, pady=1)
        self.rename_status.configure(text=f"{len(changes)} file(s) will be renamed, {len(errors)} problem(s), "
                                          f"{len(self.plans) - len(changes) - len(errors)} unchanged.")
        self.rename_button.configure(state="normal" if changes else "disabled")

    def run_rename(self) -> None:
        todo = [p for p in self.plans if p.changed and not p.error]
        if not todo or self.task.running:
            return
        if not messagebox.askyesno("Rename files", f"Rename {len(todo):,} file(s) in:\n{self.rename_folder}\n\n"
                                   "You can undo this afterwards."):
            return
        self.rename_button.configure(state="disabled")
        self.task.start(lambda progress, cancelled: renamer.execute_rename(todo), self._rename_done,
                        lambda msg: messagebox.showerror("Rename failed", msg))

    def _rename_done(self, result: renamer.RenameResult) -> None:
        if result.done:
            entry = history_manager.save_history(self.rename_folder, {"Total": len(result.done)}, result.done,
                                                 kind="rename")
            self.last_rename_id = entry["id"]
            self.undo_rename_button.configure(state="normal")
            self.app.after_history_change(None)
        self.plans = []
        self.rename_status.configure(text=f"Renamed {len(result.done):,} file(s)"
                                          + (f", {len(result.errors)} skipped" if result.errors else ""))
        if result.errors:
            messagebox.showwarning("Some files were skipped", "\n".join(result.errors[:12]))
        self.app.toast.show(f"Renamed {len(result.done):,} files", "success")

    def undo_rename(self) -> None:
        if not self.last_rename_id:
            return
        restored, skipped = history_manager.undo_entry(self.last_rename_id)
        self.undo_rename_button.configure(state="disabled")
        self.app.after_history_change(None)
        self.rename_status.configure(text=f"Restored {restored:,} name(s)" + (f", {skipped} skipped" if skipped else ""))

    # ================================================================== watch mode
    def _build_watch(self, box) -> None:
        _title(box, "Watch a folder",
               "Checks every 10 seconds and organizes NEW files once they have finished arriving (size unchanged, "
               "no .part/.crdownload). Uses your categories and custom rules. Every run is saved to History and can be undone.")
        row = _row(box)
        button(row, "Choose folder…", lambda: self._pick("watch"), kind="secondary", width=140, height=34).pack(side="left")
        self.watch_label = ctk.CTkLabel(row, text="No folder selected", font=theme.font(13),
                                        text_color=theme.PALETTE["muted"], anchor="w")
        self.watch_label.pack(side="left", padx=10)
        self.watch_switch = ctk.CTkSwitch(box, text="Watch this folder and organize new files automatically",
                                          command=self.toggle_watch, progress_color=theme.PALETTE["accent"],
                                          font=theme.font(13), text_color=theme.PALETTE["text"])
        self.watch_switch.pack(anchor="w", padx=18, pady=(6, 2))
        self.watch_status = ctk.CTkLabel(box, text="Not watching.", font=theme.font(12),
                                         text_color=theme.PALETTE["muted"], anchor="w")
        self.watch_status.pack(fill="x", padx=18, pady=(0, 14))

    def toggle_watch(self) -> None:
        if not self.watch_switch.get():
            self.stop_watch("Stopped watching.")
            return
        if not self.watch_folder:
            self.watch_switch.deselect()
            messagebox.showwarning("Warning", "Please choose a folder to watch first.")
            return
        try:
            watcher = Watcher(self.watch_folder, rules=list(self.app.rules))
        except safe_ops.FileOpError as exc:
            self.watch_switch.deselect()
            messagebox.showerror("Cannot watch this folder", str(exc))
            return
        if not messagebox.askyesno("Start watching",
                                   f"New files in:\n{self.watch_folder}\n\nwill be moved into category folders "
                                   "automatically while this app is open.\nEvery run can be undone from History."):
            self.watch_switch.deselect()
            return
        self.watcher = watcher
        self.watch_status.configure(text="Watching… (checks every 10 s)", text_color=theme.PALETTE["success"])
        self.after(WATCH_INTERVAL_MS, self._watch_tick)

    def stop_watch(self, message: str) -> None:
        self.watcher = None
        self.watch_status.configure(text=message, text_color=theme.PALETTE["muted"])

    def _watch_tick(self) -> None:
        watcher = self.watcher
        if watcher is None:
            return
        if not self.watch_task.running:
            self.watch_task.start(lambda progress, cancelled: watcher.poll(), self._watch_done, self._watch_error)
        self.after(WATCH_INTERVAL_MS, self._watch_tick)

    def _watch_done(self, result) -> None:
        if result is None or self.watcher is None:
            return
        if result.moves:
            history_manager.save_history(str(self.watcher.folder), result.stats, result.moves, kind="watch")
            self.app.after_history_change(None)
            self.watch_status.configure(text=f"Last: organized {result.stats['Total']:,} new file(s)",
                                        text_color=theme.PALETTE["success"])
            self.app.toast.show(f"Watch: organized {result.stats['Total']:,} new file(s)", "success")
        if result.errors:
            self.watch_status.configure(text=f"{len(result.errors)} file(s) skipped: {result.errors[0]}",
                                        text_color=theme.PALETTE["danger"])

    def _watch_error(self, message: str) -> None:
        self.watch_switch.deselect()
        self.stop_watch(f"Stopped: {message}")
        self.app.toast.show("Watching stopped — the folder is not available", "error")
