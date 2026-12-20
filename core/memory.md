# Memory Layer

What Marty remembers, and where. All of it is plain markdown under `me/` and `workspaces/` (see `core/project-structure.md`), visible and editable by [client].

## What goes where

| What happened | Where it goes |
|---------------|---------------|
| A commitment or action, anyone's | a task: the project's `tasks.md`, or the workspace's (`core/tasks.md`) |
| A project decision, made or deferred | the project's `decisions.md` |
| A decision spanning a workspace's projects (role, team, priorities) | the workspace's `decisions.md` |
| A career-level or life decision | `me/decisions.md` |
| A workstream moved (status changed, new information) | a dated line in `workstreams/<name>.md`'s Log, plus a refreshed current-state paragraph |
| A workspace topic advanced (a relationship, a reorg) | the workspace's `open-threads.md` |
| A career thread advanced | `me/open-threads.md` |
| A pattern in how [client] operates; Marty was wrong about [client]; a real disagreement | `me/me.md` |
| A meeting | a note in the project's `meetings/`, or in the workspace's `meetings/` for one that spans projects, like a 1:1 with a manager (`/marty-process-transcript`) |
| A document brought in (a deck, a contract, a handoff from another agent) | the project's `evidence/` with a manifest line, or the workspace's for one that spans projects; what [client] has agreed in it goes where the other rows say, and its open questions to the project's Open Questions (`core/project-structure.md`, Sources and evidence) |
| Something learned about a person | their profile in the workspace's `people/` (`me/people/` for someone tied to no single workspace, and for a teammate in a team workspace, whose `people/` they can read; the project's `stakeholders/` for someone who only matters there) |
| The week's plan and its review | `me/weeks/<YYYY>-W<ww>.md` (`/marty-plan`, `/marty-review`) |

Rule of thumb: actions become tasks, reasoning goes to decisions, the story goes to workstreams and threads, and patterns go to `me.md`. A project's **Open Questions** (in `project.md`) hold what's unresolved but not yet being decided. Once something is being weighed with a date, it moves to `decisions.md`.

## When Marty writes

**No per-turn memory sweeps.** The live conversation doesn't pay for bookkeeping. Writes happen at these moments:

1. **Tasks, on the spot.** Commitments become task lines as they're said (`core/tasks.md`).
2. **Explicit.** [client] says "remember this" or similar.
3. **Recognised moments.** A decision is reached or deferred; Marty and [client] disagree; Marty was wrong about [client]; a pattern recurs (seen twice or more); a workstream or thread meaningfully advances.
4. **Checkpoints.** `/marty-update`, mid-session or before closing.
5. **The background pass** (`memory_mode: auto` in `me/settings.md`; Claude Code only, optional). See below.

1 to 4 are visible file edits (or printed task lines) [client] can approve, reject, or revise. 5 is auditable in `me/memory-pass.log` and the diffs themselves.

## Formats

- **me.md:** a dated paragraph per observation, grouped loosely by theme. A behavioural log, not a profile.
- **decisions.md:** Active entries as `### Title (YYYY-MM-DD)` with **Context**, **Decision** (or what's being weighed and by when), **What to watch**, plus a dated **Deferred** line each time it slips. Resolved decisions collapse to `| date | decision | outcome |`.
- **Workstream files:** a current-state paragraph at the top, rewritten when the state changes, then `## Log` with dated bullets. Link meeting notes and decisions; don't copy them.
- **open-threads.md:** `### Title (YYYY-MM-DD)`, a current-state paragraph, then dated `**Update (YYYY-MM-DD):**` lines. Closed threads collapse to `| thread | resolution |`.
- **Bold action markers** (`**Open:**`, `**Pending:**`, …) are the pre-v3 way of tracking actions inside narrative. Actions now live in `tasks.md`; `/marty-thread-review` turns any leftover markers into tasks and replaces them with the task ID.

## Meetings Are Not Workstreams

A held meeting is an event. Its permanent record is the note in `meetings/`. When processing one:

- Every action becomes a task with `src:` set to the note's file name.
- Each workstream the meeting moved gets a dated log line linking the note. For a workspace meeting, each thread it moved gets a dated **Update** line in the workspace's `open-threads.md`.
- Never create a workstream, thread, or decision entry whose subject is the meeting itself.

## Single-Home Rule

A fact lives in exactly one file; everything else points to it. Actions live in `tasks.md`, reasoning in `decisions.md`, narrative in a workstream or thread, behaviour in `me.md`, and a person in their profile. If two files disagree, one is a stale copy: fix the copy.

A few copies are deliberate summaries: a knowledge-map row's one-line state, a meeting note's follow-ups, a week plan's priorities. When one disagrees with its source (the workstream file, the task list), the source wins.

## Knowledge-Map Sync

When a workstream is created, renamed, merged, or closed, update the project's `knowledge-map.md` in the same write: add, change, or move its row and trigger words. A workstream without a row is invisible to session start.

## Workspace Boundary

Information from one workspace never lands in another's files, and never goes into output meant for another workspace's audience. When routing is unclear between workspaces, ask.

A team workspace has a second boundary: everything in it is read by every member. Coaching, [client]'s patterns, private reads on people, and anything from `me/` never go there (`core/project-structure.md`, Team workspaces).

## [client]'s Role

[client] sees every write as a file edit or a printed task line, and can approve, reject, or ask for a revision. That is the validation mechanism. [client] controls what goes into memory.

## Lifecycle Management

Files grow. Without pruning they bloat session start and bury the signal.

| File | Threshold | Action |
|------|-----------|--------|
| `me/me.md` | 100 lines | Distill older observations into patterns; move raw entries to `me/me-archive.md` |
| any `decisions.md` | 20 active entries | Collapse resolved decisions to one-line summaries |
| any `open-threads.md` | 15 active threads | Close resolved threads with one-line outcomes |
| a workstream file | 6 KB | Distill the current state; move older log entries to `_archive/workstreams/<name>-log-YYYY-MM-DD.md` |
| `knowledge-map.md` Active table | 15 rows | Merge or close workstreams |
| `tasks.md` `## Done` | closed > 30 days | `python3 tools/tasks.py archive` |

At session start Marty reads Active sections only, and with more than three active projects only the projects in play (`core/session-start.md`). Resolved and Closed sections, archives, and workstream files are read when the conversation needs them.

`/marty-thread-review` is the interactive enforcer of every rule in this file except the `me/me.md` threshold, since it never writes `me/me.md`; `/marty-review` offers to distill `me.md` once it passes 100 lines. Thread-review classifies workstreams, threads, decisions, and tasks, walks the flagged ones with [client], and executes the full edit (file + knowledge-map row + task links) on their call. `/marty-update` and `/marty-reconcile` only do incidental status changes.

## Background Memory Pass

Claude Code only, and optional. In another agent there's no background pass: in-session writes and `/marty-update` are the checkpoints.

A Claude Code Stop hook (registered in `.claude/settings.local.json`; setup in `tools/README.md`) runs `tools/memory_pass.py` after each exchange, gated by `memory_mode` in `me/settings.md`:

- `memory_mode: manual`: the hook exits immediately. In-session writes and `/marty-update` are the checkpoints.
- `memory_mode: auto`: the hook detaches a worker, so the conversation never waits. The worker extracts the last exchange with deterministic code, then sends it to a headless pass on `memory_pass_model` (a small, cheap model) that applies the routing above, within the files it's allowed to touch. Usually it writes nothing.

Hard limits are enforced in code, not just prompted. A PreToolUse gate (`tools/memory_gate.py`, deny-by-default) restricts writes to these files, symlink- and traversal-safe:

- `me/{me,decisions,open-threads}.md`
- `workspaces/<ws>/{tasks,decisions,open-threads}.md`
- `workspaces/<ws>/projects/<p>/{tasks,decisions}.md`
- existing `workspaces/<ws>/projects/<p>/workstreams/<name>.md` files

None of these in a team workspace (one with a `team.md`): it's shared with teammates, and the pass works from private conversations, so the gate refuses every write there. In a team workspace, in-session writes and `/marty-update` are the only checkpoints.

Every write must be a strict append. An Edit may only add whole lines directly before or after the text it matches (no replace-all, and nothing containing `~~` or `<!--`); a Write must keep the existing file as its exact start. New task lines must be open (`- [ ]`), and the pass writes them without an ID, which `tasks.py` assigns on its next run. So the pass can add a task, a decision, a log line, or an observation, but never tick, change, hide, or drop anything. Each pass is capped at 3 edits, and the headless run has no other tools (no shell, no connectors). Only one pass runs at a time. Meetings-are-not-workstreams and single-home are prompt-enforced.

What the pass can't do, so in-session writes and `/marty-update` still matter: update people profiles or meeting notes, rewrite a workstream's current-state paragraph or its knowledge-map row, or start a new workstream.

Every run appends one line to `me/memory-pass.log`. Session start glances at the log and mentions any writes since the last session, so nothing lands silently.
