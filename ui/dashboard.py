import customtkinter as ctk

from utils.file_types import CATEGORIES, CATEGORY_COLORS, empty_stats
from utils.statistics import get_lifetime_statistics
from utils.storage import human_size

from . import theme
from .widgets import PageHeader, StatCard, card
from .wordmark import TechWordmark
from . import anim


class Dashboard(ctk.CTkScrollableFrame):
    """Fits a 760px-tall window; scrolls on smaller screens instead of clipping."""

    def __init__(self, parent):
        super().__init__(parent, fg_color=theme.PALETTE["bg"], corner_radius=0,
                         scrollbar_button_color=theme.PALETTE["border"])
        self.stats = empty_stats()
        self.lifetime = {"totals": empty_stats(), "runs": 0, "last_run": ""}
        self.scan_info: dict = {}

        self.header = PageHeader(self, "Dashboard", "A live overview of your last organization run")
        self.header.pack(fill="x", padx=32, pady=(22, 12))

        hero = card(self, corner_radius=20)
        hero.pack(fill="x", padx=32, pady=(0, 10))
        self.wordmark = TechWordmark(hero, text="SmartFile", height=128, base_size=66)
        self.wordmark.pack(fill="x", padx=10, pady=(6, 0))
        ctk.CTkLabel(hero, text="Hover a letter  •  drag it  •  click to kick", font=theme.font(11),
                     text_color=theme.PALETTE["muted"]).pack(pady=(0, 8))

        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.pack(fill="x", padx=26, pady=(0, 4))
        self.cards: dict[str, StatCard] = {}
        for index, key in enumerate(CATEGORIES):
            stat = StatCard(grid, key, CATEGORY_COLORS[key])
            stat.grid(row=index // 3, column=index % 3, padx=6, pady=6, sticky="nsew")
            self.cards[key] = stat
        for col in range(3):
            grid.grid_columnconfigure(col, weight=1, uniform="stat")

        overview = card(self)
        overview.pack(fill="x", padx=32, pady=(6, 20))
        left = ctk.CTkFrame(overview, fg_color="transparent", height=0)
        left.pack(side="left", padx=(22, 26), pady=14)
        ctk.CTkLabel(left, text="Files organized (last run)", font=theme.font(14, "bold"),
                     text_color=theme.PALETTE["text"]).pack(anchor="w")
        self.total_label = ctk.CTkLabel(left, text="0", font=theme.font(46, "bold"),
                                        text_color=theme.PALETTE["accent"], anchor="w")
        self.total_label.pack(anchor="w")
        ctk.CTkFrame(overview, width=1, height=0, fg_color=theme.PALETTE["border"]).pack(side="left", fill="y", pady=16)
        self.meta = ctk.CTkLabel(overview, text="", font=theme.font(13), text_color=theme.PALETTE["muted"],
                                 justify="left", anchor="w")
        self.meta.pack(side="left", padx=26, pady=14)

    # called by MainWindow every time the page is shown
    def on_show(self) -> None:
        self.header.play()
        self.wordmark.replay()
        self.update_statistics(self.stats, animate=True)

    def update_statistics(self, stats: dict, animate: bool = True) -> None:
        self.stats = {k: int(stats.get(k, 0)) for k in [*CATEGORIES, "Total"]}
        self.lifetime = get_lifetime_statistics()
        total = self.stats["Total"]
        for index, key in enumerate(CATEGORIES):
            if animate:
                self.cards[key].animate_to(self.stats[key], total, delay=index * 70)
            else:
                self.cards[key].value.configure(text=f"{self.stats[key]:,}")
        if animate:
            anim.count_up(self, self.total_label, total, 1100, 200)
        else:
            self.total_label.configure(text=f"{total:,}")
        self._refresh_meta()

    def update_scan_info(self, info: dict) -> None:
        """Latest Storage / Duplicates scan results (shown under the totals)."""
        self.scan_info = dict(info)
        self._refresh_meta()

    def _refresh_meta(self) -> None:
        life, info = self.lifetime, self.scan_info
        last = life["last_run"] or "—"
        lines = [f"Lifetime: {life['totals']['Total']:,} files in {life['runs']} run(s)", f"Last run: {last}"]
        if "files" in info:
            lines.append(f"Scanned: {info['files']:,} files • {human_size(info.get('bytes', 0))}")
        if "dup_files" in info:
            lines.append(f"Duplicates: {info['dup_files']:,} • can free {human_size(info.get('dup_bytes', 0))}")
        self.meta.configure(text="\n".join(lines))
