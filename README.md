# Abside

**The vault for your AI skills.**

AI agents work better with a short list of skills. Abside keeps the ones you use every day within reach and stores the rest by topic, ready when you need them.

- **Organize**: drag skills between your daily list, topics, and the archive, or switch presets.
- **Stay safe**: see every change before it happens. Moves are backed up and can be undone.
- **Edit**: change a skill's text and go back to earlier versions.
- **Understand**: see which skills you use, how they connect, and fly through them in a 3D galaxy.

Runs locally on your PC (`127.0.0.1` only). Only **Check now** and **Install** in Updates connect to the internet.

*Abside (Portuguese for "apse") is the vaulted end of a church. The word shares its root with "apsis", a point in an orbit.*

## Early version and requirements

Abside started as a personal local tool and is published early so you can inspect the code and workflow. It is not yet plug-and-play on a fresh machine.

To run Abside today, your PC needs:

- **Platform**: Windows 11, Python 3.12 or newer (standard library only, no packages to install), and Microsoft Edge or Google Chrome.
- **Folder layout**: a daily skills folder (`~\.agents\skills`), topic folders with Markdown indexes (`~\.agents\skill-vault`), an archive folder (`~\.agents\skill-archive`), Windows directory junctions in your agent skill folders (such as `~\.claude\skills` and `~\.gemini\config\skills`), and agent router files.
- **External helper scripts** (not bundled in this repository yet):
  - `~\.agents\skill-updates\topics.json` and `shared.py`: required at startup to list topics and parse skill descriptions.
  - `~\.agents\skill-toggle\toggle.py`: checked before every **Apply**, **Undo**, or **Fix paths** action (must report `Current setup: vault`).
  - `~\.agents\skill-updates\check.py`, `update.py`, and `file_skill.py` (plus Git on `PATH`): required for the Updates screen, `--practice`, and the test suite. The sandbox patches `update.py` in a temporary copy and expects a `BACKUPS = Path(r"...")` line.
- **Local settings**: copy `settings.json` to `settings.local.json` (git-ignored) and replace `YOUR_BACKUP_FOLDER` and `YOUR_PROJECTS_FOLDER` with your own paths. Abside reads `settings.local.json` first and falls back to `settings.json`.

## Start the app

Open a terminal in this folder and launch Abside with Python:

```powershell
python app.pyw
```

To try changes on an isolated practice copy instead of your live folders, run:

```powershell
python app.pyw --practice
```

Add `--new` to rebuild the practice copy from scratch. To create shortcuts for both modes in this folder, right-click `make-shortcuts.ps1` and select **Run with PowerShell**. Closing every Abside window stops the local server automatically.

## Screens

Each view in the left rail focuses on one job:

| Screen | What you do there |
|---|---|
| Board | Move skills between places. Switch between four layouts (List, Cards, Columns, Map), filter by status, batch-select skills, and group bundles into Presets |
| Text | Edit a skill's Markdown files or a topic index. Opens from **Edit the text** |
| Graph | See which skills mention each other |
| Usage | See which skills your agents use, and pick unused ones to archive |
| Treemap | Compare skills by usage count or folder size |
| Galaxy | Fly through your skills in 3D |
| Updates | Review diffs and install new versions, one skill at a time |
| Health | Spot broken links, missing index lines, duplicates, or outdated paths |

Keyboard shortcuts: `/` searches, arrow keys move selection, `Enter` opens a skill, `M` opens the move menu, `X` selects in List and Cards for batch moves, `Esc` closes panels, and `Ctrl+S` saves text.

### Presets

Presets are named bundles of skills stored in `data/presets.json`. Open a preset from the left sidebar (or from **Presets** in Columns and Map):

- **Move missing to Daily**: stages pending moves to bring any vault skills in that preset into Daily (pending Archives stay untouched and locked skills are skipped). Nothing changes on disk until you confirm **Apply** in Review.
- **Return to vault**: stages pending moves to send preset skills back to their last vault topic before activation. Skills that started in Daily stay in Daily.
- **Delete**: removes only the preset list. No skills are moved or deleted. Deleting a preset has no **Undo**.

## What changes your files

Dragging a skill only adds it to your list of **pending changes**. Your files change only when you confirm one of these actions:

| Button | What it changes | How to go back |
|---|---|---|
| **Apply** in Review | Moves skill folders, updates Windows junctions for each configured agent, and updates the index and router lines shown in Review | **Undo** |
| **Apply** with a skill going to Archive | Moves the skill folder into your archive folder and appends a row to `ARCHIVE-LOG.csv`. Nothing is deleted | **Undo**, or restore it from Archive |
| **Save** in Text | Updates only the lines you changed in that file, keeping original line endings and byte order mark (BOM) | **Earlier versions**, beside the text |
| **Install** in Updates | Installs that one skill update and updates its version note | **Go back to an older version** in the skill panel. **Undo** does not undo updates |
| **Fix paths** | Updates old folder paths inside the skill files listed in Review | **Undo** |

Before each change, Abside copies affected skills and text files into your configured backup folder. If the backup drive is unavailable or low on space, Abside stops without changing files.

You can lock sensitive skills in `settings.local.json` under `locked`. Locked skills stay readable and cannot be moved, archived, or updated; their text can be unlocked temporarily inside the editor.

## If something goes wrong

- **"Nothing was changed"**: read the error message, resolve the condition it names, and try again.
- **Power cut or crash mid-change**: reopen Abside. It detects the unfinished journal and offers **Finish** or **Go back**.
- **"Not available" in Usage**: that agent's chat history could not be read. It does not mean zero usage.
- **"3D isn't available" in Galaxy**: use the Graph view to explore the same connections without WebGL.

## Go back by hand

If the app will not open, you can reverse the last change from your backup folder:

- **After saving a text**: open `your_backup_folder\skill-manager-history`, open the skill's folder (or `index\topic_name` for a topic index), and open the subfolder for that file. In `versions.json`, the last entry is the latest save and the entry before it is the previous version. The first 20 characters of its `hash` name the `.md` copy to restore.
- **After installing an update**: open `~\.agents\skill-archive` and find the newest `updated-` folder. Copy the skill folder back over the updated copy.
- **After Apply, Undo, Fix paths, or restoring an older version**:
  1. Close your AI agents (Claude Code, Antigravity, OpenCode).
  2. Open the newest `skill-manager-YYYY-MM-DD-HHMMSS` folder inside your backup folder and open `WHAT-CHANGED.txt`.
  3. Reverse each listed step from the last line up to the first. Skip steps that had not run yet if the app stopped halfway:

     | Step in `WHAT-CHANGED.txt` | How to reverse it |
     |---|---|
     | `Move: A -> B` | Move the folder from `B` back to `A` in File Explorer |
     | `Change text: file (old text: text\...)` | Copy that backed-up file over the changed file |
     | `Create text: file` | Delete that file |
     | `Remove text: file (old text: text\...)` | Copy that backed-up file back to its original path |
     | `Add row: the log` | Delete that row from `ARCHIVE-LOG.csv` |
     | `Remove row: the log` | Add that row back to the end of `ARCHIVE-LOG.csv` |
     | `Remove link: L (points to S)` | Run `mklink /J "L" "S"` in Command Prompt |
     | `Create link: L (points to S)` | Run `rmdir "L"` in Command Prompt (never pass `/s`) |
     | `Create folder` | Delete the folder only if it is empty |
     | `Remove the empty folder` | Create the folder again |

  4. Full copies of every moved skill folder also live inside the `skills` subfolder of that backup.

## Privacy

To count skill usage, Abside reads local chat histories for Claude Code, Antigravity, and OpenCode in read-only mode. It stores only the skill name, date, agent name, and hashed IDs inside `data/usage.json` to prevent double counting. Chat text, project names, and secrets are never saved, logged, or sent over the network.

Files matching secret patterns (such as `.env*`, keys, certificates, MCP configs, and `settings.local.json`) are never opened by the reader, editor, or path fixer. Skill text is treated as untrusted data under a strict Content Security Policy (CSP): scripts never run and external images never load.

## Running the tests

The Python test suite runs in isolated temporary sandboxes and changes nothing outside them:

```powershell
python tests/run.py
```

Running the tests requires Git on `PATH` and the external helper scripts in `~\.agents\skill-updates` (`check.py`, `update.py`, `file_skill.py`, `shared.py`, `topics.json`) and `~\.agents\skill-toggle` (`toggle.py`).

## License

MIT. See [LICENSE](LICENSE).

Bundled front-end libraries in `web/vendor/` use MIT (`markdown-it`, `mdurl`, `uc.micro`, `linkify-it`, `punycode.js`, `CodeMirror`, and `Three.js`) and BSD-2-Clause (`entities`, bundled inside `markdown-it.js`). All third-party license files live in `web/vendor/` and are listed with rebuild instructions in `web/vendor/README.md`.
