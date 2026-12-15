---
description: Weekly review — done vs planned, what slipped and why, project health, and the one pattern worth naming
---

Review the week: what got done against the plan, what slipped and why, whether each project's health label is still true, and the one pattern worth naming. This is where the coaching gets its best evidence. One review covers every workspace, in the week file in `me/weeks/`. Run: `/marty-review`. Marty offers it on `review_day` (`me/settings.md`).

## Step 1: Pick the week and gather

**Which week:** the most recent one in `me/weeks/` with a filled Plan and no Review yet. Never a future week, and not the current week while today is before `review_day`, so a Monday-morning review covers last week. If none qualifies: this week from `review_day` on, last week before it. Name the week in your first line, so [client] can redirect. If it has no file, create one: `python3 tools/scaffold.py week --date {its Monday, YYYY-MM-DD}`.

```
python3 tools/tasks.py week --since {that week's Monday, YYYY-MM-DD}
python3 tools/tasks.py brief
python3 tools/tasks.py milestones
```

Also read:
- that week's **Plan** section
- the Active decisions dated that week, in each workspace's and each active project's `decisions.md`
- the **Review** sections of the four week files before it, to spot recurring patterns and see what was already asked
- `me/values.md` and `me/north-star.md`

## Step 2: Facts first (short)

- **Against the plan:** each priority hit ✅, partial ◐, or missed ❌, by ID. No plan that week? Say so once, and use what was done.
- **Done:** count, plus the 3 that mattered most.
- **Slipped:** overdue tasks and re-dated ones, with how many times.
- **In vs out:** added vs done that week.
- **Waiting:** anyone past `waiting_nudge_days`.

## Step 3: Health check

For each active project (in a team workspace, those [client] leads; for the rest, a mismatch is something to raise with the lead), compare the `health` label with the evidence: overdue P0/P1, a late milestone, a blocker, nothing moving. Where the label looks wrong, propose a change in one line with the reason. Apply only on [client]'s yes, by editing `health:` in `project.md`.

If a project's `## Goal` or `## Success Criteria` still holds its template prompt, ask once, in one line ("In one sentence, what does {project} deliver?"), and write the answer into `project.md`. It's skippable. Either way the ask goes on the Review's **Asked:** line, and a project asked about in the last four week files isn't asked again.

## Step 4: The pattern (the coaching moment)

Pick the single most important pattern this week's evidence shows. Some examples:
- a task re-dated again
- planned eight, finished two
- the people-task nobody touched
- busy on small things while the milestone sat still
- a decision deferred again

Name it with the specifics: IDs, dates, plan vs actual. Check the earlier reviews: is it recurring? Then ask the one question that matters and pull the matching skill (the signal table in `core/tasks.md`). One pattern, not five. If the week was genuinely good, say what worked and why, specifically. That's a pattern too.

At `coaching: light`, this step is where all the week's coaching lands. At `standard`, it's the deeper pass on whatever came up in the moment.

If `me/values.md` or `me/north-star.md` still holds template prompts, offer once: "Want to spend five minutes on your values so I can hold you to them? (`/marty-onboard coaching`)" The offer goes on the **Asked:** line too; skip it if any of the last four week files shows it.

If `python3 tools/repo.py status` shows no repository of [client]'s own (none yet, or `origin` is the Marty template), offer once: "Want your Marty backed up, with its history, in a private repository of yours? (`/marty-onboard repo`)" Same **Asked:** rule.

## Step 5: Write

- **Review** section of that week's file: against-plan line, slipped, health changes, the pattern (one or two sentences), **one adjustment** for next week, and an **Asked:** line for any goal, success-criteria, or values ask made today. Under 15 lines.
- `me/me.md`: a dated entry, only if the pattern recurs (seen in two or more reviews) or [client] had a real insight about themselves.
- If `me/me.md` is over 100 lines, offer to distill older entries into patterns and move the raw ones to `me/me-archive.md` (`core/memory.md`).
- Hygiene nudge: if `python3 tools/tasks.py lint` reports problems, or Done sections are long, suggest `/marty-thread-review`.

## Step 6: Offer what's next

- `/marty-report`, for each workspace with a `report_cadence` whose `report_day` has come this week and whose newest report (in its own or its projects' `reports/`) is older than the cadence.
- Next week's plan: `/marty-plan` (now, or on `plan_day`).

## What this does NOT do

- Re-litigate the whole week. The review is facts, one pattern, and one adjustment.
- Change health, dates, or tasks without [client]'s yes.
- Write the pattern to `me.md` after one occurrence. Patterns need repetition.
