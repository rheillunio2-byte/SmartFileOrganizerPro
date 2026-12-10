"""Core logic: scan a folder, plan the moves, perform them (journaled), and undo them."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Iterator

from . import renamer, safe_ops
from .file_types import CATEGORIES, IGNORED_NAMES, classify, empty_stats
from .journal import Journal
from .rules import Rule, first_match

ProgressCallback = Callable[[int, int, str], None]


@dataclass
class OrganizeResult:
    stats: dict[str, int] = field(default_factory=empty_stats)
    moves: list[tuple[str, str]] = field(default_factory=list)  # (source, destination)
    errors: list[str] = field(default_factory=list)
    dry_run: bool = False
    cancelled: bool = False


def _is_candidate(path: Path) -> bool:
    if not path.is_file() or path.is_symlink():
        return False
    name = path.name.lower()
    return not (name.startswith(".") or name in IGNORED_NAMES)


def iter_candidates(folder: Path, recursive: bool = False, errors: list[str] | None = None) -> Iterator[Path]:
    """Files that may be organised. Recursive mode skips hidden folders, symlinked folders and the category
    folders directly inside ``folder`` (those files are already organised)."""
    if not recursive:
        yield from (p for p in folder.iterdir() if _is_candidate(p))
        return
    organised = {folder / category for category in CATEGORIES}
    stack = [folder]
    while stack:
        current = stack.pop()
        try:
            children = list(current.iterdir())
        except OSError as exc:
            if errors is not None:
                errors.append(f"{current}: {exc}")
            continue
        for child in children:
            try:
                if child.is_symlink():
                    continue
                if child.is_dir():
                    if not child.name.startswith(".") and child not in organised:
                        stack.append(child)
                elif _is_candidate(child):
                    yield child
            except OSError:
                continue


def scan(folder_path: str | Path, recursive: bool = False) -> dict[str, int]:
    """Count the files per category without touching anything."""
    folder = Path(folder_path)
    stats = empty_stats()
    if not folder.is_dir():
        raise NotADirectoryError(f"Not a folder: {folder}")
    for item in iter_candidates(folder, recursive):
        stats[classify(item)] += 1
        stats["Total"] += 1
    return stats


def unique_destination(destination: Path, reserved: Iterable[Path] = ()) -> Path:
    """Return a free path, appending ' (1)', ' (2)'... when the name is taken."""
    reserved = set(reserved)
    if not destination.exists() and destination not in reserved:
        return destination
    counter = 1
    while True:
        candidate = destination.with_name(f"{destination.stem} ({counter}){destination.suffix}")
        if not candidate.exists() and candidate not in reserved:
            return candidate
        counter += 1


@dataclass
class PlannedMove:
    source: Path
    destination: Path
    category: str
    rule: str = ""          # name of the custom rule that matched ("" = normal category)


def plan_moves(
    folder_path: str | Path,
    enabled: Iterable[str] | None = None,
    rules: list[Rule] | None = None,
    rename_pattern: str = "",
    recursive: bool = False,
    include: Callable[[Path], bool] | None = None,
    errors: list[str] | None = None,
) -> list[PlannedMove]:
    """Exactly what ``organize`` would do, without touching anything. Names that clash get ' (1)' suffixes."""
    folder = Path(folder_path)
    if not folder.is_dir():
        raise NotADirectoryError(f"Not a folder: {folder}")
    allowed = set(CATEGORIES if enabled is None else enabled)
    rules = rules or []
    files = sorted((p for p in iter_candidates(folder, recursive, errors) if include is None or include(p)),
                   key=lambda p: str(p).lower())
    planned: list[PlannedMove] = []
    reserved: set[Path] = set()
    for file in files:
        rule = first_match(rules, file)
        if rule:
            dest_folder = rule.target_folder(folder)
            category = rule.category if rule.category in CATEGORIES else "Others"
        elif classify(file) in allowed:
            dest_folder, category = folder / classify(file), classify(file)
        else:
            continue
        if file.parent == dest_folder:  # already where it belongs
            continue
        name = renamer.apply_pattern(rename_pattern, file, len(planned) + 1) if rename_pattern else file.name
        target = unique_destination(dest_folder / (renamer.sanitize(name) or file.name), reserved)
        reserved.add(target)
        planned.append(PlannedMove(file, target, category, rule.name if rule else ""))
    return planned


def organize(
    folder_path: str | Path,
    enabled: Iterable[str] | None = None,
    dry_run: bool = False,
    progress: ProgressCallback | None = None,
    rules: list[Rule] | None = None,
    rename_pattern: str = "",
    cancelled: Callable[[], bool] | None = None,
    include: Callable[[Path], bool] | None = None,
    recursive: bool = False,
) -> OrganizeResult:
    """Sort the top-level files of ``folder_path`` into sub-folders.

    * ``enabled`` limits which categories are touched (default: all).
    * ``dry_run`` only reports what would happen.
    * Existing files are never overwritten; clashes get a numeric suffix.
    * One unreadable/missing file never stops the run; it is reported in ``errors``.
    * ``rules`` (custom, first match wins) are checked before the extension categories.
    * ``rename_pattern`` (see ``renamer``) renames files as they are moved.
    * Every real move is journaled, so a crashed run can be recovered (see ``journal``).
    * ``cancelled()`` returning True stops cleanly; moves done so far stay in ``result.moves`` for undo.
    * ``recursive`` also organises files in sub-folders (they are moved to category folders under ``folder``).
    * ``include(path)`` limits the run to files for which it returns True (used by watch mode).
    * Protected folders (drive roots, system folders, your home folder) are refused.
    """
    folder = Path(folder_path)
    if not folder.is_dir():
        raise NotADirectoryError(f"Not a folder: {folder}")
    folder = safe_ops.validate_folder(folder)

    result = OrganizeResult(dry_run=dry_run)
    plan = plan_moves(folder, enabled, rules, rename_pattern, recursive, include, result.errors)
    total = len(plan)
    journal = None if dry_run else Journal(folder)

    try:
        for index, move in enumerate(plan, start=1):
            if cancelled and cancelled():
                result.cancelled = True
                break
            file, target = move.source, move.destination
            try:
                safe_ops.validate_destination(target.parent)
                if not dry_run:
                    target = safe_ops.safe_move(file, target)
                    journal.record(file, target, move.category)
                result.moves.append((str(file), str(target)))
                result.stats[move.category] += 1
                result.stats["Total"] += 1
            except safe_ops.FileOpError as exc:
                result.errors.append(f"{file.name}: {exc}")
            if progress:
                progress(index, total, file.name)
    except BaseException:  # crash / Ctrl+C: keep the journal so the run can be recovered
        if journal:
            journal.abandon()
        raise

    if journal:
        journal.close()  # reached only if nothing crashed; a crash leaves the journal for recovery
    return result


def undo_detailed(moves: Iterable[tuple[str, str]]) -> tuple[int, list[tuple[str, str]]]:
    """Move files back (newest first). Returns ``(restored, moves_that_could_not_be_undone)``."""
    restored = 0
    failed: list[tuple[str, str]] = []
    touched_dirs: set[Path] = set()
    for source, destination in reversed(list(moves)):
        src, dst = Path(source), Path(destination)
        if not dst.exists():
            failed.append((source, destination))
            continue
        try:
            safe_ops.safe_move(dst, src)  # never overwrites: a taken name gets ' (1)'
            touched_dirs.add(dst.parent)
            restored += 1
        except safe_ops.FileOpError:
            failed.append((source, destination))
    for directory in touched_dirs:  # tidy up folders we emptied (rmdir only removes EMPTY folders)
        try:
            directory.rmdir()
        except OSError:
            pass
    failed.reverse()
    return restored, failed


def undo(moves: Iterable[tuple[str, str]]) -> tuple[int, int]:
    """Move files back to where they came from. Returns ``(restored, skipped)``."""
    restored, failed = undo_detailed(moves)
    return restored, len(failed)
