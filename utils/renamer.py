"""Bulk renaming with a pattern, preview first, never overwriting.

Pattern tokens:  {name} original name without extension   {ext} extension without the dot
                 {n} counter (use {n:03} for zero padding)  {date} modified date (or {date:%Y%m%d})
                 {parent} name of the containing folder
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

_TOKEN = re.compile(r"\{(name|ext|n|date|parent)(?::([^{}]*))?\}")
_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


@dataclass
class RenamePlan:
    source: Path
    target: Path
    error: str = ""          # empty = OK to run

    @property
    def changed(self) -> bool:
        return self.source != self.target


@dataclass
class RenameResult:
    done: list[tuple[str, str]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def sanitize(name: str) -> str:
    """Remove characters that are illegal in file names."""
    return _ILLEGAL.sub("_", name).strip().rstrip(".")


def apply_pattern(pattern: str, path: str | Path, index: int = 1) -> str:
    """Build the new file name (extension included) for one file."""
    p = Path(path)

    def repl(match: re.Match) -> str:
        token, spec = match.group(1), match.group(2)
        if token == "name":
            return p.stem
        if token == "ext":
            return p.suffix.lstrip(".")
        if token == "parent":
            return p.parent.name
        if token == "n":
            try:
                return format(index, spec or "")
            except ValueError:
                return str(index)
        try:
            stamp = datetime.fromtimestamp(p.stat().st_mtime)
        except OSError:
            stamp = datetime.now()
        try:
            return stamp.strftime(spec or "%Y-%m-%d")
        except ValueError:
            return stamp.strftime("%Y-%m-%d")

    new = _TOKEN.sub(repl, pattern)
    return new if Path(new).suffix or not p.suffix or "{ext}" in pattern else new + p.suffix


def plan_rename(
    paths: list[str | Path],
    pattern: str = "{name}.{ext}",
    start: int = 1,
    find: str = "",
    replace: str = "",
    case: str = "",            # "", "lower", "upper", "title"
) -> list[RenamePlan]:
    """Preview only. Flags empty/illegal names, clashes with existing files, and clashes inside the batch."""
    plans: list[RenamePlan] = []
    seen: dict[Path, Path] = {}
    batch_sources = {Path(p) for p in paths}
    for offset, raw in enumerate(paths):
        src = Path(raw)
        new = apply_pattern(pattern, src, start + offset)
        if find:
            new = new.replace(find, replace)
        stem, suffix = Path(new).stem, Path(new).suffix
        if case == "lower":
            stem = stem.lower()
        elif case == "upper":
            stem = stem.upper()
        elif case == "title":
            stem = stem.title()
        new = sanitize(stem + suffix)
        target = src.with_name(new) if new else src
        error = ""
        if not pattern.strip():
            error = "Pattern is empty."
        elif not src.is_file():
            error = "Source file is missing."
        elif not new or not Path(new).stem:
            error = "New name would be empty."
        elif Path(new).stem.upper() in _RESERVED:
            error = "Reserved system name."
        elif len(new) > 255:
            error = "Name too long."
        elif target != src and target.exists() and target not in batch_sources:
            error = "A file with that name already exists."
        elif target in seen and seen[target] != src:
            error = f"Same new name as {seen[target].name}."
        if not error:
            seen[target] = src
        plans.append(RenamePlan(src, target, error))
    return plans


def execute_rename(plans: list[RenamePlan]) -> RenameResult:
    """Run a previewed plan. Skips flagged items; a target that appeared since the preview is not overwritten."""
    result = RenameResult()
    for plan in plans:
        if plan.error:
            result.errors.append(f"{plan.source.name}: {plan.error}")
            continue
        if not plan.changed:
            continue
        try:
            if plan.target.exists():
                raise FileExistsError("target already exists")
            os.rename(plan.source, plan.target)
            result.done.append((str(plan.source), str(plan.target)))
        except PermissionError:
            result.errors.append(f"{plan.source.name}: permission denied")
        except OSError as exc:
            result.errors.append(f"{plan.source.name}: {exc}")
    return result


def undo_rename(done: list[tuple[str, str]]) -> tuple[int, int]:
    """Reverse a rename. Returns ``(restored, skipped)``; never overwrites."""
    restored = skipped = 0
    for old, new in reversed(done):
        try:
            if Path(new).exists() and not Path(old).exists():
                os.rename(new, old)
                restored += 1
            else:
                skipped += 1
        except OSError:
            skipped += 1
    return restored, skipped
