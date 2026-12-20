---
name: marty-sync
description: Re-read state from disk to pick up changes made by a parallel session (read-only)
---

Re-read state from disk to pick up changes made by parallel sessions. This only re-reads files on this machine: in a team workspace, run `python3 tools/team.py sync` first, so teammates' changes are on disk too. Work from another computer of [client]'s arrives with `python3 tools/repo.py sync`, which also syncs every team workspace.

## When to use

- [client] says "sync", or asks Marty to catch up on what another session changed
- [client] mentions working in another Marty and Marty is about to rely on tasks, decisions, or project state
- [client] switches back to this session after working in a parallel one

**Pair with `/marty-update`.** If the other session advanced things in conversation but didn't write them down, run `/marty-update` there first. Otherwise there's nothing new for `/marty-sync` to find.

## Protocol

1. **Re-read, in parallel:**
   - `python3 tools/tasks.py week --since today`: every task added, closed, re-dated, or otherwise changed today (the `changed` bucket covers status, owner, and notes). If this session started on an earlier day, use `--since {that date}` instead. A task the background memory pass added has no ID until the next brief or task write; name it by its title.
   - `me/decisions.md`, `me/open-threads.md` (Active), and the recent entries in `me/me.md`
   - for each workspace: `decisions.md` and `open-threads.md` (Active)
   - for each active project: `project.md`, `decisions.md` (Active), `knowledge-map.md`. With more than 3 active projects, run `python3 tools/tasks.py projects` instead, and re-read those files only for the projects this session has worked in (as session start does).
   - any workstream file this session has been working in

2. **Fresh reads are the truth.** Where they differ from what was loaded at session start, the disk wins. Don't average, merge, or reconcile.

3. **Report what changed**, one line each:
   - tasks added, closed, re-dated, or changed (by ID), leaving out what this session did itself
   - decisions made
   - health or milestone changes
   - workstreams that moved

   Skip formatting-only differences.

4. **If nothing changed**, say "State is current: nothing changed since session start."

5. **Write nothing.** This is read-only.
