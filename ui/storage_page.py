"""Storage page: where does the space go, what are the biggest files, and file search / details."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from utils import storage
from utils.file_types import CATEGORIES, CATEGORY_COLORS
from utils.storage import human_size
from utils.system import open_path

from . import theme
from .tasks import BackgroundTask
from .widgets import PageHeader, button, card, elide

MAX_RESULTS = 100


class StoragePage(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color=theme.PALETTE["bg"], corner_radius=0)
        self.app = app
        self.folder = ""
        self.task = BackgroundTask(self)

        self.header = PageHeader(self, "Storage & Search",
                                 "See what takes up space, find the biggest files and search by name, type, size or date")
        self.header.pack(fill="x", padx=32, pady=(28, 14))

        bar = card(self)
        bar.pack(fill="x", padx=32, pady=(0, 12))
        top = ctk.CTkFrame(bar, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=12)
        button(top, "Choose folder…", self.choose_folder, kind="secondary", width=140, height=38).pack(side="left")
        self.path_label = ctk.CTkLabel(top, text="No folder selected", font=theme.font(13),
                                       text_color=theme.PALETTE["muted"], anchor="w")
        self.path_label.pack(side="left", fill="x", expand=True, padx=12)
        self.cancel_button = button(top, "Cancel", self.task.cancel, kind="secondary", width=80, height=38, state="disabled")
        self.cancel_button.pack(side="right", padx=(6, 0))
        self.analyze_button = button(top, "Analyze", self.analyze, width=100, height=38)
        self.analyze_button.pack(side="right")
        self.status = ctk.CTkLabel(bar, text="Choose a folder and press Analyze.", font=theme.font(13),
                                   text_color=theme.PALETTE["muted"], anchor="w")
        self.status.pack(fill="x", padx=18, pady=(0, 12))

        self.body = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0,
                                           scrollbar_button_color=theme.PALETTE["border"])
        self.body.pack(fill="both", expand=True, padx=26, pady=(0, 20))

        self.usage = card(self.body)
        self.usage.pack(fill="x", padx=6, pady=6)
        self.usage_title = ctk.CTkLabel(self.usage, text="Usage by category", font=theme.font(15, "bold"),
                                        text_color=theme.PALETTE["text"], anchor="w")
        self.usage_title.pack(fill="x", padx=18, pady=(14, 6))
        self.usage_rows = ctk.CTkFrame(self.usage, fg_color="transparent", height=0)
        self.usage_rows.pack(fill="x", padx=18, pady=(0, 14))
        self.largest = card(self.body)
        self.largest.pack(fill="x", padx=6, pady=6)
        ctk.CTkLabel(self.largest, text="Largest files", font=theme.font(15, "bold"), text_color=theme.PALETTE["text"],
                     anchor="w").pack(fill="x", padx=18, pady=(14, 6))
        self.largest_rows = ctk.CTkFrame(self.largest, fg_color="transparent", height=0)
        self.largest_rows.pack(fill="x", padx=14, pady=(0, 12))

        search = card(self.body)
        search.pack(fill="x", padx=6, pady=6)
        ctk.CTkLabel(search, text="Search files", font=theme.font(15, "bold"), text_color=theme.PALETTE["text"],
                     anchor="w").pack(fill="x", padx=18, pady=(14, 6))
        form = ctk.CTkFrame(search, fg_color="transparent")
        form.pack(fill="x", padx=14)
        self.q_name = self._entry(form, "Name contains…", 190)
        self.q_ext = self._entry(form, "Type (e.g. pdf)", 120)
        self.q_min = self._entry(form, "Min MB", 80)
        self.q_max = self._entry(form, "Max MB", 80)
        self.q_days = self._entry(form, "Changed in last N days", 170)
        button(form, "Search", self.search, width=90, height=36).pack(side="left", padx=6)
        self.search_status = ctk.CTkLabel(search, text="", font=theme.font(12), text_color=theme.PALETTE["muted"],
                                          anchor="w")
        self.search_status.pack(fill="x", padx=18, pady=(6, 2))
        self.results = ctk.CTkFrame(search, fg_color="transparent", height=0)
        self.results.pack(fill="x", padx=14, pady=(0, 12))
        self._clear(self.usage_rows, "Analyze a folder to see its storage breakdown.")
        self._clear(self.largest_rows, "")

    def on_show(self) -> None:
        self.header.play()

    def _entry(self, master, placeholder: str, width: int):
        entry = ctk.CTkEntry(master, placeholder_text=placeholder, width=width, height=36, corner_radius=10,
                             border_width=1, border_color=theme.PALETTE["border"], fg_color=theme.PALETTE["surface2"],
                             font=theme.font(13))
        entry.pack(side="left", padx=4)
        return entry

    @staticmethod
    def _clear(frame, message: str = "") -> None:
        for child in frame.winfo_children():
            child.destroy()
        if message:
            ctk.CTkLabel(frame, text=message, font=theme.font(13), text_color=theme.PALETTE["muted"]).pack(pady=10)

    # ------------------------------------------------------------------ folder / analysis
    def choose_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Choose a folder")
        if chosen:
            self.folder = chosen
            self.path_label.configure(text=elide(chosen, 70))

    def _folder_ok(self) -> bool:
        if not self.folder:
            messagebox.showwarning("Warning", "Please choose a folder first.")
            return False
        if not Path(self.folder).is_dir():
            messagebox.showerror("Folder missing", "The selected folder no longer exists.")
            return False
        return True

    def _set_running(self, running: bool) -> None:
        self.analyze_button.configure(state="disabled" if running else "normal")
        self.cancel_button.configure(state="normal" if running else "disabled")

    def analyze(self) -> None:
        if self.task.running or not self._folder_ok():
            return
        folder = self.folder
        self._set_running(True)
        self.status.configure(text="Analyzing…", text_color=theme.PALETTE["muted"])
        self.task.start(lambda progress, cancelled: storage.analyze(folder, progress=progress, cancelled=cancelled),
                        self._analyze_done, self._error, lambda n: self.status.configure(text=f"Analyzing… {n:,} files"))

    def _error(self, message: str) -> None:
        self._set_running(False)
        self.status.configure(text="Failed", text_color=theme.PALETTE["danger"])
        messagebox.showerror("Error", message)

    def _analyze_done(self, report: storage.StorageReport) -> None:
        self._set_running(False)
        note = f"  •  {len(report.errors)} item(s) could not be read" if report.errors else ""
        state = "cancelled (partial)" if report.cancelled else "done"
        self.status.configure(text=f"{state.capitalize()}: {report.total_files:,} files  •  "
                                   f"{human_size(report.total_bytes)}{note}", text_color=theme.PALETTE["success"])
        if not report.cancelled:
            self.app.set_scan_info(files=report.total_files, bytes=report.total_bytes)
        self._clear(self.usage_rows)
        peak = max(report.bytes_by_category.values(), default=0) or 1
        for category in CATEGORIES:
            row = ctk.CTkFrame(self.usage_rows, fg_color="transparent")
            row.pack(fill="x", pady=3)
            ctk.CTkLabel(row, text=category, width=90, anchor="w", font=theme.font(13),
                         text_color=theme.PALETTE["muted"]).pack(side="left")
            bar = ctk.CTkProgressBar(row, height=10, corner_radius=5, progress_color=CATEGORY_COLORS[category],
                                     fg_color=theme.PALETTE["surface2"])
            bar.pack(side="left", fill="x", expand=True, padx=8)
            bar.set(report.bytes_by_category[category] / peak)
            ctk.CTkLabel(row, text=f"{human_size(report.bytes_by_category[category])}  •  "
                                   f"{report.count_by_category[category]:,} file{'' if report.count_by_category[category] == 1 else 's'}", width=170, anchor="e",
                         font=theme.font(12, "bold"), text_color=theme.PALETTE["text"]).pack(side="right")
        self._file_rows(self.largest_rows, [(p, s) for p, s in report.largest], "No files found.")

    # ------------------------------------------------------------------ file rows / details
    def _file_rows(self, frame, items: list[tuple[str, int]], empty: str) -> None:
        self._clear(frame, "" if items else empty)
        for path, size in items:
            row = ctk.CTkFrame(frame, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=human_size(size), width=80, anchor="w", font=theme.font(12, "bold"),
                         text_color=theme.PALETTE["accent"]).pack(side="left", padx=(4, 0))
            ctk.CTkLabel(row, text=elide(path, 70), anchor="w", font=theme.font(12),
                         text_color=theme.PALETTE["text"]).pack(side="left", fill="x", expand=True, padx=8)
            button(row, "Show", lambda p=path: open_path(str(Path(p).parent)), kind="secondary", width=60, height=26,
                   font=theme.font(12)).pack(side="right", padx=2)
            button(row, "Details", lambda p=path: self.show_details(p), kind="secondary", width=70, height=26,
                   font=theme.font(12)).pack(side="right", padx=2)

    def show_details(self, path: str) -> None:
        try:
            info = storage.file_info(path)
        except OSError as exc:
            messagebox.showerror("File not available", f"{path}\n\n{exc}")
            return
        messagebox.showinfo("File details", "\n".join(f"{k}: {v}" for k, v in info.items()))

    # ------------------------------------------------------------------ search
    @staticmethod
    def _number(entry, scale: float = 1.0):
        text = entry.get().strip()
        if not text:
            return None
        return float(text) * scale  # ValueError is handled by the caller

    def search(self) -> None:
        if self.task.running or not self._folder_ok():
            return
        try:
            min_size, max_size = self._number(self.q_min, 1024 ** 2), self._number(self.q_max, 1024 ** 2)
            days = self._number(self.q_days)
        except ValueError:
            messagebox.showwarning("Check your filters", "Size and days must be numbers.")
            return
        after = datetime.now() - timedelta(days=days) if days is not None else None
        folder, name, ext = self.folder, self.q_name.get(), self.q_ext.get()
        self._set_running(True)
        self.search_status.configure(text="Searching…")

        def work(progress, cancelled):
            return storage.search_files(folder, name, ext, None if min_size is None else int(min_size),
                                        None if max_size is None else int(max_size), modified_after=after,
                                        limit=MAX_RESULTS + 1, cancelled=cancelled)

        self.task.start(work, self._search_done, self._error)

    def _search_done(self, found: list) -> None:
        self._set_running(False)
        shown = found[:MAX_RESULTS]
        more = " (showing the first %d — narrow the filters)" % MAX_RESULTS if len(found) > MAX_RESULTS else ""
        self.search_status.configure(text=f"{len(shown)} file(s) found{more}")
        self._file_rows(self.results, [(p, s) for p, s, _ in shown], "No files match those filters.")
