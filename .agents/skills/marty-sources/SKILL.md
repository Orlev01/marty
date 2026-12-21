---
name: marty-sources
description: See and manage what a workspace or project draws context from — connected apps, folders anywhere on this machine, and links
---

Sources are everything outside the Marty folder that a workspace or project draws context from:
- **Connected apps** (Slack, Notion, Google Docs, GitHub, trackers), pulled by `/marty-reconcile`.
- **Local folders** anywhere on this machine (a code repo, a data dump, a research folder), which Marty reads on demand when the conversation turns to them.
- **Links** (a claude.ai document or artifact, a Figma file, a page), which Marty opens on demand and never pulls.

Run `/marty-sources [list | add | remove | check | peek | connectors]`. Plain words work too: `/marty-sources add ~/Data/acme-research to website-refresh`.

## list (the default)

Run `python3 tools/sources.py list` and show it grouped by workspace and project. Each folder shows its status (missing, file count, newest change), what it holds, and when to use it. Each link shows its address, what it is, and when to open it.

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
If the tool prints the access hint, your agent may ask each time it reads outside the Marty folder. In Claude Code, show [client] the JSON and offer to add the folder to `permissions.additionalDirectories` in `.claude/settings.local.json`. Apply it only on an explicit yes, and merge it into the file without replacing other settings. Otherwise, mention `/add-dir <path>` for a single session. In another agent, grant the folder the way that agent adds a directory, if it needs it.

If a workstream's material lives in that folder, offer to point its `knowledge-map.md` row at it (**Read first** / **Also check**).

## add a link

From [client]'s words, work out the **url** and the **target**: the project it serves, or `ws/` for one shared across projects. Propose a short **name**, **what** it is, and **use-when** in one message; once [client] confirms, run:
```
python3 tools/sources.py add --to <target> --url '<url>' --name "<short name>" --what "<what>" --use-when "<topics>"
```
A link is never watched or pulled. When the conversation reaches its topics, Marty opens it with a tool that can read it, and says so when none can. A doc that keeps changing and matters every week is a connected app instead (`/marty-reconcile` pulls it); a reference opened when its topic comes up is a link.

## change a folder or link

Run `python3 tools/sources.py set <name> --what "…" --use-when "…"` (or `--name "…"`). A folder also takes `--watch` / `--no-watch` and `--look-for`.

## remove

Run `python3 tools/sources.py remove <name>` (a link can also be named by its address). This unregisters the folder or link; the folder itself is untouched.

## check

Run `python3 tools/sources.py access` and report:
- folders that are missing: fix the path or remove them
- folders your agent can't read yet: offer the setting, as above

Then run the connectors check below, and report what's missing.

## connectors

The tools [client]'s work lives in (Linear, Slack, a calendar) reach Marty through connectors: MCP servers set up in [client]'s own agent, signed in as [client]. A workspace lists the ones its work needs in its `sources.md` (`## Connectors`); a team workspace's list is shared, so everyone's agent gets set up the same way. Tools only [client] uses go in `me/connectors.md`. Nothing secret goes in either list: the sign-in stays in the agent.

1. Run `python3 tools/sources.py connectors --agent {claude | codex | gemini}`, naming the agent you are. It shows each listed connector as `ok` or `MISSING`, from this computer's agent settings, with the exact step to add a missing one.
2. Check your own tools too: a connector turned on in [client]'s account (claude.ai's, for Claude Code) never shows in a settings file. If you already have a working tool for one marked MISSING, say it's set up.
3. For each one still missing, give [client] the step. Offer to run the add command (it changes this agent's settings, so only on [client]'s go); the sign-in that follows is always [client]'s own.
4. To list a new one: `python3 tools/sources.py connector-add {name} --workspace {ws} --url {its MCP address} --what "{what it's for}"` for the team's, or `--mine` for [client]'s own (`--how "{steps}"` when there's no address to add, like a connector turned on in claude.ai). `{name}` can be the tool's display name: `"Microsoft 365"` is listed as `microsoft-365`. In a team workspace the list reaches everyone at the next sync. `connector-remove {name}` takes one off.

## peek

Run `python3 tools/sources.py peek <name>`: the README, layout, file types, and newest files. Then read whatever [client] asks about.

## Connected apps

To add a Slack channel, Notion page, Google Doc, repo, or tracker, add a line to the matching section of the project's `sources/registry.md` with `type`, `id`, `name`, `lookback`, and `look-for`, and delete that section's `{placeholder}` example line. `/marty-reconcile` pulls it. Workspace-wide ones (DMs, the calendar) go in the workspace's `sources.md`.

## What this does NOT do

- Copy files into Marty (that's `evidence/`), or index a folder's contents.
- Change your agent's settings without an explicit yes.
- Read beyond the quick look unless the conversation needs it.
