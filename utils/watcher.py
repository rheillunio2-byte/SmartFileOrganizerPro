"""Watch mode: poll a folder and organise NEW files once they have finished arriving.

No background magic: the caller decides when to call ``poll()`` (the UI does it on a timer). A file is only
moved after it was seen with the same size and modification time on two polls in a row, and temporary
download files (.part, .crdownload, ...) are never touched.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from . import organizer, safe_ops
from .rules import Rule

PARTIAL_SUFFIXES = {".part", ".crdownload", ".download", ".tmp", ".temp", ".partial", ".opdownload"}


class Watcher:
    def __init__(self, folder: str | Path, enabled: Iterable[str] | None = None, rules: list[Rule] | None = None):
        self.folder = safe_ops.validate_folder(folder)  # protected folders are refused
        self.enabled = list(enabled) if enabled is not None else None
        self.rules = rules or []
        self._seen: dict[str, tuple[int, float]] = {}

    def _snapshot(self) -> dict[str, tuple[int, float]]:
        snap = {}
        for path in self.folder.iterdir():
            try:
                if organizer._is_candidate(path) and path.suffix.lower() not in PARTIAL_SUFFIXES:
                    st = path.stat()
                    snap[path.name] = (st.st_size, st.st_mtime)
            except OSError:
                continue
        return snap

    def poll(self) -> organizer.OrganizeResult | None:
        """One check. Returns the result if something was organised, else ``None``."""
        current = self._snapshot()
        stable = {name for name, sig in current.items() if self._seen.get(name) == sig}
        self._seen = {n: sig for n, sig in current.items() if n not in stable}
        if not stable:
            return None
        result = organizer.organize(self.folder, self.enabled, rules=self.rules,
                                    include=lambda p: p.name in stable)
        return result if result.moves or result.errors else None
