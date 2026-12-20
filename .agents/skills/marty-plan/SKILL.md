---
name: marty-plan
description: Weekly plan — triage what slipped, pick the week's focus and 3–5 priorities, write the week file
---

Plan the week. Clear what slipped, choose one focus and at most five priorities, and write it down so the review has something honest to compare against. One plan covers every workspace: the week file is [client]'s, in `me/weeks/`. Run: `/marty-plan`. Marty offers it on `plan_day` (`me/settings.md`) when the week has no plan yet.

## Step 1: Pick the week

Monday to Friday, plan this week. On Saturday or Sunday, plan the coming week. If `me/weeks/` already has that week's file (`<YYYY>-W<ww>.md`, the ISO week) with a filled **Plan**, show it and ask: re-plan, or adjust? Don't create the file yet; Step 5 does.

## Step 2: Gather (in parallel)

- `python3 tools/tasks.py brief`
- `python3 tools/tasks.py list --owner me --overdue` and `python3 tools/tasks.py list --owner me --due-within 7`
- `python3 tools/tasks.py milestones` (milestones due in the next two weeks matter most)
- The previous week's file in `me/weeks/`: its Review's **one adjustment** carries into this plan
- The calendar for the week, if a connector is live: heavy meeting days, deadlines, travel

## Step 3: Clear what slipped first

Show every overdue task as one numbered list, each with a recommendation:
- **this week**: a new day this week
- **later**: a date past this week
- **drop**: with a reason
- **hand off**: a new owner

Either new date counts as a re-date. [client] answers in one line ("1 wed, 2 drop, 3 fri"). Apply with `tasks.py set` / `drop`. A task already re-dated twice or more (`moved:2`+) gets one sentence of honesty before it moves again ("This is WEB-4's third new date. What's actually in the way?"). Unless `coaching: light`, pull `accountability` if the answer is thin.

## Step 4: Focus and priorities

Propose:
- **Focus**: the one outcome that makes this week a win, usually tied to the nearest milestone.
- **Priorities**: 3–5 task IDs that serve it, each with a one-line why. Draw on due dates, P0/P1, milestones, and last week's adjustment. A priority that isn't a task yet becomes one now. With several workspaces, the cap covers all of them together.

[client] adjusts. If they want more than five, push back once: five is the cap, and a longer list means nothing is a priority (unless `coaching: light`, that's a `strategy-and-leverage` moment). If they insist, accept it and note it.

Apply: priorities without a date get one this week (`tasks.py set ID due=...`); the one being started gets `status=doing`. A place on this list is not a `pri` change: `pri` moves only on [client]'s own urgency words (`core/tasks.md`).

## Step 5: Write the plan

Create or open the week file: `python3 tools/scaffold.py week` (on a weekend, `python3 tools/scaffold.py week --date next-mon`). It prints the path. Fill its **Plan** section: date, focus, numbered priorities (`ID title — why`), what was rescheduled or dropped, and one **Watch** line (a meeting, dependency, or risk). With several workspaces, put each workspace's priorities under its own `### {Workspace}` heading (the numbering runs on), so `/marty-report` can read just its own. Keep it under 15 lines.

## Output

The plan as written, then one line: "Review on {review_day}: `/marty-review`."

## What this does NOT do

- Re-plan projects or milestones. That's `/marty-roadmap`.
- Fill the week with every open task. A plan is a choice.
- Move tasks between workspaces.
