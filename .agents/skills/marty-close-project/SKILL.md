---
name: marty-close-project
description: Close out a finished, killed, or abandoned project and archive it
metadata:
  invocation: user-only
---

A project is ending (delivered, killed, or abandoned). Run the close-out protocol from `core/project-structure.md`. Run: `/marty-close-project {project}`.

Resolve the project from the argument. If none is given, use the project the conversation is about. If that's unclear, list the active ones (`python3 tools/tasks.py projects`) and ask.

## Close-out

**A team project** (its workspace has a `team.md`): closing it is the lead's call (`- lead:` in `project.md`). If [client] isn't the lead, settle only [client]'s own open tasks (step 2) and tell the lead. If [client] is, each teammate settles their own open tasks first: list theirs and ask [client] to check with them. [client]'s private learnings still go to `me/`, never to the shared files, and the last step is `python3 tools/team.py sync {ws}`, which accepts the archived folder.

Read the project folder first: `project.md`, `decisions.md`, `knowledge-map.md`, and the current-state paragraph of each workstream. Then run `python3 tools/tasks.py list --to {ws}/{p} --status all` and `python3 tools/tasks.py milestones --to {ws}/{p}`.

1. **Reflect.** What happened against the goal, success criteria, and milestones? Delivered, killed, or abandoned? Summarise the arc in a few lines and confirm the framing with [client] before going on.
2. **Settle every open task.** Present the open tasks as one numbered list, each with a recommendation: **done** (it happened), **drop** (with a reason), or **move** (it still matters elsewhere: `tasks.py move ID --to ...`, which gives it a new ID; then clear a milestone or workstream tag the destination doesn't have with `tasks.py set NEW-ID ms=none ws=none`). Apply [client]'s calls. Nothing open is archived.
3. **Behavioural learnings.** What did this project show about how [client] operates? Use what slipped, what was re-dated, what they did well, and how they decided under pressure. Write a dated entry to `me/me.md` that references the project.
4. **Promote decisions** with lasting relevance: workspace-level ones to the workspace's `decisions.md`, career-level ones to `me/decisions.md`. Ask when unsure.
5. **Promote threads.** Any workstream or open question that outlives the project becomes a thread in the workspace's `open-threads.md`, or tasks somewhere live. Ask when unsure.
6. **Promote people.** Anyone in `stakeholders/` who's now an ongoing relationship moves to the workspace's `people/`, with a line added to `people/index.md`.
7. **Archive.** Set `status: done` (and `health:` to its final state) in `project.md`. Then move the folder, as two commands: `mkdir -p workspaces/{ws}/projects/_archive`, then `mv workspaces/{ws}/projects/{p} workspaces/{ws}/projects/_archive/{p}`.
8. **Confirm** in a few lines: the outcome, what was promoted and where, which tasks moved, and the active projects that remain.

## What this does NOT do

- Archive a project with open tasks.
- Delete anything. Archived projects stay readable in `_archive/`, and `tasks.py projects --all` lists them.
- Close the workspace. That's a separate decision (see Workspaces in `core/project-structure.md`).
