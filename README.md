# SmartFileOrganizerPro 📁

![Version](https://img.shields.io/badge/version-2.0.0-6366f1)
![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python)
![CustomTkinter](https://img.shields.io/badge/GUI-CustomTkinter-green)
![Pillow](https://img.shields.io/badge/Graphics-Pillow-yellow)
![PyInstaller](https://img.shields.io/badge/Packaging-PyInstaller-orange)
![License](https://img.shields.io/badge/License-MIT-green)

A **Python desktop app that sorts messy folders into tidy, categorized folders** — safely, with a live preview,
one-click undo, and an interface full of motion.

---

# 🖥️ Application Preview

> Screenshots are of v2.0 running on demo data.

<table>
  <tr>
    <td align="center">
      <img src="Images/SmartFileOrganizerPro%20(Dashboard).png" width="400">
      <br>
      <b>Dashboard</b>
    </td>
    <td align="center">
      <img src="Images/SmartFileOrganizerPro%20(Organize).png" width="400">
      <br>
      <b>Organize Files</b>
    </td>
  </tr>

  <tr>
    <td align="center">
      <img src="Images/SmartFileOrganizerPro%20(Duplicates).png" width="400">
      <br>
      <b>Duplicate Finder</b>
    </td>
    <td align="center">
      <img src="Images/SmartFileOrganizerPro%20(Storage).png" width="400">
      <br>
      <b>Storage &amp; Search</b>
    </td>
  </tr>

  <tr>
    <td align="center">
      <img src="Images/SmartFileOrganizerPro%20(Tools).png" width="400">
      <br>
      <b>Rules, Rename &amp; Watch</b>
    </td>
    <td align="center">
      <img src="Images/SmartFileOrganizerPro%20(History).png" width="400">
      <br>
      <b>History Tracking</b>
    </td>
  </tr>

  <tr>
    <td align="center">
      <img src="Images/SmartFileOrganizerPro%20(Settings).png" width="400">
      <br>
      <b>Application Settings</b>
    </td>
    <td align="center">
      <img src="Images/SmartFileOrganizerPro%20(About).png" width="400">
      <br>
      <b>About Section</b>
    </td>
  </tr>

</table>

---

# 📌 Overview

SmartFileOrganizerPro is a desktop app for taming messy folders. It sorts files into categories (or into folders
defined by your own rules), finds duplicate files by content, shows where your disk space goes, renames files in
bulk, and can watch a folder and tidy new files as they arrive.

**Safety comes first.** Nothing is overwritten, nothing is deleted without an explicit confirmation, every move is
logged and undoable, and a run that gets interrupted can be recovered the next time the app starts.

---

# ✨ Features

### Organizing
- Extension-based classification into Images, Documents, Videos, Music, Archives and Others.
- **Custom rules** (Tools page): match by file type, name text, regex or size and send files to any folder.
  First matching rule wins; everything else uses the normal categories. Rule sets can be saved as **presets**.
- **Show planned moves**: a table of every file and where it would go (and which rule matched) before anything moves.
- **Include subfolders** switch: also organizes nested files; files already inside the category folders are left alone, and hidden or symlinked folders are skipped.
- **Preview only** mode (dry run), a naming pattern option in the engine (`rename_pattern`), and a confirmation before real moves.
- Background worker with live progress, so the window stays responsive.

### Duplicate finder
- Compares **file content** (size → quick hash → full SHA-256, read in chunks), never just names.
- Shows each group with sizes and wasted space; you choose which copy to keep.
- Extras go to a **quarantine** you can restore from. Permanent deletion exists only behind a separate, explicit confirmation.

### Storage & search
- Usage and file count per category, the 10 largest files, and per-file details.
- Search by name, type, size range and modified date.

### Bulk rename
- Pattern tokens: `{name}` `{ext}` `{n}` / `{n:03}` `{date}` / `{date:%Y%m%d}` `{parent}`, plus find/replace and case change.
- Preview first. Name clashes, illegal characters and reserved names are flagged and skipped. One-click undo.

### Watch mode
- Polls a folder every 10 seconds and organizes new files only after they stop changing. Partial downloads
  (`.part`, `.crdownload`, …) are ignored. Runs are saved to History and can be undone. Works only while the app is open.

### Safety & recovery
- Never overwrites: clashes become `name (1).ext`.
- Refuses protected folders (drive roots, system folders, your home folder).
- Every move is **journaled** as it happens; after a crash or power loss the app offers to undo or keep the partial run.
- Any past run can be undone from History; moves that cannot be restored stay available for a retry.
- Permission errors, missing files and unreadable folders are reported per file and never stop a run.
- Operations are logged with timestamps (see *Where data is stored*).

### Dashboard & interface
- Per-category cards that fit a 760px window (and scroll on smaller ones), lifetime totals, plus the latest scan size and potential duplicate savings.
- Dark / Light / System themes, five accent colors, animations and cursor effects you can switch off.

---

# 🛠️ Technology Stack

| Area | Tech |
| --- | --- |
| Language | Python 3.10+ |
| GUI | CustomTkinter (Tkinter) |
| Graphics | Pillow |
| Packaging | PyInstaller |
| Tests | `unittest` (standard library) |

No paid APIs, no network access, no extra dependencies beyond `customtkinter` and `Pillow`.

---

# 🚀 Installation

```bash
git clone https://github.com/rheillunio2-byte/SmartFileOrganizerPro.git
cd SmartFileOrganizerPro
pip install -r requirements.txt
python app.py
```

Tkinter ships with the official Python installers for Windows and macOS. On Debian/Ubuntu install it with
`sudo apt install python3-tk`.

### Build an executable (Windows)

```bash
pip install pyinstaller
pyinstaller "Smart File Organizer Pro.spec"
```

The executable appears in `dist/`.

---

# 📖 How to Use

| Page | What to do |
| --- | --- |
| **Organize** | Pick a folder, toggle categories, optionally switch on *Include subfolders*, press **Show planned moves** to review, then **Organize Files**. *Preview only* tests without moving. **Undo last run** reverses it. |
| **Duplicates** | Choose a folder → **Scan** → pick the copy to keep in each group → **Move extras to quarantine**. Use **Restore last** to undo. |
| **Storage** | Choose a folder → **Analyze**. Use the search box for name/type/size/date filters; **Details** shows file metadata. |
| **Tools → Rules** | Add rules (type, name text, regex, size → destination folder). Save sets as presets. Active rules apply on the Organize page and in watch mode. |
| **Tools → Rename** | Choose a folder, write a pattern, press **Preview**, then **Rename**. **Undo last rename** reverses it. |
| **Tools → Watch** | Choose a folder and switch watching on. New, finished files are organized automatically while the app is open. |
| **History** | Search past runs, export CSV, undo any run that is still undoable. |

Shortcuts: `Ctrl+1` … `Ctrl+8` switch pages.

---

# 🛡️ Safety and Recovery

- **No silent deletion.** The only permanent delete is *Empty quarantine…*, behind its own warning.
- **No overwriting.** Moves, renames, restores and undos all pick a free name instead.
- **Interrupted runs.** Each move is written to a journal right after it happens. On the next start the app offers to
  move the files back or keep them (they then appear in History and can still be undone).
- **Undo limits.** Undo cannot restore a file you have since deleted or moved. Those moves stay in the history entry.
- **Where data is stored** (per user): `history.json`, `settings.json`, `presets.json`, `operations.log`, `quarantine/`
  and `journal/` live in `%APPDATA%\SmartFileOrganizerPro` (Windows), `~/Library/Application Support/SmartFileOrganizerPro`
  (macOS) or `~/.local/share/SmartFileOrganizerPro` (Linux). Set `SFOP_DATA_DIR` to change it.

---

# 📂 Project Structure

```
app.py                  entry point
config.py               paths, version, data folder
ui/                     CustomTkinter pages (dashboard, organize, duplicates, storage, tools, history, settings, about)
  tasks.py              runs slow work on a background thread
utils/
  organizer.py          scan / plan / move / undo
  safe_ops.py           path validation, no-overwrite moves, quarantine, operation log
  journal.py            write-ahead journal for crash recovery
  duplicates.py         chunked hashing duplicate finder
  rules.py  renamer.py  custom rules + presets, bulk rename
  storage.py            storage analysis, search, file details
  watcher.py            polling watch mode
  history_manager.py    history, per-run undo, interrupted-run recovery
tests/                  unit tests + headless UI smoke test
```

---

# ✅ Tests

```bash
python -m unittest discover -s tests -p "test_*.py"   # logic tests (100)
python -m tests.smoke_ui                              # headless UI smoke test (uses stand-in widgets)
```

All tests use temporary folders and a temporary data folder; they never touch your real files or history.
The logic tests cover classification, duplicates, rules, renaming, path and overwrite safety, quarantine,
undo and recovery, permission and missing-file errors, watch mode, and 1,500–2,000 file folders.
The smoke test exercises the pages with stand-in widgets, so it checks behavior, **not how the windows look**.

---

# ⚠️ Known Limitations

- Organizing handles the top level unless *Include subfolders* is on. Bulk rename and watch mode are always top-level only.
- Undoing a subfolder run puts files back, but does not recreate or remove folders you had.
- The planned-moves window shows the first 300 moves (all of them are still performed).
- Quarantine can restore the newest batch or be emptied; there is no per-batch picker yet.
- Watch mode runs only while the app is open and polls instead of using OS file events.
- The History entry for a watch run is saved by the UI right after the move; closing the app in that instant loses the undo record.
- Image/video previews are not implemented. Scheduled (timed) organization is not implemented.
- Tested mainly on Linux (including real-window screenshots under a virtual display); Windows is the intended primary platform and has had less testing.

# 🔮 Roadmap

- Recursive rename and watch
- Per-batch quarantine browser
- File previews for images
- Folder-event based watching and optional scheduling

---

# 👨‍💻 Developer

**Rheil Evans T. Lunio**  
Computer Science Student  
University of Science and Technology of Southern Philippines (USTP)

---

# 🤝 Contributing

Contributions, suggestions, and improvements are welcome!

Please read the [CONTRIBUTING.md](https://github.com/rheillunio2-byte/SmartFileOrganizerPro/blob/main/docs/CONTRIBUTING.md) guide before submitting changes. Release notes are in the [CHANGELOG](CHANGELOG.md).

---

# 📄 License

This project is licensed under the [MIT License](https://github.com/rheillunio2-byte/SmartFileOrganizerPro/blob/main/LICENSE).
