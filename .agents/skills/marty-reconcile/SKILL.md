---
name: marty-reconcile
description: Refresh a project from its registered sources — pull, snapshot, cross-reference, propose task and decision updates
metadata:
  invocation: user-only
---

Refresh a project from its registered sources: pull the latest, snapshot it, cross-reference it against the project's tasks, decisions, and workstreams, and propose updates. This is the general refresh engine for ANY project. Each project's specifics live in its own `config/marty-reconcile.md`, never here. Run on demand: `/marty-reconcile [project] [--since 7d] [--no-update] [--dry-run]`.

## Arguments

| Parameter | Format | Default |
|-----------|--------|---------|
| target | a project (`slug` or `ws/slug`), or `--all` | the project the conversation is about. If several are active and none is given, ask which |
| `--since` | `1d` `7d` `2w` `1m` | off; overrides every source's pull window for this run |
| `--no-update` | flag | pull + snapshot only; skip the cross-reference and propose phases, and leave every watermark where it is, so the next full run still covers this window |
| `--dry-run` | flag | run every read, write nothing at all (no snapshots, no `state.md`, no `--mark`, no task or file edits); return the manifest |

## Phase 1 — Resolve + load

Resolve the target project(s) with `python3 tools/tasks.py projects`. For each, read (its own files only):
- `sources/registry.md` and `sources/state.md`. Skip registry rows whose id or path is still a `{placeholder}` (template examples). Links (`type: link`) are opened on demand, never pulled: skip them too. If no real source remains, say "No sources registered for {p} yet. Add them with `/marty-sources`." and stop for that project without writing anything.
- the Active sections of `decisions.md` and `knowledge-map.md`
- **`config/marty-reconcile.md` if it exists**: the project's extensions (extra evidence types, registries to match, no-close list, post-steps)

Then run `python3 tools/tasks.py list --to {ws}/{p} --json` for the open tasks. `--all` repeats the whole protocol per project, each fully scoped to its own files.

## Phase 2 — Pull + snapshot (multi-source)

For each connected-app source: window = `--since` if given; otherwise the source's `lookback` (default `7d`), stretched back to its watermark in `state.md` when that's older, so nothing since the last pull is skipped (cap it at 30 days and say when capped). Oldest = now − window. Pull by type, with the connector tools your agent has (the names below are examples):
- **slack**: `slack_read_channel` (oldest = Oldest) + `slack_read_thread` for real discussion; resolve names.
- **notion**: `notion-fetch` / `notion-search`; content edited since Oldest.
- **gdoc**: check `modifiedTime` in Google Drive; if it changed, read the file content.
- **github**: `gh api "repos/{repo}/commits?since={ISO}"` + `gh pr list --repo {repo} --state all --search "updated:>={date}"`; capture commit subjects, PR titles/status, files touched.
- **linear / jira**: the connector's issue search for items updated since Oldest; capture status changes, assignees, comments.
- **unknown / auth failure**: mark `skipped (reason)` and continue. One source never stops the rest.

**Watched folders** (`watch: yes` only), once per project rather than once per source: `python3 tools/sources.py changes --to {ws}/{p}` (plus `--since {--since}` if given) lists the new and changed files since the last pull, plus commits for a git repo. Add `--mark`, which moves the watermark, only on a full run: never with `--dry-run` or `--no-update`. Skim the changed files that match each folder's `look-for`, not everything. Unwatched folders are skipped; they're read on demand.

Unless `--dry-run`, write a snapshot per source to `sources/pulled/{slug}.md` (overwrite; distilled signal, not a raw dump). On a full run, also update the `sources/state.md` watermarks and `Last pull`. **If `--no-update`: report and stop here.**

## Phase 3 — Extract evidence

From the pulled content, extract structured items: `who` / `what` (concrete) / `when` / `source` / `evidence_type`. Base types: `done` (an action completed), `advancement`, `new_action` (someone committed to something), `decision`, `blocker`, `request` (someone needs something from [client]). The project's `config/marty-reconcile.md` may add types. Discard bot noise, acknowledgements, and anything older than Oldest.

## Phase 4 — Cross-reference (the engine)

Match each item against open tasks first, then decisions and workstreams. Build a name map first. Confidence:
- **auto**: a `done` item that directly matches exactly one open task (same person + same action), or a link match (`link:` field equals the tracker item).
- **propose**: everything that changes a task's date, owner, or status; every `new_action` and `request` (a new task); every decision; every workstream update; and project-extension matches.
- **note**: a weak topic match, with no anchor.

Honor the **no-close list** in the project's `config/marty-reconcile.md` (default: none). Be conservative. A missed match is cheap: it stays stale until the next run. A wrong close is expensive: it hides live work. Demote when unsure. Produce a change manifest (`confidence, target (task ID / file), action, current, proposed, evidence, reasoning`) and an `UNMATCHED` list.

## Phase 5 — Write (propose-first)

`--dry-run`: emit the manifest, write nothing. Otherwise:
- **auto**: apply directly, to [client]'s own tasks only (in a team workspace, a teammate's task is theirs: note the evidence for them instead). `python3 tools/tasks.py done ID` with a `note` citing the evidence (`tasks.py note ID "done per #channel 12-10"`).
- **propose**: present as one numbered confirm list, then apply the confirmed items: `tasks.py add-batch` for new tasks (with `src:` naming the source), `set` / `note` for changes, dated decision entries, workstream Log lines (with `(evidence: …)`). A new workstream is created with `python3 tools/scaffold.py workstream {ws}/{p} {slug} --name "…" --triggers "…" --state "…"`, which adds its knowledge-map row. Closing, renaming, or merging a workstream is flagged for `/marty-thread-review`, not done here.
- **note**: report only, no write.

Batch by file: one pass per file.

## Phase 6 — Project extensions

If `config/marty-reconcile.md` declares post-steps, run the ones that stay inside this project's folder (e.g. a milestone check). A step that writes anywhere else (a tracker, a channel, a doc, a comment) is a proposal: show exactly what it would write, and run it only on [client]'s explicit yes for this run. Under `--dry-run`, list the post-steps without running any. Skip silently if there are none.

## Phase 7 — Report

```
## Reconcile — {project} — {date}
Pulled: {per source: N items | no change | skipped(reason)}
Tasks: closed N · added N · changed N   Decisions: N   Workstreams: N
Proposed (N) awaiting your call · Noted (N) · Unmatched (N)
Source state: updated {N} | unchanged (dry run or --no-update), auth-failed {list}
```

## Important

- Propose-first for anything uncertain. Never auto-close a no-close item. Never delete anything; close tasks with `done` or `drop`.
- Never write to an external system (a tracker, a channel, a doc, a comment) without [client]'s explicit yes for this run.
- Cite evidence on every write. Conservative by default.
- This is a data pipeline, not coaching: don't load identity or coaching files. Honor `core/memory.md` and `core/tasks.md`.
- Project-specific machinery (registry matching, roadmaps, exec trackers) lives in that project's `config/marty-reconcile.md`, never in this command. That keeps one engine for every project.
