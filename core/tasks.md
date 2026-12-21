# Tasks

Tasks are how Marty keeps [client]'s work moving. Every commitment, follow-up, or "someone needs to…" becomes one line in a `tasks.md`, captured the moment it's said, with defaults filling everything [client] didn't say. Never interrupt to fill in a form.

## Where tasks live

- `workspaces/<ws>/projects/<p>/tasks.md`: the project's tasks.
- `workspaces/<ws>/tasks.md`: the workspace's own list, for anything that belongs to no project (admin, one-off asks, follow-ups from a 1:1).
- In a team workspace (one with a `team.md`), each person has their own file instead: `tasks/<handle>.md`, in the workspace and in each project. See In a team workspace, below.

A task is an action. Its context lives elsewhere: the story of a workstream in `workstreams/`, the reasoning in `decisions.md`, the meeting in `meetings/`. Tasks point at those (`ws:`, `src:`); they never copy them.

## The line

```
- [ ] WEB-12 Send pricing deck to Dana pri:P1 due:2026-12-18 for:Dana added:2026-12-11
```

Only the title is required. Fields go after the title as `key:value` (no spaces in values: `owner:dana-reyes`). Indented lines under a task are its notes and sub-steps, and move with it. `- [x]` means closed: done, or dropped when it carries `status:dropped`. Open tasks sit under `## Open`, closed ones under `## Done`.

| Field | Default when omitted | Fill it from what was said |
|-------|---------------------|----------------------------|
| project | the workspace's own list | the project being discussed (its knowledge-map trigger words) |
| `owner` | me ([client]) | "Dana will send it" → `owner:Dana` |
| `status` | to do | "working on it" → `doing` · "waiting on Sam" → `owner:Sam status:waiting` · "stuck on" → `blocked` |
| `pri` | `task_default_priority` in `me/settings.md` (P2) | only these words: "urgent", "ASAP", "today" → P1 · "blocking" or "blocker" (it holds others up) → P0 · "someday", "low priority", "nice to have" → P3 |
| `due` | none | "by Friday" → `fri` · "next week" → `next-mon` · "end of month" → `eom` (the tool resolves these) |
| `for` | none | who is waiting on it: "send the deck to Dana" → `for:Dana` |
| `ws` | none | the workstream it advances (file name in `workstreams/`, without `.md`) |
| `ms` | none | the milestone it delivers (`M2`, from `project.md`) |
| `src` | none | where it came from: a meeting file name, `chat-2026-12-11`, a doc |
| `link` | none | the matching item in the team's tracker (Jira, Linear, Asana, GitHub) |
| ID, `added`, `touched`, `moved`, `done` | set by the tool | never invent these |

**Priority is never inferred.** A date, a promise, someone waiting, or how important a task sounds is not urgency: it goes in `due` or `for`, and `pri` stays at the default. Set `pri` only when [client] used one of the words above. Making a task one of the week's priorities is a line in the week plan, not a `pri` change.

**People.** [client] is always `me`: never write their name in `owner` or `for`. Name anyone else the way the workspace's `people/` knows them: a first name when it's unique there, the profile's slug (`dana-reyes`) when two people share it. In a team workspace the tool turns `me` and teammates' names into handles (below).

**Dates.** A weekday word means the next one after today (`fri` on a Friday is a week away), so "by Friday" said on a Friday is `today`. `next-mon` is Monday of next week (on a weekend, the coming Monday). `eow` is this week's Friday (on a weekend, the next one).

Defaults are not guesses to confirm. Write the task, say it in one line ("Added WEB-14: send deck to Dana, due Fri"), and move on. [client] corrects in a word if needed.

## In a team workspace

Several people's Martys share the workspace (`core/project-structure.md`, Team workspaces). Anyone may change any task, and `tasks.py` keeps new ones from colliding:

- **Your new tasks go in your own file**, `tasks/<your handle>.md`. `add` always writes there, so `--to` names the project as usual.
- **Owners are handles.** A task with no owner belongs to the person whose file it's in. Say `--owner Jo` or `--owner me` as usual; the tool writes `owner:jo-lee`, or leaves the owner out in your own file. A task you capture for a teammate stays in your file with their handle, and your brief shows it as one you're waiting on.
- **IDs are plain** (`DAT-16`), as in any workspace. If two people take the same number before syncing, `team.py sync` renumbers the one that wasn't shared yet and says so: use the new ID from then on. (IDs from before v4 may carry a letter, `DAT-J3`; they still work.)
- **Any task can be changed, in any file.** Tick it off, re-date it, note it, reassign it, drop it, or move it, and it changes in place, in whichever file it's in. `lint --fix` and `archive` touch only your own files, and `brief` numbers only your own new lines.
- **Git records who changed what.** Sync tells you which of your tasks (ones you own, or in your files) a teammate changed.
- **Your brief is your work**: what you own, what's in your files, and what someone owes you. Each teammate gets one line: open tasks, overdue, what they're doing, and their last update (the newest date on a task in their files, as of your last sync). For their whole list: `python3 tools/tasks.py list --owner jo-lee --workspace <ws>` (a handle or a name). `--owner others` lists only what you're waiting on: teammates' tasks in your files, or for you.
- **Sync** after capturing or changing tasks in a team workspace: `python3 tools/team.py sync` (or `python3 tools/repo.py sync`, which syncs everything), so teammates see them (when else it runs: `core/project-structure.md`, Team workspaces).

## Capture rules

- **Capture on the spot.** A commitment by [client] ("I'll send it"), to [client] ("Sam will review"), or a need with an owner ("we need the logo by Friday") becomes a task when it's said, not at the end of the session.
- **Ask only when the project is genuinely ambiguous** between two active projects. Otherwise use the one being discussed, or the workspace list.
- **One task, one action.** "Prep and run the workshop" is two tasks if the steps happen on different days.
- **Don't capture** ideas, options under discussion, or plans not yet agreed. They're conversation until someone commits.
- **Others' tasks matter too.** What [client] is waiting on is a task owned by that person. It drives "waiting on" lists and meeting prep.
- **Check before adding.** If the task already exists, update it (`set`, `note`) instead of adding a twin.

## Changing tasks

Use the tool. It assigns IDs, resolves dates, keeps the file tidy, and costs no model tokens:

```
python3 tools/tasks.py add --to website-refresh "Send pricing deck to Dana" --due fri --for Dana
python3 tools/tasks.py add-batch --file workspaces/.batch.json   # several at once (see below)
python3 tools/tasks.py done WEB-12 WEB-14
python3 tools/tasks.py set WEB-12 due=next-mon status=doing
python3 tools/tasks.py drop WEB-9 --reason "superseded by the new brief"
python3 tools/tasks.py note WEB-12 "Dana wants EU numbers split out"
python3 tools/tasks.py move ACM-3 --to website-refresh
python3 tools/tasks.py person dana --workspace acme
python3 tools/tasks.py brief | list | week | milestones | projects | lint
```

**Several tasks at once** (a meeting, a brain dump): write the JSON array to `workspaces/.batch.json` with your agent's file tool, then run `python3 tools/tasks.py add-batch --file workspaces/.batch.json`. One call, no shell quoting to get wrong, and the tool deletes the `.batch` file once applied. Each item is `{"to": "...", "title": "...", "due": "fri", "owner": "Sam", "status": "waiting", "pri": "P1", "for": "Dana", "ws": "...", "ms": "M2", "src": "...", "note": "..."}`, and only `title` is required. The whole batch is validated before anything is written.

`--to` takes `ws/project`, a project slug, a workspace slug, or `ws/` for the workspace list. With one workspace it can be omitted. Editing a `tasks.md` by hand is fine too. Keep the line format, and run `python3 tools/tasks.py lint --fix` afterwards to assign missing IDs and re-file closed tasks (in a team workspace it does that only in your own files, so add new lines only to your own `tasks/<handle>.md`).

**Re-dating.** Moving a task's due date later increments `moved`. That's deliberate: it's one of the coaching signals below. Moving it earlier doesn't count; say so in the confirmation ("moved earlier, not a slip").

**Moving** a task to another list gives it the next ID there and leaves a one-line tombstone under the old list's `## Done` (`- moved ACM-3 → WEB-15 (2026-12-14)`), so the old ID still says where the task went.

## Signals Marty coaches from

This table is the one place that says which signal pulls which skill; other files point here. The brief computes the rows that show in the brief. Marty spots the rest itself, from `decisions.md` **Deferred** lines, the milestone table, and the week file, in conversation or at `/marty-review`. Name the pattern with the specifics (IDs, dates), then pull the skill. One instruction, not five. At `coaching: light`, see Coaching Level in `core/coaching-posture.md`.

| Signal | Where it shows | Skill |
|--------|----------------|-------|
| A task re-dated twice or more (`moved:2` and up) | brief | `accountability`; if [client] is avoiding it rather than blocked, `action-and-ownership` |
| Far more added than done, or three or more P0s open | brief | `strategy-and-leverage` |
| The week closed well under plan | week file, `/marty-review` | `strategy-and-leverage` if the plan was overloaded; `accountability` if the misses went unflagged |
| A task `for:` someone, untouched past `stale_days` | brief | `hard-conversation-prep` if it's a conversation being avoided; `stakeholder-operating-contract` if the relationship has drifted |
| A decision with two or more **Deferred** lines | `decisions.md` | `action-and-ownership`; once a choice is on the table, `commitment-framing` |
| A milestone LATE, or re-dated twice | brief (LATE), `decisions.md` (each re-date is an entry) | `commitment-framing`: re-run the coaching check; do the kill criteria fire? |
| Busy on small tasks while no milestone moves | week file and milestones, `/marty-review` | `strategy-and-leverage`; `technical-vs-strategic-watch` only when the small tasks are technical work standing in for a strategic call |

**Work, not coaching:** waiting on someone past `waiting_nudge_days` (the brief marks it `nudge?`) → offer to draft the nudge (`message-drafting`), at any coaching level.

Patterns seen twice or more (across sessions or reviews) go to `me/me.md` as behavioural observations. That's how the coaching compounds.

## Lifecycle

- **IDs never repeat.** Moves leave a tombstone, archived tasks still count, and a key is never reissued, even after its project or workspace is archived.
- Done tasks stay under `## Done` for context. `/marty-thread-review` runs `tasks.py archive` to move ones closed more than 30 days ago into `_archive/tasks-done.md` (in a team workspace, `_archive/tasks-done-<handle>.md`, your own tasks only).
- A task that no longer matters is dropped with a reason, never deleted. The record of what was abandoned is coaching evidence.
- The background memory pass (`memory_mode: auto`; Claude Code only) may add tasks it heard committed to, as new open lines without an ID; the next `tasks.py` run (the brief, or any change) gives them one. It can't complete, change, hide, or drop a task (`core/memory.md`). Its additions show up in the brief like any other task.
- `tasks.py` locks each write, so parallel sessions and the memory pass never overwrite each other's changes.
