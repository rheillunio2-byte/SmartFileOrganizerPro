"""Custom organisation rules and saved presets.

A rule says "files that match X go to folder Y". Rules are checked top to bottom and the first match wins;
files that match no rule fall back to the normal extension-based category.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePath

import config
from .file_types import OTHERS


class RuleError(ValueError):
    """A rule is invalid (bad regex, unsafe destination...)."""


@dataclass
class Rule:
    name: str
    destination: str                      # folder name inside the organised folder, or an absolute path
    extensions: list[str] = field(default_factory=list)   # e.g. [".pdf", "docx"]
    name_contains: str = ""               # case-insensitive substring
    name_regex: str = ""                  # regular expression searched in the file name
    min_size: int | None = None           # bytes
    max_size: int | None = None           # bytes
    category: str = OTHERS                # which dashboard category the move is counted under
    enabled: bool = True

    def validate(self) -> None:
        if not self.name.strip():
            raise RuleError("Rule needs a name.")
        dest = self.destination.strip()
        if not dest:
            raise RuleError(f"Rule '{self.name}' needs a destination folder.")
        if not PurePath(dest).is_absolute() and (".." in PurePath(dest).parts or dest.startswith(("/", "\\"))):
            raise RuleError(f"Rule '{self.name}': destination must stay inside the folder (no '..').")
        if self.name_regex:
            try:
                re.compile(self.name_regex)
            except re.error as exc:
                raise RuleError(f"Rule '{self.name}': bad regex ({exc})") from exc
        if self.min_size is not None and self.max_size is not None and self.min_size > self.max_size:
            raise RuleError(f"Rule '{self.name}': min size is larger than max size.")
        if not (self.extensions or self.name_contains or self.name_regex
                or self.min_size is not None or self.max_size is not None):
            raise RuleError(f"Rule '{self.name}' has no conditions, so it would match every file.")

    def matches(self, path: str | Path, size: int | None = None) -> bool:
        """All of the rule's conditions must hold."""
        if not self.enabled:
            return False
        p = Path(path)
        if self.extensions:
            wanted = {e.lower() if e.startswith(".") else "." + e.lower() for e in self.extensions}
            if p.suffix.lower() not in wanted:
                return False
        if self.name_contains and self.name_contains.lower() not in p.name.lower():
            return False
        if self.name_regex and not re.search(self.name_regex, p.name, re.IGNORECASE):
            return False
        if self.min_size is not None or self.max_size is not None:
            if size is None:
                try:
                    size = p.stat().st_size
                except OSError:
                    return False
            if self.min_size is not None and size < self.min_size:
                return False
            if self.max_size is not None and size > self.max_size:
                return False
        return True

    def target_folder(self, base: Path) -> Path:
        dest = Path(self.destination.strip())
        return dest if dest.is_absolute() else base / dest


def first_match(rules: list[Rule], path: str | Path, size: int | None = None) -> Rule | None:
    for rule in rules:
        if rule.matches(path, size):
            return rule
    return None


# ------------------------------------------------------------------ presets (saved rule sets)
def _read_presets() -> dict[str, list[dict]]:
    try:
        data = json.loads(config.PRESETS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_presets(data: dict) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = config.PRESETS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, config.PRESETS_FILE)


def save_preset(name: str, rules: list[Rule]) -> None:
    if not name.strip() or name.strip() == ACTIVE:
        raise RuleError("Preset needs a valid name.")
    for rule in rules:
        rule.validate()
    data = _read_presets()
    data[name.strip()] = [asdict(r) for r in rules]
    _write_presets(data)


def load_preset(name: str) -> list[Rule]:
    """Rules of a preset; entries that no longer validate are skipped rather than crashing."""
    rules = []
    for raw in _read_presets().get(name, []):
        try:
            rule = Rule(**{k: v for k, v in raw.items() if k in Rule.__dataclass_fields__})
            rule.validate()
            rules.append(rule)
        except (TypeError, RuleError):
            continue
    return rules


def list_presets() -> list[str]:
    return sorted(n for n in _read_presets() if n != ACTIVE)


def delete_preset(name: str) -> bool:
    """Removes only the saved preset entry (not any user file)."""
    data = _read_presets()
    if name not in data:
        return False
    del data[name]
    _write_presets(data)
    return True


# ------------------------------------------------------------------ the rule set in use (survives restarts)
ACTIVE = "__active__"


def save_active(rules: list[Rule]) -> None:
    """Remember the rules currently in use. Hidden from the preset list."""
    for rule in rules:
        rule.validate()
    data = _read_presets()
    data[ACTIVE] = [asdict(r) for r in rules]
    _write_presets(data)


def load_active() -> list[Rule]:
    return load_preset(ACTIVE)
