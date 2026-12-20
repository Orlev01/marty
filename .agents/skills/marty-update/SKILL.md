---
name: marty-update
description: Checkpoint — write this conversation's unwritten tasks, decisions, workstream moves, and what it showed about how you work
---

Write everything from this conversation that isn't on disk yet, so nothing lives only in the chat and a parallel session can pick it up with `/marty-sync`. Use it mid-session (before stepping away or switching sessions) and before closing a session with real content in it. The session can carry on afterwards.

## When to use

- Before [client] steps away, switches to a parallel Marty session, or ends the session
- [client] says "update", "checkpoint", "save state", "flush", or "wrap up"
- Marty notices that real state has moved in conversation but hasn't been written yet

## Protocol

1. **Scan the conversation** for anything not yet on disk:
   - Tasks: new commitments, things finished, re-dated, handed off, blocked, or dropped
   - Decisions made or deferred
   - Workstreams or threads that moved
   - Project health or milestone changes [client] agreed to
   - Something learned about a person
   - A meeting talked through in chat
   - The coaching layer:
     - a pattern in how [client] operates, especially what the work showed (a task re-dated again, an avoided conversation, over-commitment, a strong call made well)
     - a real disagreement and how it landed
     - Marty being wrong about [client]

2. **If nothing changed**, say "Nothing to write: files are current." Then go to step 6.

3. **Write each change to its home** (`core/memory.md`, What goes where). Each write goes to the workspace it belongs to; if that's unclear, ask.
   - Tasks → `python3 tools/tasks.py` (`add-batch` for new ones; `done`, `set`, `drop`, `note` for the rest)
   - Project decision → the project's `decisions.md`; cross-project → the workspace's; career-level → `me/decisions.md`
   - Workstream moved → a dated line in `workstreams/<name>.md`'s Log, plus a refreshed current-state paragraph. Update its knowledge-map row if the one-liner changed.
   - Workspace or career thread → the matching `open-threads.md` (`**Update (YYYY-MM-DD):**`)
   - Health / milestones → `project.md`, only what [client] agreed to
   - A person → their profile (the workspace's `people/`, or `me/people/`), only what changed. A teammate in a team workspace → `me/people/`, never the shared `people/`.
   - In a team workspace, nothing from the coaching layer, and nothing from `me/`, goes into its files: teammates read everything there.
   - A meeting talked through in chat → offer `/marty-process-transcript` with the summary, so it gets a note in `meetings/`
   - A pattern seen more than once, a real disagreement, or Marty being wrong about [client] → `me/me.md` as a dated paragraph. Most checkpoints write nothing here.

4. **Formats:**
   - Decision (Active): `### Title (YYYY-MM-DD)` + **Context** + **Decision** + **What to watch**. Deferred again → add a dated **Deferred** line.
   - Resolved decision: move to the Resolved table as `| date | decision | outcome |`.
   - Workstream: never rewrite the log. Append to it, and rewrite only the current-state paragraph.

5. **Team workspaces:** if any written file is in a workspace with a `team.md`, run `python3 tools/team.py sync` so teammates get it. Report what it says about their changes in one line, and stop on a conflict to settle it with [client].

6. **[client]'s own repositories:** run `python3 tools/repo.py sync --auto`, which saves `me/` and each private workspace that has a repository of its own, and pushes them (it does nothing for a folder without one, or with `repo_sync: off`). Mention it only if it brought in another computer's changes or stopped on a conflict.

7. **Report**, one line per change:
   - "Added WEB-14: send Dana the deck (due Fri)"
   - "Done: WEB-9, WEB-11"
   - "Decision: vendor B, logged in website-refresh"
   - "Pricing workstream: state updated (copy approved)"
   - "me.md: noted the pattern of re-dating people-tasks"

## What this does NOT do

- End the session. Run it as often as it's useful.
- Force writes. "Nothing to write" is a valid outcome, and so is writing tasks but nothing to `me.md`.
