"""A window listing exactly what an organize run would do (nothing has moved yet)."""

from __future__ import annotations

from pathlib import Path

import customtkinter as ctk

from utils.file_types import CATEGORY_COLORS
from utils.organizer import PlannedMove

from . import theme
from .widgets import button, elide

MAX_ROWS = 300


def _rel(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


class PlanWindow(ctk.CTkToplevel):
    def __init__(self, parent, base: str, moves: list[PlannedMove], on_organize):
        super().__init__(parent)
        self.title("Planned moves — nothing has been moved yet")
        self.geometry("860x560")
        self.configure(fg_color=theme.PALETTE["bg"])
        self.after(120, self.lift)
        base_path = Path(base)

        ctk.CTkLabel(self, text=f"{len(moves):,} file(s) would move", font=theme.font(20, "bold"),
                     text_color=theme.PALETTE["text"], anchor="w").pack(fill="x", padx=22, pady=(18, 0))
        ctk.CTkLabel(self, text=elide(base, 100), font=theme.font(12), text_color=theme.PALETTE["muted"],
                     anchor="w").pack(fill="x", padx=22, pady=(0, 8))
        lst = ctk.CTkScrollableFrame(self, fg_color=theme.PALETTE["surface"], corner_radius=12)
        lst.pack(fill="both", expand=True, padx=18, pady=(0, 10))
        self.rows = 0
        for move in moves[:MAX_ROWS]:
            row = ctk.CTkFrame(lst, fg_color="transparent")
            row.pack(fill="x", padx=6, pady=1)
            ctk.CTkLabel(row, text=f" {move.category} ", font=theme.font(11, "bold"), corner_radius=6, width=84,
                         text_color="#ffffff", fg_color=CATEGORY_COLORS.get(move.category, "#94a3b8")
                         ).pack(side="left", padx=(4, 8))
            text = f"{_rel(move.source, base_path)}   →   {_rel(move.destination, base_path)}"
            if move.rule:
                text += f"      (rule: {move.rule})"
            ctk.CTkLabel(row, text=elide(text, 95), font=theme.font(12), text_color=theme.PALETTE["text"],
                         anchor="w").pack(side="left", fill="x", expand=True)
            self.rows += 1
        if len(moves) > MAX_ROWS:
            ctk.CTkLabel(lst, text=f"… and {len(moves) - MAX_ROWS:,} more (all of them will be moved).",
                         font=theme.font(12), text_color=theme.PALETTE["muted"]).pack(pady=10)

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=18, pady=(0, 16))
        button(bar, "Close", self.destroy, kind="secondary", width=100, height=38).pack(side="right", padx=(8, 0))
        organize = button(bar, "Organize now", lambda: (self.destroy(), on_organize()), width=140, height=38)
        organize.pack(side="right")
        if not moves:
            organize.configure(state="disabled")
