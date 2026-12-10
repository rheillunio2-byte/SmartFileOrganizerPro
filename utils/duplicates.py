"""Duplicate detection: group by size, then by partial hash, then confirm with a full SHA-256.

Files are read in chunks, so large files never get loaded into memory.
"""

from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

CHUNK = 1024 * 1024
PARTIAL = 64 * 1024

ProgressCallback = Callable[[str, int, int], None]  # (stage, done, total)


@dataclass
class DuplicateGroup:
    sha256: str
    size: int
    files: list[str]

    @property
    def wasted_bytes(self) -> int:
        """Space freed if only one copy is kept."""
        return self.size * (len(self.files) - 1)


@dataclass
class DuplicateReport:
    groups: list[DuplicateGroup] = field(default_factory=list)
    scanned: int = 0
    errors: list[str] = field(default_factory=list)
    cancelled: bool = False

    @property
    def wasted_bytes(self) -> int:
        return sum(g.wasted_bytes for g in self.groups)

    @property
    def duplicate_files(self) -> int:
        return sum(len(g.files) - 1 for g in self.groups)


def hash_file(path: str | Path, limit: int | None = None) -> str:
    """SHA-256 of a file (or of its first ``limit`` bytes), read in chunks."""
    digest = hashlib.sha256()
    remaining = limit
    with open(path, "rb") as fh:
        while True:
            size = CHUNK if remaining is None else min(CHUNK, remaining)
            if size <= 0:
                break
            block = fh.read(size)
            if not block:
                break
            digest.update(block)
            if remaining is not None:
                remaining -= len(block)
    return digest.hexdigest()


def _walk(folder: Path, recursive: bool, errors: list[str]):
    stack = [folder]
    while stack:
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
                            yield Path(entry.path), entry.stat(follow_symlinks=False).st_size
                    except OSError as exc:
                        errors.append(f"{entry.path}: {exc}")
        except OSError as exc:  # permission denied, folder vanished...
            errors.append(f"{current}: {exc}")


def find_duplicates(
    folder: str | Path,
    recursive: bool = True,
    min_size: int = 1,
    progress: ProgressCallback | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> DuplicateReport:
    """Find files with identical content under ``folder``. Never modifies anything."""
    report = DuplicateReport()
    by_size: dict[int, list[Path]] = defaultdict(list)
    for path, size in _walk(Path(folder), recursive, report.errors):
        report.scanned += 1
        if size >= min_size:
            by_size[size].append(path)

    candidates = [(size, paths) for size, paths in by_size.items() if len(paths) > 1]
    total = sum(len(p) for _, p in candidates)
    done = 0
    for size, paths in candidates:
        partial: dict[str, list[Path]] = defaultdict(list)
        for path in paths:
            if cancelled and cancelled():
                report.cancelled = True
                return report
            try:
                partial[hash_file(path, PARTIAL)].append(path)
            except OSError as exc:
                report.errors.append(f"{path}: {exc}")
            done += 1
            if progress:
                progress("quick check", done, total)
        for same_start in partial.values():
            if len(same_start) < 2:
                continue
            full: dict[str, list[str]] = defaultdict(list)
            for path in same_start:
                if cancelled and cancelled():
                    report.cancelled = True
                    return report
                try:
                    full[hash_file(path)].append(str(path))
                except OSError as exc:
                    report.errors.append(f"{path}: {exc}")
            for digest, files in full.items():
                if len(files) > 1:
                    report.groups.append(DuplicateGroup(digest, size, sorted(files)))
    report.groups.sort(key=lambda g: g.wasted_bytes, reverse=True)
    return report


def suggest_keep(group: DuplicateGroup, strategy: str = "oldest") -> str:
    """Pick which copy to keep: 'oldest', 'newest' or 'shortest' (shortest path)."""
    def mtime(p: str) -> float:
        try:
            return os.stat(p).st_mtime
        except OSError:
            return float("inf")
    if strategy == "newest":
        return max(group.files, key=lambda p: (mtime(p) if mtime(p) != float("inf") else -1, p))
    if strategy == "shortest":
        return min(group.files, key=lambda p: (len(p), p))
    return min(group.files, key=lambda p: (mtime(p), p))


def removal_list(group: DuplicateGroup, keep: str) -> list[str]:
    """Copies to remove given the one the user keeps. Refuses if nothing would be kept."""
    if keep not in group.files:
        raise ValueError("The copy to keep must be one of the group's files.")
    return [f for f in group.files if f != keep]
