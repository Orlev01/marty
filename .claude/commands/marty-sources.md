---
description: See and manage what a workspace or project draws context from — connected apps and folders anywhere on this machine
---

Sources are everything outside the Marty folder that a workspace or project draws context from:
- **Connected apps** (Slack, Notion, Google Docs, GitHub, trackers), pulled by `/marty-reconcile`.
- **Local folders** anywhere on this machine (a code repo, a data dump, a research folder), which Marty reads on demand when the conversation turns to them.

Run `/marty-sources [list | add | remove | check | peek]`. Plain words work too: `/marty-sources add ~/Data/acme-research to website-refresh`.

## list (the default)

Run `python3 tools/sources.py list` and show it grouped by workspace and project. Each folder shows its status (missing, file count, newest change), what it holds, and when to use it.

## add a folder

From [client]'s words, work out the **path** and the **target**:
- The project the folder serves. If it's unclear, use the project being discussed.
- The workspace (`ws/`) for a folder shared across projects.

Then propose these in one message, for [client] to confirm or correct:
- **what**: what's in it. If [client] didn't say, take a quick look first (`python3 tools/sources.py peek <path>`), then propose a one-line description.
- **use-when**: the topics or words that should send Marty there. Propose them from the description and the project's knowledge map.
- **watch** (project folders only; `/marty-reconcile` runs per project, so a workspace folder is always read on demand): "Should `/marty-reconcile` tell you when files in it change?" The default is no. Say yes for folders that keep moving, like a repo or an exports folder. On yes, also propose **look-for**: what matters when it changes.

Confirm, then run:
```
python3 tools/sources.py add --to <target> --path <path> --name "<short name>" --what "<what>" --use-when "<topics>" [--watch --look-for "<what matters>"]
```
If the tool prints the access hint, Claude Code will ask each time it reads outside the Marty folder. Show [client] the JSON and offer to add the folder to `permissions.additionalDirectories` in `.claude/settings.local.json`. Apply it only on an explicit yes, and merge it into the file without replacing other settings. Otherwise, mention `/add-dir <path>` for a single session.

If a workstream's material lives in that folder, offer to point its `knowledge-map.md` row at it (**Read first** / **Also check**).

To change a registered folder's `what`, `use-when`, or watch setting, `remove` it and `add` it again.

## remove

Run `python3 tools/sources.py remove <name>`. This unregisters the folder; the folder itself is untouched.

## check

Run `python3 tools/sources.py access` and report:
- folders that are missing: fix the path or remove them
- folders Claude Code can't read yet: offer the setting, as above

## peek

Run `python3 tools/sources.py peek <name>`: the README, layout, file types, and newest files. Then read whatever [client] asks about.

## Connected apps

To add a Slack channel, Notion page, Google Doc, repo, or tracker, add a line to the matching section of the project's `sources/registry.md` with `type`, `id`, `name`, `lookback`, and `look-for`, and delete that section's `{placeholder}` example line. `/marty-reconcile` pulls it. Workspace-wide ones (DMs, the calendar) go in the workspace's `sources.md`.

## What this does NOT do

- Copy files into Marty (that's `evidence/`), or index a folder's contents.
- Change Claude Code settings without an explicit yes.
- Read beyond the quick look unless the conversation needs it.
