# Changelog

## Unreleased
- UI polish after testing on a real display: compact scrollable dashboard (the bottom row was clipped), themed dropdowns, wrapped help text, removed phantom empty gaps, plural fix, updated About page.
- Fixed a crash when opening the Organize page before it had been laid out.
- Organize page: **Show planned moves** window (`organizer.plan_moves`) and **Include subfolders** option; rules now also apply to files whose category is switched off.
- **Tools page**: custom rules editor with saved presets (active rules persist and apply to Organize), bulk rename with preview and undo, and watch mode.
- `utils/watcher.py`: polling watcher that waits for files to stop changing and ignores partial downloads.
- Dashboard shows the latest scan size and potential duplicate savings; History tags rename/watch runs.
- README rewritten.
- **Duplicates page**: scan a folder in the background, pick which copy to keep, move extras to a restorable quarantine (restore last / empty with explicit confirmation).
- **Storage page**: usage by category, largest files, file search (name, type, size, date) and file details.
- Interrupted-run recovery prompt at start-up; History can undo any past run.
- `utils/storage.py`, `ui/tasks.py` (background worker helper).
- `utils/safe_ops.py`: path validation, no-overwrite moves, quarantine/restore, confirmed-only purge, operation log.
- `utils/duplicates.py`: chunked SHA-256 duplicate detection (size → partial hash → full hash).
- `utils/rules.py`: custom organisation rules (first match wins) and saved presets.
- `utils/renamer.py`: bulk rename with pattern tokens, preview, collision checks and undo.
- `utils/journal.py`: every move is journaled; interrupted runs can be undone or kept (`history_manager.recover_interrupted`).
- Undo any past run (`history_manager.undo_entry`), with partial-undo retry. `organize()` refuses protected folders, supports cancel, and uses `safe_move`.
- `organizer.organize()` accepts `rules` and `rename_pattern`. These are not yet in the UI.

## 2.0.0

### New
- Complete UI redesign: modern palette, dark / light / system themes, five selectable accent colours.
- Animated sidebar with a sliding active indicator and hover transitions.
- Page transitions, count-up statistics, animated distribution chart and staggered history cards.
- **TechWordmark** hero on the dashboard: letters turn into dashed vector outlines on hover, a selection
  frame glides between them, specks blink, letters can be dragged and spring back, clicks kick and ripple.
- **FolderFloat** category picker on the Organize page: a folder releases floating, draggable pills;
  clicking a pill switches that category on or off.
- Animated cursor (ring, comet trail, click ripples) — Windows.
- Animated drop-zone with a marching-ants border; toast notifications.
- Preview-only (dry run) mode, one-click **Undo last run**, history export to CSV.
- Background worker thread with live progress — the window no longer freezes on large folders.
- Settings now persist (`settings.json`) and actually take effect.
- App icon, `requirements.txt`, unit tests and a headless UI smoke test.

### Fixed
- `organize()` was defined twice and printed debug output; the stray debug code is gone.
- Existing files are never overwritten any more (name clashes get ` (1)`, ` (2)`…).
- History used a path relative to the working directory and broke when launched from elsewhere; it now lives in a
  per-user data folder. Old `history/history.txt` is imported automatically on first run.
- One unreadable file no longer aborts the whole run.
- Hidden files and `desktop.ini` / `Thumbs.db` are skipped.
- README referenced `main.py` and a missing `requirements.txt`; the PyInstaller spec referenced a missing icon.
- Removed the unused `pandas` dependency from the docs.

### Changed
- History is stored as JSON (`history.json`) and includes the data needed for undo.

## 1.0.0
- Initial release.
