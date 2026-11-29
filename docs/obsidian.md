# Obsidian: see Robotonic as linked notes

The whole repo is the Obsidian vault. Existing Markdown stays where it is; the hub notes in `notes/` link it together with `[[wikilinks]]`. GitHub and other editors still show every file as plain Markdown.

## Open it on Windows (once)
1. Install Obsidian: https://obsidian.md/download (Windows installer).
2. Get the latest repo on the laptop:
   ```
   cd C:\dev\cobot-teaching
   git checkout main
   git pull
   ```
3. Open Obsidian, choose **Open folder as vault**, pick `C:\dev\cobot-teaching`.
4. If asked, click **Trust author and enable plugins** (only Obsidian's own core plugins are used, nothing from the community).
5. Open **Robotonic** (bookmarked, left side). That is the start page.

## Things to try
- **Graph view**: `Ctrl+G`. Orange = hub notes, green = decisions, blue = research, grey = product and hardware, brown = customers and funding.
- **Pivot map**: open `notes/Pivot map.canvas`. Drag cards around; it saves by itself.
- **Backlinks**: right side panel shows which notes point to the open note.
- **Quick switch**: `Ctrl+O`, type a few letters of any note.
- **New note**: `Ctrl+N` goes into `notes/`. Insert the template with `Ctrl+P` then "Templates: Insert template". Link it from a hub with `[[`.

## Phone
Obsidian mobile (iPhone) can open the vault if the folder is synced, for example with Obsidian Sync or the Working Copy git app. Optional, not set up.

## Rules for the vault
- Hub notes live in `notes/`. Reports, decisions and code guides stay in their folders.
- Links to repo files use the full path, e.g. `[[docs/decisions/2026-11-07-follower-first|Follower first]]`, because many folders have a `README.md`.
- Personal window layout (`.obsidian/workspace.json`) is not committed. Shared settings in `.obsidian/` are.
- Nothing from the employer goes in the vault, same as the rest of the repo.
- After a change: commit and push as usual, or ask Claude to update the notes.

## Folders hidden in Obsidian
`.claude/` (agents and skills) and code folders are hidden to keep the graph clean (Settings > Files and links > Excluded files). They are still in the repo.
