---
name: marty-thread-review
description: Hygiene pass — stale or bloated workstreams, threads, decisions, and tasks; walk each with a recommendation
metadata:
  invocation: user-only
---

Interactive hygiene pass over a project's (or workspace's) living state: workstreams, threads, decisions, and tasks. It classifies everything, walks the flagged items one at a time with a recommendation, and executes the full edit (file + knowledge-map row + task links) on [client]'s call. Run on demand, roughly weekly or when things feel stale. It's a deliberate ritual, never a background sweep, and it no-ops cleanly when nothing is flagged.

This command enforces the lifecycle rules in `core/memory.md` and `core/tasks.md`: size thresholds, Active/Resolved/Closed states, meetings-are-not-workstreams, single-home, knowledge-map sync, task archiving.

## Arguments

| Parameter | Format | Default |
|-----------|--------|---------|
| target | a project, a workspace slug (its own threads/decisions/tasks), `me`, or `all` | the project the conversation is about; ask if several are active |
| `--dry-run` | flag | Phases 1–3 only (the triage summary); write nothing |
| `--stale-days N` | integer | `stale_days` from `me/settings.md` (14) |

## What this is

- **Interactive.** One flagged item at a time. Recommendation first, then [client]'s call.
- **Graph-aware.** A workstream has edges: its knowledge-map row, its tasks (`ws:`), links from meeting notes and decisions. Closing or moving one updates every edge in the same pass.
- **Human-in-the-loop.** Every write is visible. Nothing closes or deletes without [client] seeing the current text.
- **Hygiene, not coaching.** Don't load identity or coaching skills. Do honor `core/memory.md`.

## Phase 1 — Load

For a project:
- `knowledge-map.md`: both tables
- each workstream file's current-state paragraph and newest Log date
- the Active section of `decisions.md`
- the no-close list in `config/marty-reconcile.md`, if it exists
- `python3 tools/tasks.py list --to {ws}/{p} --status all --json`
- `python3 tools/tasks.py lint` (it checks every list; keep only the problems in the target's files)

For a workspace: its `open-threads.md` and `decisions.md` Active sections, plus its own task list (`python3 tools/tasks.py list --to {ws}/ --status all --json`). For `me`: `me/open-threads.md` and `me/decisions.md` only; there's no task list in `me/`. For `all`: every active project, then every workspace, then `me`, each as its own pass. Note today's date. A workstream's or thread's staleness is the newest `YYYY-MM-DD` inside it. File mtime is too coarse: it moves on any edit.

## Phase 2 — Classify

| Signal | Test | Default recommendation |
|--------|------|------------------------|
| **LIVE** | Moved within stale-days, or has open tasks moving | Skip |
| **DONE-IN-PLACE** | Workstream/thread whose work is finished (no open tasks, state says done) but still Active | Close: archive the file, move the row to Closed with a one-line outcome |
| **STALE** | No movement past stale-days, open tasks untouched | Keep, park, or close? |
| **BLOATED** | Workstream file over 6 KB, or a log that repeats what decisions or meeting notes already hold | Distill the current state; move older log entries to `_archive/workstreams/` |
| **LEGACY-MARKERS** | Bold action markers (`**Open:**`, `**Pending:**`, `**Open follow-up:**` …) in narrative instead of tasks | Convert each live one into a task (`tasks.py add-batch` with `ws:`), and replace the marker text with the task ID |
| **MEETING-AS-WORKSTREAM** | A workstream or thread whose subject is a single meeting | Fold in: make sure a note exists in `meetings/` (move the entry's content into `meetings/{type}-{label}-{date}.md` if not; in a team workspace, ending `-{handle}`), link it from the right workstream's Log, turn its actions into tasks with `src:`, then remove the entry |
| **ORPHANED-POINTER** | Links to a meeting note, person, evidence file, or task ID that doesn't exist | Repair |
| **SINGLE-HOME-VIOLATION** | Restates a fact owned elsewhere (a task's details, a decision, another workstream) | Replace the copy with a pointer |
| **KNOWLEDGE-MAP-DESYNC** | A workstream file with no row, a row pointing at a missing or archived file, or a stale one-liner | Add, fix, or move the row |
| **TASK-HYGIENE** | Lint problems; open tasks untouched past stale-days; tasks waiting past `waiting_nudge_days`; duplicates; `## Done` entries older than 30 days | Fix / nudge / drop / merge; archive old done tasks |
| **DECISION-DRIFT** | An Active decision with an outcome already known, or deferred twice or more | Resolve to a one-liner, or flag the deferral for `/marty-review` |

An item can carry more than one signal. List them all, and act on all of them when it's handled.

## Phase 3 — Triage summary

```
## Review — {target} — {date}

Live, no action: N workstreams, M threads, K tasks.

Flagged (F):
| # | item | signal(s) | newest | stale (d) | recommendation |
|---|------|-----------|--------|-----------|----------------|
| 1 | Vendor evaluation (workstream) | DONE-IN-PLACE | 2026-09-25 | 3 | close |
| 2 | WEB-8 Write case study | TASK-HYGIENE (stale 41d) | 2026-11-02 | 41 | keep, re-date, or drop? |
```

Also name the invariants: active workstreams vs 15, active decisions vs 20, any file over its size threshold, and the done tasks due for archiving.

If `--dry-run`, stop here.

## Phase 4 — Walk (one at a time)

For each flagged item: show its current text (for a long one, the title, current state, and the lines in question), state the recommendation and a one-line reason, offer the verbs that apply, and wait for [client]'s call.

| Verb | Effect |
|------|--------|
| **keep** | Leave it. |
| **close** | Workstream: move the file to `_archive/workstreams/`, move the row to Closed with a one-line outcome. Thread: collapse to the Closed table. Task: `tasks.py done` or `drop`. |
| **park** | Workstream: Active row stays, state says "parked until …". Task: `set due=` to a real future date, or `drop`. |
| **distill** | Rewrite the current state; move older log entries to `_archive/workstreams/{name}-log-{date}.md`. |
| **convert** | Legacy markers → tasks. Meeting-as-workstream → a note, Log lines, and tasks (as in the table above). |
| **merge N** | Fold into item N: move the Log entries, retag tasks (`set ws=`), close this one. |
| **reroute** | Move to where it belongs. Task: `tasks.py move ID --to {project or ws/}` (it gets a new ID; clear a milestone or workstream tag the destination doesn't have with `tasks.py set NEW-ID ms=none ws=none`). Thread or decision: the matching `open-threads.md` / `decisions.md`, including `me/`'s. |
| **repair** | Fix the pointer, the knowledge-map row, or the duplicated fact. |
| **delete** | Remove entirely. Only for valueless content, only after showing it, and rarely. Never for tasks (drop them with a reason) or decisions (resolve them). |

## Phase 5 — Execute

One visible write per item. Every change settles its edges:
- **Knowledge-map sync, always,** on close, merge, convert, or rename.
- **Tasks follow their workstream.** On a merge, retag them. On a close, every open task is done, dropped, or moved first.
- **Pointers.** Update or remove links from other workstreams, decisions, and meeting notes.
- **Never delete content on a close.** Archive and collapse instead. `delete` is the separate verb.
- Batch edits by file: one pass per file.

**No-close list:** items under `## No-close list` in `config/marty-reconcile.md`, and any workstream with open tasks still moving. Distilling them is fine; closing them is not.

## Phase 6 — Invariants + report

1. Run `python3 tools/tasks.py archive` (done tasks closed more than 30 days ago move to `_archive/tasks-done.md`, or `_archive/tasks-done-<handle>.md` for [client]'s own file in a team workspace). It covers every list, so say which lists it touched. Then run `python3 tools/tasks.py lint` and report only the problems in the target's files.
2. Re-check the invariants: active workstreams ≤ 15, active decisions ≤ 20, every workstream file has a row, no orphaned pointers.
3. Report:

```
## Review complete — {target} — {date}
Closed (N) · Parked (N) · Distilled (N) · Converted (N markers → tasks) · Merged/rerouted (N) · Repaired (N) · Kept (N)
Tasks: archived N done · dropped N · re-dated N
Active now: W workstreams (cap 15), D decisions (threshold 20). Knowledge-map: in sync | [rows still off]
```

## What this does NOT do

- Pull from external sources. That's `/marty-reconcile`.
- Change milestones or project health. That's `/marty-roadmap` and `/marty-review`.
- Write to `me/me.md`. Distilling it past 100 lines is offered by `/marty-review`.
- Close a no-close item, or delete anything without showing it first.
