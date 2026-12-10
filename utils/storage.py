"""Storage analysis, file search and metadata. Read-only: nothing here changes any file."""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterator

from .file_types import CATEGORIES, classify, empty_stats

Cancel = Callable[[], bool]


def human_size(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def walk_files(folder: str | Path, recursive: bool = True, errors: list[str] | None = None,
               cancelled: Cancel | None = None) -> Iterator[tuple[Path, os.stat_result]]:
    """Yield ``(path, stat)`` for regular files. Skips symlinks; unreadable folders go to ``errors``."""
    stack = [Path(folder)]
    while stack:
        if cancelled and cancelled():
            return
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if recursive:
                                stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            yield Path(entry.path), entry.stat(follow_symlinks=False)
                    except OSError as exc:
                        if errors is not None:
                            errors.append(f"{entry.path}: {exc}")
        except OSError as exc:
            if errors is not None:
                errors.append(f"{current}: {exc}")


@dataclass
class StorageReport:
    total_files: int = 0
    total_bytes: int = 0
    count_by_category: dict[str, int] = field(default_factory=empty_stats)
    bytes_by_category: dict[str, int] = field(default_factory=lambda: {c: 0 for c in CATEGORIES})
    largest: list[tuple[str, int]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    cancelled: bool = False


def analyze(folder: str | Path, recursive: bool = True, top: int = 10,
            progress: Callable[[int], None] | None = None, cancelled: Cancel | None = None) -> StorageReport:
    """Count files and bytes per category and list the largest files."""
    report = StorageReport()
    big: list[tuple[int, str]] = []
    for path, st in walk_files(folder, recursive, report.errors, cancelled):
        category = classify(path)
        report.total_files += 1
        report.total_bytes += st.st_size
        report.count_by_category[category] += 1
        report.count_by_category["Total"] += 1
        report.bytes_by_category[category] += st.st_size
        big.append((st.st_size, str(path)))
        if len(big) > top * 20:  # keep memory small on huge folders
            big = sorted(big, reverse=True)[:top]
        if progress and report.total_files % 200 == 0:
            progress(report.total_files)
    report.cancelled = bool(cancelled and cancelled())
    report.largest = [(p, s) for s, p in sorted(big, reverse=True)[:top]]
    return report


def search_files(folder: str | Path, name: str = "", extension: str = "", min_size: int | None = None,
                 max_size: int | None = None, modified_after: datetime | None = None,
                 modified_before: datetime | None = None, recursive: bool = True, limit: int = 500,
                 cancelled: Cancel | None = None) -> list[tuple[str, int, float]]:
    """Find files by name part, extension, size and modification date. Returns ``(path, size, mtime)``."""
    name = name.lower().strip()
    ext = extension.lower().strip()
    if ext and not ext.startswith("."):
        ext = "." + ext
    after = modified_after.timestamp() if modified_after else None
    before = modified_before.timestamp() if modified_before else None
    found = []
    for path, st in walk_files(folder, recursive, cancelled=cancelled):
        if name and name not in path.name.lower():
            continue
        if ext and path.suffix.lower() != ext:
            continue
        if min_size is not None and st.st_size < min_size:
            continue
        if max_size is not None and st.st_size > max_size:
            continue
        if after is not None and st.st_mtime < after:
            continue
        if before is not None and st.st_mtime > before:
            continue
        found.append((str(path), st.st_size, st.st_mtime))
        if len(found) >= limit:
            break
    return found


def file_info(path: str | Path) -> dict[str, str]:
    """Readable metadata for one file (no hashing, so it is instant even for huge files)."""
    p = Path(path)
    st = p.stat()
    fmt = lambda ts: datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")  # noqa: E731
    return {
        "Name": p.name, "Folder": str(p.parent), "Category": classify(p),
        "Extension": p.suffix.lower() or "(none)", "Size": f"{human_size(st.st_size)} ({st.st_size:,} bytes)",
        "Modified": fmt(st.st_mtime), "Created/Changed": fmt(st.st_ctime),
        "Read-only": "yes" if not os.access(p, os.W_OK) else "no",
        "Permissions": stat.filemode(st.st_mode),
    }
