"""Duplicates page: find identical files, choose which copy to keep, move the rest to quarantine (restorable)."""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from utils import duplicates, safe_ops
from utils.storage import human_size
from utils.system import open_path

from . import theme
from .tasks import BackgroundTask
from .widgets import PageHeader, button, card, elide

MAX_GROUPS = 40


class DuplicatesPage(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=theme.PALETTE["bg"], corner_radius=0)
        self.app = app
        self.folder = ""
        self.report: duplicates.DuplicateReport | None = None
        self.keep: dict[str, str] = {}          # group hash -> path to keep
        self.task = BackgroundTask(self)

        self.header = PageHeader(self, "Duplicate Finder",
                                 "Finds files with identical content. Nothing is deleted — extras go to a restorable quarantine")
        self.header.pack(fill="x", padx=32, pady=(28, 14))

        bar = card(self)
        bar.pack(fill="x", padx=32, pady=(0, 12))
        top = ctk.CTkFrame(bar, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(12, 6))
        button(top, "Choose folder…", self.choose_folder, kind="secondary", width=140, height=38).pack(side="left")
        self.path_label = ctk.CTkLabel(top, text="No folder selected", font=theme.font(13),
                                       text_color=theme.PALETTE["muted"], anchor="w")
        self.path_label.pack(side="left", fill="x", expand=True, padx=12)
        self.cancel_button = button(top, "Cancel", self.task.cancel, kind="secondary", width=80, height=38, state="disabled")
        self.cancel_button.pack(side="right", padx=(6, 0))
        self.scan_button = button(top, "Scan", self.scan, width=90, height=38)
        self.scan_button.pack(side="right")
        self.progress = ctk.CTkProgressBar(bar, height=8, corner_radius=4, progress_color=theme.PALETTE["accent"],
                                           fg_color=theme.PALETTE["surface2"])
        self.progress.pack(fill="x", padx=16, pady=(2, 4))
        self.progress.set(0)
        self.status = ctk.CTkLabel(bar, text="Choose a folder and press Scan.", font=theme.font(13),
                                   text_color=theme.PALETTE["muted"], anchor="w")
        self.status.pack(fill="x", padx=18, pady=(0, 12))

        actions = card(self)
        actions.pack(fill="x", padx=32, pady=(0, 12))
        self.summary = ctk.CTkLabel(actions, text="", font=theme.font(14, "bold"), text_color=theme.PALETTE["text"],
                                    anchor="w")
        self.summary.pack(side="left", padx=18, pady=12)
        self.quarantine_button = button(actions, "Move extras to quarantine", self.quarantine_selected, kind="danger",
                                        width=210, height=36, state="disabled")
        self.quarantine_button.pack(side="right", padx=(6, 14), pady=10)
        button(actions, "Empty quarantine…", self.empty_quarantine, kind="secondary", width=150, height=36
               ).pack(side="right", padx=4, pady=10)
        button(actions, "Restore last", self.restore_last, kind="secondary", width=110, height=36
               ).pack(side="right", padx=4, pady=10)

        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0,
                                           scrollbar_button_color=theme.PALETTE["border"])
        self.list.pack(fill="both", expand=True, padx=26, pady=(0, 20))
        self._empty("Nothing scanned yet.")

    def on_show(self) -> None:
        self.header.play()

    # ------------------------------------------------------------------ scanning
    def choose_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Choose a folder to scan for duplicates")
        if chosen:
            self.folder = chosen
            self.path_label.configure(text=elide(chosen, 70))

    def scan(self) -> None:
        if self.task.running:
            return
        if not self.folder:
            messagebox.showwarning("Warning", "Please choose a folder first.")
            return
        try:
            folder = safe_ops.validate_folder(self.folder)
        except safe_ops.FileOpError as exc:
            messagebox.showerror("Cannot scan this folder", str(exc))
            return
        self._set_running(True)
        self.progress.set(0)
        self.status.configure(text="Reading files…", text_color=theme.PALETTE["muted"])

        def work(progress, cancelled):
            return duplicates.find_duplicates(folder, progress=lambda s, d, t: progress(s, d, t), cancelled=cancelled)

        self.task.start(work, self._scan_done, self._scan_error, self._scan_progress)

    def _scan_progress(self, stage: str, done: int, total: int) -> None:
        self.progress.set(done / total if total else 0)
        self.status.configure(text=f"Checking {stage}: {done:,}/{total:,} files")

    def _scan_error(self, message: str) -> None:
        self._set_running(False)
        self.status.configure(text="Scan failed", text_color=theme.PALETTE["danger"])
        messagebox.showerror("Scan failed", message)

    def _scan_done(self, report: duplicates.DuplicateReport) -> None:
        self._set_running(False)
        self.report = report
        self.keep = {g.sha256: duplicates.suggest_keep(g, "oldest") for g in report.groups}
        self.progress.set(1)
        if not report.cancelled:
            self.app.set_scan_info(dup_files=report.duplicate_files, dup_bytes=report.wasted_bytes)
        note = f"  •  {len(report.errors)} item(s) could not be read" if report.errors else ""
        if report.cancelled:
            self.status.configure(text="Scan cancelled — results are incomplete." + note, text_color=theme.PALETTE["muted"])
        else:
            self.status.configure(text=f"Scanned {report.scanned:,} file(s)." + note, text_color=theme.PALETTE["success"])
        self._render()

    def _set_running(self, running: bool) -> None:
        self.scan_button.configure(state="disabled" if running else "normal")
        self.cancel_button.configure(state="normal" if running else "disabled")

    # ------------------------------------------------------------------ results
    def _empty(self, text: str) -> None:
        for child in self.list.winfo_children():
            child.destroy()
        ctk.CTkLabel(self.list, text=text, font=theme.font(14), text_color=theme.PALETTE["muted"]).pack(pady=50)

    def _removals(self) -> list[str]:
        out: list[str] = []
        for group in (self.report.groups if self.report else []):
            out += duplicates.removal_list(group, self.keep[group.sha256])
        return out

    def _render(self) -> None:
        report = self.report
        if not report or not report.groups:
            self.summary.configure(text="No duplicates found." if report else "")
            self.quarantine_button.configure(state="disabled")
            self._empty("No duplicate files found in this folder." if report else "Nothing scanned yet.")
            return
        self.summary.configure(text=f"{report.duplicate_files:,} extra copies in {len(report.groups):,} groups  •  "
                                    f"can free {human_size(report.wasted_bytes)}")
        self.quarantine_button.configure(state="normal")
        for child in self.list.winfo_children():
            child.destroy()
        for group in report.groups[:MAX_GROUPS]:
            self._group_card(group)
        if len(report.groups) > MAX_GROUPS:
            ctk.CTkLabel(self.list, text=f"Showing the {MAX_GROUPS} biggest of {len(report.groups):,} groups. "
                         "Quarantine moves ALL extras in every group.", font=theme.font(12),
                         text_color=theme.PALETTE["muted"]).pack(pady=12)

    def _group_card(self, group: duplicates.DuplicateGroup) -> None:
        box = card(self.list, corner_radius=14)
        box.pack(fill="x", padx=6, pady=6)
        ctk.CTkLabel(box, text=f"{len(group.files)} copies  •  {human_size(group.size)} each  •  "
                               f"{human_size(group.wasted_bytes)} wasted", font=theme.font(14, "bold"),
                     text_color=theme.PALETTE["text"], anchor="w").pack(fill="x", padx=18, pady=(12, 4))
        for path in group.files:
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(fill="x", padx=14, pady=2)
            kept = self.keep[group.sha256] == path
            button(row, "✓ Keeping" if kept else "Keep this", lambda g=group, p=path: self._set_keep(g, p),
                   kind="primary" if kept else "secondary", width=100, height=28, font=theme.font(12, "bold")
                   ).pack(side="left")
            ctk.CTkLabel(row, text=elide(path, 80), font=theme.font(12),
                         text_color=theme.PALETTE["text"] if kept else theme.PALETTE["muted"], anchor="w"
                         ).pack(side="left", fill="x", expand=True, padx=10)
            button(row, "Show", lambda p=path: open_path(str(Path(p).parent)), kind="secondary", width=60, height=28,
                   font=theme.font(12)).pack(side="right")
        ctk.CTkFrame(box, height=8, fg_color="transparent").pack()

    def _set_keep(self, group: duplicates.DuplicateGroup, path: str) -> None:
        self.keep[group.sha256] = path
        self._render()

    # ------------------------------------------------------------------ quarantine
    def quarantine_selected(self) -> None:
        extras = self._removals()
        if not extras or self.task.running:
            return
        wasted = self.report.wasted_bytes
        if not messagebox.askyesno(
                "Move extras to quarantine",
                f"Move {len(extras):,} duplicate file(s) ({human_size(wasted)}) to quarantine?\n\n"
                "The copy you chose in each group stays where it is.\n"
                "Quarantined files are NOT deleted — use 'Restore last' to put them back."):
            return
        self._set_running(True)
        self.status.configure(text="Moving extras to quarantine…", text_color=theme.PALETTE["muted"])
        self.task.start(lambda progress, cancelled: safe_ops.quarantine(extras, reason="duplicates"),
                        self._quarantine_done, self._scan_error)

    def _quarantine_done(self, batch: dict) -> None:
        self._set_running(False)
        moved = {item["original"] for item in batch["items"]}
        for group in self.report.groups:
            group.files = [f for f in group.files if f not in moved]
        self.report.groups = [g for g in self.report.groups if len(g.files) > 1]
        self.app.set_scan_info(dup_files=self.report.duplicate_files, dup_bytes=self.report.wasted_bytes)
        self._render()
        text = f"Quarantined {len(moved):,} file(s)"
        if batch["errors"]:
            text += f" — {len(batch['errors'])} skipped"
            messagebox.showwarning("Some files were skipped", "\n".join(batch["errors"][:12]))
        self.status.configure(text=text, text_color=theme.PALETTE["success"])
        self.app.toast.show(text, "success")

    def restore_last(self) -> None:
        batches = safe_ops.list_batches()
        if not batches:
            self.app.toast.show("Quarantine is empty", "info")
            return
        batch = batches[0]
        if not messagebox.askyesno("Restore last quarantine",
                                   f"Put {len(batch['items']):,} file(s) back where they came from?"):
            return
        restored, skipped = safe_ops.restore_batch(batch["id"])
        self.app.toast.show(f"Restored {restored:,} file(s)" + (f", {skipped} skipped" if skipped else ""), "info")

    def empty_quarantine(self) -> None:
        batches = safe_ops.list_batches()
        count = sum(len(b["items"]) for b in batches)
        if not count:
            self.app.toast.show("Quarantine is empty", "info")
            return
        if not messagebox.askyesno(
                "Permanently delete quarantine",
                f"PERMANENTLY delete {count:,} quarantined file(s)?\n\nThis cannot be undone and the files "
                "will NOT go to the Recycle Bin.", icon="warning"):
            return
        for batch in batches:
            safe_ops.purge_batch(batch["id"], confirmed=True)
        self.app.toast.show(f"Permanently deleted {count:,} file(s)", "info")
