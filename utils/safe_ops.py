"""Safe file operations: path validation, no-overwrite moves, quarantine (soft delete) and an operation log.

Nothing in this module permanently deletes a file unless ``purge_batch(..., confirmed=True)`` is called.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import uuid
from datetime import datetime
from pathlib import Path

import config

log = logging.getLogger("sfop.ops")


class FileOpError(Exception):
    """A file operation failed in a way the user should be told about."""


class UnsafePathError(FileOpError):
    """The path is a protected location or otherwise not allowed."""


_PROTECTED_POSIX = {"/", "/bin", "/boot", "/dev", "/etc", "/lib", "/proc", "/sbin", "/sys", "/usr", "/var",
                    "/System", "/Library", "/Applications"}


def _protected_dirs() -> set[Path]:
    paths = {Path(p) for p in _PROTECTED_POSIX}
    if sys.platform.startswith("win"):
        for var in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
            if os.environ.get(var):
                paths.add(Path(os.environ[var]))
    paths.add(Path.home())  # organizing the whole home folder at once is almost always a mistake
    return paths


def setup_logging() -> None:
    """Send operation logs (with timestamps) to ``operations.log`` in the data folder."""
    if any(isinstance(h, logging.FileHandler) for h in log.handlers):
        return
    try:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(config.LOG_FILE, encoding="utf-8")
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)


def validate_folder(path: str | Path) -> Path:
    """Resolve ``path`` and make sure it is an existing, non-protected folder."""
    try:
        folder = Path(path).expanduser().resolve()
    except (OSError, RuntimeError) as exc:
        raise UnsafePathError(f"Invalid path: {path} ({exc})") from exc
    if not folder.exists():
        raise FileOpError(f"Folder does not exist: {folder}")
    if not folder.is_dir():
        raise FileOpError(f"Not a folder: {folder}")
    if folder == Path(folder.anchor) or folder in _protected_dirs():
        raise UnsafePathError(f"Refusing to work on a protected folder: {folder}")
    if not os.access(folder, os.R_OK | os.W_OK):
        raise FileOpError(f"No permission to read/write: {folder}")
    return folder


def validate_destination(path: str | Path) -> Path:
    """Check a destination folder (which may not exist yet) is not a protected location."""
    try:
        folder = Path(path).expanduser().resolve()
    except (OSError, RuntimeError) as exc:
        raise UnsafePathError(f"Invalid destination: {path} ({exc})") from exc
    if folder == Path(folder.anchor) or folder in _protected_dirs():
        raise UnsafePathError(f"Refusing to move files into a protected folder: {folder}")
    return folder


def unique_path(destination: Path) -> Path:
    """Free path next to ``destination``; appends ' (1)', ' (2)'... if the name is taken."""
    if not destination.exists():
        return destination
    counter = 1
    while True:
        candidate = destination.with_name(f"{destination.stem} ({counter}){destination.suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def safe_move(source: str | Path, destination: str | Path) -> Path:
    """Move a file without ever overwriting. Returns the path it ended up at."""
    src, dst = Path(source), Path(destination)
    if src.is_symlink() or not src.is_file():
        raise FileOpError(f"Source file is missing or not a regular file: {src}")
    target = unique_path(dst)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(target))
    except PermissionError as exc:
        log.error("MOVE FAILED (permission) %s -> %s", src, target)
        raise FileOpError(f"Permission denied: {src.name}") from exc
    except OSError as exc:
        log.error("MOVE FAILED %s -> %s: %s", src, target, exc)
        raise FileOpError(f"{src.name}: {exc}") from exc
    log.info("MOVE %s -> %s", src, target)
    return target


# ---------------------------------------------------------------- quarantine (reversible "delete")
def _manifest(batch_dir: Path) -> Path:
    return batch_dir / "manifest.json"


def quarantine(paths: list[str | Path], reason: str = "") -> dict:
    """Move files into a timestamped quarantine batch. They can be restored later.

    Returns ``{"id", "created", "items": [{"original", "stored"}], "errors": [...]}``.
    """
    batch_id = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
    batch_dir = config.QUARANTINE_DIR / batch_id
    batch = {"id": batch_id, "created": datetime.now().isoformat(timespec="seconds"),
             "reason": reason, "items": [], "errors": []}
    for index, raw in enumerate(paths):
        src = Path(raw)
        try:
            stored = safe_move(src, batch_dir / f"{index:04d}_{src.name}")
            batch["items"].append({"original": str(src), "stored": str(stored)})
        except FileOpError as exc:
            batch["errors"].append(str(exc))
    if batch["items"]:
        _manifest(batch_dir).write_text(json.dumps(batch, indent=1), encoding="utf-8")
    log.info("QUARANTINE batch=%s files=%d errors=%d", batch_id, len(batch["items"]), len(batch["errors"]))
    return batch


def list_batches() -> list[dict]:
    """Quarantine batches, newest first."""
    batches = []
    if config.QUARANTINE_DIR.is_dir():
        for folder in config.QUARANTINE_DIR.iterdir():
            try:
                batches.append(json.loads(_manifest(folder).read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
    return sorted(batches, key=lambda b: b["id"], reverse=True)


def restore_batch(batch_id: str) -> tuple[int, int]:
    """Put a batch back where it came from (never overwrites). Returns ``(restored, skipped)``."""
    batch_dir = config.QUARANTINE_DIR / batch_id
    try:
        batch = json.loads(_manifest(batch_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FileOpError(f"Quarantine batch not found: {batch_id}") from exc
    restored = skipped = 0
    remaining = []
    for item in batch["items"]:
        try:
            safe_move(item["stored"], item["original"])
            restored += 1
        except FileOpError:
            skipped += 1
            remaining.append(item)
    if remaining:
        batch["items"] = remaining
        _manifest(batch_dir).write_text(json.dumps(batch, indent=1), encoding="utf-8")
    else:
        shutil.rmtree(batch_dir, ignore_errors=True)  # only empties our own, already-restored batch folder
    log.info("RESTORE batch=%s restored=%d skipped=%d", batch_id, restored, skipped)
    return restored, skipped


def purge_batch(batch_id: str, confirmed: bool = False) -> int:
    """PERMANENTLY delete a quarantine batch. Refuses unless ``confirmed=True``."""
    if confirmed is not True:
        raise FileOpError("Permanent deletion requires explicit confirmation.")
    batch_dir = config.QUARANTINE_DIR / batch_id
    if batch_dir.parent != config.QUARANTINE_DIR or not batch_dir.is_dir():
        raise FileOpError(f"Quarantine batch not found: {batch_id}")
    count = sum(1 for f in batch_dir.iterdir() if f.name != "manifest.json")
    shutil.rmtree(batch_dir)
    log.warning("PURGE batch=%s files=%d", batch_id, count)
    return count
