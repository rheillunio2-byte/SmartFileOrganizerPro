"""Write-ahead journal so an interrupted run (crash, power cut, Ctrl+C) can be recovered.

Each move is appended to a ``.jsonl`` file *right after* it happens. A normal run deletes its journal when
it finishes. If the app finds a journal on start-up, that run was interrupted and the user can undo it
or keep it (it is then added to the history so it can still be undone later).
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime
from pathlib import Path

import config


class Journal:
    def __init__(self, folder: str | Path):
        self.id = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        self.path = config.JOURNAL_DIR / f"{self.id}.jsonl"
        config.JOURNAL_DIR.mkdir(parents=True, exist_ok=True)
        self._fh = open(self.path, "a", encoding="utf-8")
        self._write({"type": "start", "folder": str(folder), "time": datetime.now().isoformat(timespec="seconds")})

    def _write(self, record: dict) -> None:
        self._fh.write(json.dumps(record) + "\n")
        self._fh.flush()
        os.fsync(self._fh.fileno())

    def record(self, source: str | Path, destination: str | Path, category: str) -> None:
        self._write({"type": "move", "src": str(source), "dst": str(destination), "cat": category})

    def abandon(self) -> None:
        """Run was interrupted: close the file but KEEP it so the run can be recovered."""
        try:
            self._fh.close()
        except OSError:
            pass

    def close(self) -> None:
        """Run finished normally: the journal is no longer needed."""
        try:
            self._fh.close()
            self.path.unlink(missing_ok=True)
        except OSError:
            pass


def _read(path: Path) -> dict | None:
    folder, time, moves = "", "", []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue  # a half-written last line after a crash
                if rec.get("type") == "start":
                    folder, time = rec.get("folder", ""), rec.get("time", "")
                elif rec.get("type") == "move" and rec.get("src") and rec.get("dst"):
                    moves.append((rec["src"], rec["dst"], rec.get("cat", "Others")))
    except OSError:
        return None
    return {"id": path.stem, "folder": folder, "time": time, "moves": moves}


def pending() -> list[dict]:
    """Interrupted runs that moved at least one file. Empty journals are cleaned up."""
    found = []
    if config.JOURNAL_DIR.is_dir():
        for path in sorted(config.JOURNAL_DIR.glob("*.jsonl")):
            info = _read(path)
            if info is None:
                continue
            if info["moves"]:
                found.append(info)
            else:
                path.unlink(missing_ok=True)
    return found


def discard(journal_id: str) -> None:
    (config.JOURNAL_DIR / f"{journal_id}.jsonl").unlink(missing_ok=True)
