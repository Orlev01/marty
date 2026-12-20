---
name: marty-report
description: Draft a paste-ready status update for your manager or stakeholders (never sends it)
---

Draft a status update for [client]'s manager or stakeholders: what moved, what's next, what's at risk, and what [client] needs from whom. Paste-ready. This command never sends or posts anything. Run: `/marty-report [project | workspace] [--for {audience}] [--since {date}]`.

## Step 1: Scope, audience, window

- **Scope:** the argument. With no argument: the one active project if there's only one; otherwise the workspace being discussed (every active project, one section each). With several workspaces and no clear one, ask which. Never combine workspaces in one report.
- **Audience:** `--for`, else `report_to` in the workspace's `workspace.md` (in a team workspace, in `me/workspaces/{ws}.md`; unless it's `none`), else ask once. If the project has `config/marty-report.md`, its audience and structure replace the defaults here; its never-include list adds to the Step 3 rules and never relaxes them.
- **Window:** `--since`, else the date of the newest `reports/*-{audience-slug}.md` in the scope (in a team workspace, `reports/*-{audience-slug}-{handle}.md`: [client]'s own) (the last report to this audience, so nothing is reported twice), else the last 7 days.
- **Freshness:** only if a project's `sources/registry.md` lists a real connected app or watched folder (not `{placeholder}` rows; links don't count) and its last pull in `sources/state.md` is more than 48 hours old: say so and suggest `/marty-reconcile {p}` first. Proceed if [client] says go.

## Step 2: Gather

```
python3 tools/tasks.py week --since {window start} {--to ws/project | --workspace ws}
python3 tools/tasks.py milestones {--to ws/project | --workspace ws}
python3 tools/tasks.py list {--to ws/project | --workspace ws} --status blocked,waiting
```

Also read:
- `project.md`: health, target, risks
- decisions dated inside the window
- the current-state paragraph of each workstream that moved
- this week's Plan in `me/weeks/`: only this workspace's priorities (its `### {Workspace}` section when there are several), never the Review
- the previous report to this audience, for continuity and to avoid repeats

## Step 3: Build

Default structure (a project's `config/marty-report.md` replaces it; otherwise shape it to the workspace's `report_format`: `short` is this block, `detailed` adds a line of context per item, and anything else is the audience's own description):

```
**{Project or workspace} — update for {date}**

**Status:** {on track | at risk | off track}. {One line on why.}

**Done**
- {3–5 outcomes, not activity: "Pricing page live", not "worked on pricing"}

**Next**
- {3–5 items, each with a date}

**Risks and blockers**
- {only real ones, each with what's being done about it}

**Asks**
- {Name}: {what [client] needs from them, by when}
```

Rules:
- Outcomes over activity, and specific over general. Numbers where they exist.
- A slipped milestone is reported plainly, with the new date and why. Never hide a slip.
- **Asks** are what [client] needs from the audience. What [client] is waiting on from anyone else goes under Risks and blockers.
- Never include people notes, coaching content, anything else from `me/`, private artifacts, or anything from another workspace.
- Run the finishing passes from `core/skill-invocation.md` on the prose: `humanizer`, then `stop-slop`. They leave the structure above intact.

## Step 4: Hand over and save

Show the draft. Apply [client]'s edits. When they're happy, save the final text to the scope's `reports/{date}-{audience-slug}.md` (in a team workspace, `…-{audience-slug}-{handle}.md`) (the project's `reports/`, or the workspace's for a workspace report). The next report to this audience reads it to set its window. Remind them it hasn't been sent. That's theirs to do.

If the report surfaced an ask or a commitment ("I'll get you the numbers Thursday"), capture it as a task.
