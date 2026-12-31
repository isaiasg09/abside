<div align="center">

<img src="web/logo.svg" alt="Abside logo" width="88" height="88" />

<h1>Abside</h1>

<p><strong>The vault for your AI skills.</strong></p>

<p>
  Organize, edit, and update local skills for Claude Code, Antigravity, and OpenCode.<br />
  Every file move is reviewed, backed up, and reversible.
</p>

<p>
  <img src="https://img.shields.io/badge/Windows-11-12294b?style=flat-square" alt="Windows 11" />
  <img src="https://img.shields.io/badge/Python-3.12%2B-24508f?style=flat-square" alt="Python 3.12 or newer" />
  <img src="https://img.shields.io/badge/Python_dependencies-0-2f363d?style=flat-square" alt="Zero Python dependencies" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-9a1f3d?style=flat-square" alt="MIT license" /></a>
</p>

<p>
  <a href="#what-abside-does">Overview</a> &middot;
  <a href="#how-moves-stay-safe">Safety</a> &middot;
  <a href="#screens-presets-and-shortcuts">Screens</a> &middot;
  <a href="#early-version-and-requirements">Requirements</a> &middot;
  <a href="#start-the-app">Start</a> &middot;
  <a href="#privacy">Privacy</a>
</p>

</div>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/assets/hero-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset=".github/assets/hero-light.png" />
    <img src=".github/assets/hero-light.png" alt="Abside board in Cards view showing Daily skills, topic places, presets, a selected skill reader panel, and a pending change ready for review" width="100%" />
  </picture>
</p>

## What Abside does

AI coding agents pick better skills from a short active list than from hundreds of mixed folders. Abside keeps the skills you use every day linked in your daily list and stores the rest in topic vaults on disk.

When you move a skill in Abside, the app updates the skill folder, the Windows directory junctions for each agent, the Markdown topic indexes, and the archive log together. Abside runs locally on `127.0.0.1` only. Only **Check now** and **Install** in Updates connect to the internet.

A four-step **Welcome guide** appears the first time you open Abside. It explains the Daily, topic, and Archive model, and how to add a topic safely. Replay it from **Settings**; its optional **Create a topic** action opens the existing dialog, where the topic remains pending until you review and apply it.

<table>
  <tr>
    <td width="50%" valign="top">
      <img src=".github/assets/screen-review.png" alt="Review modal showing exact folder moves, Windows junction updates, archive log row, and editable Markdown index lines before Apply" width="100%" />
      <br />
      <strong>Review before Apply.</strong> Inspect every folder move, Windows junction change, and Markdown index line before disk writes begin.
    </td>
    <td width="50%" valign="top">
      <img src=".github/assets/screen-editor.png" alt="Live Markdown editor showing SKILL.md with file tree, outline, linked skills graph, and earlier versions" width="100%" />
      <br />
      <strong>Live Markdown editor.</strong> Edit skill files and topic indexes in place, keep original line endings, and restore earlier versions beside the text.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src=".github/assets/screen-graph.png" alt="Living Graph view showing skill clusters by topic and glowing mention links around impeccable" width="100%" />
      <br />
      <strong>Living graph.</strong> Map which skills mention each other across your daily list and topic vaults, then stage moves from the graph.
    </td>
    <td width="50%" valign="top">
      <img src=".github/assets/screen-galaxy.png" alt="3D Galaxy view rendering skill clusters and mention constellations in WebGL" width="100%" />
      <br />
      <strong>3D galaxy.</strong> Fly through topic clusters sized by real agent usage, with automatic rest when idle and fallback to the 2D graph.
    </td>
  </tr>
</table>

## How moves stay safe

Dragging a skill on the board only adds it to your list of pending changes. Nothing changes on disk until you confirm an action in Review. Before any change runs, Abside copies affected skill folders and text files to your configured backup folder, writes a step journal, and checks that the backup drive has space.

```mermaid
flowchart LR
  stage["Stage moves on board"] --> review["Review exact steps and index lines"]
  review --> backup["Copy files to backup and write journal"]
  backup --> apply["Move folders, update links, write indexes"]
  apply --> undo["Undo reverses the full batch"]
  apply -.->|"Error or power cut"| recover["Automatic rollback or recovery on next start"]
```

### What changes your files

| Button | What it changes | How to go back |
|---|---|---|
| **Apply** in Review | Moves skill folders, updates Windows junctions for each configured agent, and updates the index and router lines shown in Review | **Undo** |
| **Apply** with a skill going to Archive | Moves the skill folder into your archive folder and appends a row to `ARCHIVE-LOG.csv`. Nothing is deleted | **Undo**, or restore it from Archive |
| **Save** in Text | Updates only the lines you changed in that file and keeps original line endings and byte order mark | **Earlier versions**, beside the text |
| **Install** in Updates | Installs that one skill update and updates its version note | **Go back to an older version** in the skill panel. **Undo** does not undo updates |
| **Fix paths** | Updates old folder paths inside the skill files listed in Review | **Undo** |

If the backup drive is unavailable or has less than 500 MB free after the backup size, Abside stops without changing files. You can lock sensitive skills in `settings.local.json` under `locked`. Locked skills stay readable and cannot be moved, archived, or updated. You can unlock a locked skill's text temporarily inside the editor.

<details>
<summary><strong>If something goes wrong and how to go back by hand</strong></summary>

### Common messages

- **"Nothing was changed"**: read the error message, fix the condition it names, and try again.
- **Power cut or crash mid-change**: reopen Abside. It detects the unfinished journal and offers **Finish** or **Go back**.
- **"Not available" in Usage**: that agent's chat history could not be read. It does not mean zero usage.
- **"3D isn't available" in Galaxy**: use the Graph view to explore the same connections without WebGL.

### Go back by hand

If Abside will not open, you can reverse the last change from your backup folder:

- **After saving a text**: open `your_backup_folder\skill-manager-history`, open the skill folder or `index\topic_name` for a topic index, and open the subfolder for that file. In `versions.json`, the last entry is the latest save and the entry before it is the previous version. The first 20 characters of its `hash` name the `.md` copy to restore.
- **After installing an update**: open `~\.agents\skill-archive` and find the newest `updated-` folder. Copy the skill folder back over the updated copy.
- **After Apply, Undo, Fix paths, or restoring an older version**:
  1. Close your AI agents: Claude Code, Antigravity, and OpenCode.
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
     | `Create link: L (points to S)` | Run `rmdir "L"` in Command Prompt. Never pass `/s` |
     | `Create folder` | Delete the folder only if it is empty |
     | `Remove the empty folder` | Create the folder again |

  4. Full copies of every moved skill folder also live inside the `skills` subfolder of that backup.

</details>

## Screens, presets, and shortcuts

Each view in the left rail handles one job:

| Screen | What you do there |
|---|---|
| Board | Move skills between places across four layouts: List, Cards, Columns, and Map. Filter by status, batch-select skills, and switch Presets |
| Text | Edit a skill's Markdown files or a topic index. Opens from **Edit the text** |
| Graph | Inspect which skills mention each other |
| Usage | Check which skills your agents use, and pick unused ones to archive |
| Treemap | Compare skills by usage count or folder size |
| Galaxy | Explore topic clusters and links in 3D |
| Updates | Review diffs and install new versions, one skill at a time |
| Health | Spot broken links, missing index lines, duplicates, or outdated paths |

### Presets

Presets are named bundles of skills stored in `data/presets.json`. Open a preset from the left sidebar or from **Presets** in Columns and Map:

- **Move missing to Daily**: stages pending moves to bring vault skills in that preset into Daily. Pending Archives stay untouched and locked skills are skipped. Nothing changes on disk until you confirm **Apply** in Review.
- **Return to vault**: stages pending moves to send preset skills back to their last vault topic before activation. Skills that started in Daily stay in Daily.
- **Delete**: removes only the preset list. No skills are moved or deleted. Deleting a preset has no **Undo**.

### Keyboard shortcuts

| Key | Action |
|---|---|
| `/` | Focus search |
| Arrow keys | Move selection across skills, tiles, or graph nodes |
| `Enter` | Open the selected skill |
| `M` | Open the move menu |
| `X` | Select skills in List and Cards for batch moves |
| `Esc` | Close panels, modals, or active search |
| `Ctrl+S` | Save text in the editor |

## Early version and requirements

Abside started as a personal local tool and is published early so you can inspect the code and workflow. It is not yet plug-and-play on a fresh machine.

To run Abside today, your PC needs:

- **Platform**: Windows 11, Python 3.12 or newer with the standard library only, and Microsoft Edge or Google Chrome.
- **Folder layout**: a daily skills folder at `~\.agents\skills`, topic folders with Markdown indexes at `~\.agents\skill-vault`, an archive folder at `~\.agents\skill-archive`, Windows directory junctions in your agent skill folders such as `~\.claude\skills` and `~\.gemini\config\skills`, and agent router files.
- **External helper scripts**, not bundled in this repository yet:
  - `~\.agents\skill-updates\topics.json` and `shared.py`: required at startup to list topics and parse skill descriptions.
  - `~\.agents\skill-toggle\toggle.py`: checked before every **Apply**, **Undo**, or **Fix paths** action, and must report `Current setup: vault`.
  - `~\.agents\skill-updates\check.py`, `update.py`, and `file_skill.py`, plus Git on `PATH`: required for the Updates screen, `--practice`, and the test suite. The test sandbox patches `update.py` in a temporary copy and expects a `BACKUPS = Path(r"...")` line.
- **Local settings**: copy `settings.json` to `settings.local.json`, which Git ignores, and replace `YOUR_BACKUP_FOLDER` and `YOUR_PROJECTS_FOLDER` with your own paths. Abside reads `settings.local.json` first and falls back to `settings.json`.

## Start the app

Open a terminal in this folder and launch Abside with Python:

```powershell
python app.pyw
```

To try changes on an isolated practice copy instead of your live folders, run:

```powershell
python app.pyw --practice
```

Pass `--new` to rebuild the practice copy from scratch. To create Windows shortcuts for both modes in this folder, right-click `make-shortcuts.ps1` and select **Run with PowerShell**. Closing every Abside window stops the local server automatically.

## Running the tests

The Python test suite runs in isolated temporary sandboxes and changes nothing outside them:

```powershell
python tests/run.py
```

Running the tests requires Git on `PATH`, the scripts `check.py`, `update.py`, `file_skill.py`, `shared.py`, and `topics.json` in `~\.agents\skill-updates`, and `toggle.py` in `~\.agents\skill-toggle`.

## Privacy

To count skill usage, Abside reads local chat histories for Claude Code, Antigravity, and OpenCode in read-only mode. It stores only the skill name, date, agent name, and hashed IDs inside `data/usage.json` to prevent double counting. Chat text, project names, and secrets are never saved, logged, or sent over the network.

Files matching secret patterns such as `.env*`, keys, certificates, MCP configs, and `settings.local.json` are never opened by the reader, editor, or path fixer. Skill text is treated as untrusted data under a strict Content Security Policy that blocks scripts and external images.

## License

MIT. See [LICENSE](LICENSE).

Bundled front-end libraries in `web/vendor/` use MIT for `markdown-it`, `mdurl`, `uc.micro`, `linkify-it`, `punycode.js`, `CodeMirror`, and `Three.js`, and BSD-2-Clause for `entities`, which is bundled inside `markdown-it.js`. Third-party license files live in `web/vendor/` and are listed with rebuild instructions in [web/vendor/README.md](web/vendor/README.md).

---

*Abside is Portuguese for "apse", the vaulted end of a church. The word shares its root with "apsis", a point in an orbit.*
