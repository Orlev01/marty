---
name: marty-task
description: Capture or update tasks in plain words, with defaults for everything you don't say
---

Quick task capture and updates. Run: `/marty-task {what}`. For example:

- `/marty-task send Dana the pricing deck by Friday`
- `/marty-task Sam owes me the logo sign-off; book the venue next week, urgent`
- `/marty-task WEB-12 done` · `/marty-task WEB-12 move to Monday` · `/marty-task WEB-9 drop, superseded`

## Protocol

**Empty argument:** run `python3 tools/tasks.py list --due-within 7`, show it, and ask what to capture.

**Starts with a task ID:** an update. Map the words to the tool and run it:

| Said | Run |
|------|-----|
| done, finished, sent | `tasks.py done ID` |
| drop, cancel, not doing, superseded | `tasks.py drop ID --reason "…"` |
| reopen, not done after all | `tasks.py reopen ID` |
| move / push / due {date words} | `tasks.py set ID due={when}`. Know its current due first (from what's already loaded, or `tasks.py show ID`) |
| move to {another project or workspace} | `tasks.py move ID --to {target}` (it gets a new ID). If the destination has no such milestone or workstream: `tasks.py set NEW-ID ms=none ws=none` |
| waiting on {name} | `tasks.py set ID owner={name} status=waiting` |
| started, working on it | `tasks.py set ID status=doing` |
| blocked (by …) | `tasks.py set ID status=blocked`, plus `tasks.py note ID "blocked by …"` |
| {name} owns it | `tasks.py set ID owner={name}` |
| for {name}, {name} is waiting on it | `tasks.py set ID for={name}` |
| rename to … | `tasks.py set ID title="…"` |
| urgent / priority {P} | `tasks.py set ID pri=P1` (or the stated level) |
| anything else | `tasks.py note ID "…"` |

**Otherwise:** new tasks. Split the text into actions (one task per action), and fill each from the words using the defaults table in `core/tasks.md`:
- **project**: the one being discussed, or named; the workspace list if unclear. Ask only if it's genuinely torn between two active projects.
- **owner**: someone else's name as the doer sets owner (and usually `status:waiting`).
- **due**: date words, passed to the tool as said (`fri`, `next-mon`, `eom`, `12-20`).
- **pri**: only [client]'s explicit urgency words; a deadline or someone waiting is not urgency (`core/tasks.md`).
- **for**: who's waiting on it.

Check the list first (`tasks.py list --to …`). If a task already exists, update it instead of adding a twin. Then add them: one task with `python3 tools/tasks.py add`, several in one batch (`add-batch --file workspaces/.batch.json`, as in `core/tasks.md`).

## Output

One line per change, the way the tool printed it, shortened: `Added WEB-14: send Dana the pricing deck (due Fri, for Dana)`. A new date shows old → new; if the new date is earlier, say so: "moved earlier, not a slip". Then stop. No follow-up questions about fields that have defaults.

If the tool's line now shows `moved:2` or more, say so in one sentence, and offer to look at what's in the way (`accountability` skill). At `coaching: light`, skip it; `/marty-review` will raise it.
