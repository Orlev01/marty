---
name: marty-status
description: What you owe, ranked, plus who's waiting on whom, for one project, one workspace, or everything
---

Situational awareness: the tasks [client] owns, ranked by urgency, project health and next milestones, and who's waiting on whom. Read-only. Run: `/marty-status [project | workspace | all]`.

## Step 0: Scope

- A project slug (or `ws/project`): that project.
- A workspace slug: every active project in it, plus its own list.
- Nothing or `all`: every active project in every workspace, plus each workspace's own list.

## Step 1: Pull the facts (deterministic, no reading task files by hand)

```
python3 tools/tasks.py list {scope flag} --owner me --json
python3 tools/tasks.py list {scope flag} --owner others --json
python3 tools/tasks.py milestones {scope flag}
python3 tools/tasks.py projects
```

The scope flag is `--to ws/project` for a project, `--workspace ws` for a workspace, and nothing for everything. Use the JSON's `due_day` (like `Wed 12-16`) and `idle_days` as given: never work out a weekday or an age yourself. Also read each project's `config/marty-status.md` if it exists: its grouping rules and any extra action sources.

## Step 2: Rank [client]'s tasks (highest first)

1. **Overdue**, oldest due date first.
2. **Due today.**
3. **P0** (it blocks someone), whatever its date.
4. **Due soon** (within `due_soon_days`), nearest date first. A dated task always outranks an undated one.
5. **Someone's waiting**: has `for:` but no date.
6. **P1 with no date.**

Within a tier: priority, then `for:` set before not set. Everything else counts toward the totals but isn't listed.

## Step 3: Render

One section per project, opening with one line: health · next milestone (and LATE if it is) · open count. **If the project has `config/marty-status.md`, its groups are mandatory:** bucket that project's tasks into those groups, in the file's order, using its rules (for example, by `ws:` workstream or by pillar), and add its extra action sources to the ranking. Otherwise list the project's tasks directly. Up to 5 tasks per group, numbered; never pad. Bold the person in `for:`. Status emoji: 🔴 overdue · 📅 due soon · 🔄 doing · ⛔ blocked · 🔲 to do.

## Step 4: People

- **You're waiting on:** open tasks owned by others, grouped by person (in a team workspace, `--owner others` already limits these to teammates' tasks in [client]'s files or for [client], not their whole workload), with days since last touch (past `waiting_nudge_days`, mark "nudge?"). [client]'s own tasks marked `status:waiting` go here too, as "waiting (who?)".
- **Waiting on you:** [client]'s open tasks with `for:`, grouped by person.

One line per person, sorted by item count.

## Output

```
# STATUS — {scope} — {date}

## {Project} · {health} · next: {M2 Beta live, 01-15} · {N} open
1. 🔴 WEB-4 Send pricing deck — **Dana** — due Thu (2 days late)
2. 📅 WEB-7 Draft FAQ — due Fri
…

## {Workspace} list
…

---
## You're waiting on
- Sam: WEB-3 Approve logo (12d, nudge?)
## Waiting on you
- Dana: WEB-4, WEB-9
```

No open tasks in scope: say so in one line and point to `/marty-task`.

## Important

- Read-only. The task files are the source of truth. To change something, use `/marty-task`.
- Facts only: no analysis, no coaching. Patterns belong in the brief's signals and `/marty-review`.
