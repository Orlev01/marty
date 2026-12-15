# Workspaces and Projects

How [client]'s work is organised on disk, and the lifecycle of each piece. Everything here lives under two folders, `me/` and `workspaces/`. They're [client]'s, saved with the rest of this Marty in its own private repository (Your Marty's repository, below). The Marty template never has a file in them, so its updates never touch them.

## The shape

```
me/                                   [client] across every workspace
  settings.md  values.md  north-star.md  me.md  decisions.md  open-threads.md
  weeks/                              <YYYY>-W<ww>.md: the week's plan and review, across all workspaces
  people/  ideas/  memory-pass.log
  analogy.md  skills/  templates/     optional: [client]'s own coaching frame, skills, and template overrides
workspaces/
  <ws>/                               a company, a client, [client]'s own business, or personal life
    workspace.md                      what it is, [client]'s role, key people, tools, reporting
    tasks.md                          tasks that belong to no project
    decisions.md  open-threads.md     workspace-level decisions and ongoing topics
    sources.md                        DMs, calendar, anything that spans its projects
    people/                           index.md + one profile per person
    meetings/                         notes from meetings that span projects (e.g. a 1:1 with a manager)
    reports/                          status reports for the workspace as a whole
    evidence/                         documents that span its projects, with a README.md manifest (when needed)
    projects/
      <p>/                            a piece of work with a goal and, eventually, an end
        project.md                    status, health, key, dates, goal, milestones, risks
        tasks.md                      one line per task
        decisions.md
        knowledge-map.md              index of workstreams and reference files
        sources/                      registry.md, state.md, pulled/ (for /marty-reconcile)
        workstreams/                  one narrative file per workstream, read on demand
        meetings/                     meeting notes (+ raw transcripts in transcripts/)
        operating-mode.md  artifacts/  reports/  stakeholders/  evidence/  config/  ideas/  _archive/
      _archive/                       closed projects
  _archive/                           workspaces [client] has left
```

**Lists are files; things with their own pages are folders.** A workspace or project keeps each list in one file (tasks, decisions, open threads, sources) next to its `workspace.md` or `project.md`. People, projects, meetings and workstreams each get a page of their own, so each kind has a folder. A project's `sources/` is a folder because `/marty-reconcile` keeps pulled snapshots and state beside the registry; a workspace only lists what's registered, so `sources.md` is one file.

Nothing in `me/` or `workspaces/` belongs to the product, so updates from the template never touch them. Their blank forms are in `tools/templates/`. A workspace can also be shared with other people's Martys (Team workspaces, below).

A new project starts with `project.md`, `tasks.md`, `decisions.md`, `knowledge-map.md`, and `sources/`. Everything from `workstreams/` down appears when it's needed (see `tools/templates/workspace/project/_README.md`).

[client]'s own additions live in `me/` too, so updates never touch them: their skills in `me/skills/` (registered in `me/skills/SKILLS.md`), and template overrides in `me/templates/`, at the same paths as `tools/templates/` (`tools/scaffold.py` uses an override when one exists).

## Your Marty's repository

Each Marty is its own git repository, holding the product and [client]'s data together. The Marty template is only where new versions come from.

- **Remotes.** The template is the remote `marty`, fetch-only (its push URL is disabled). [client]'s own private repository, if they have one, is `origin`: the backup, and how a second computer gets this Marty. `python3 tools/repo.py setup` arranges both (`--replace` points an existing origin elsewhere). It refuses an `origin` that's the template, a public GitHub repository, or one this computer can't reach; a host it can't check needs `--confirm-private`. Nothing is pushed until setup has run on that computer.
- **Saving.** `python3 tools/repo.py sync` commits everything changed, brings in what another computer pushed, and pushes. Marty runs it as `sync --auto` at session start and at `/marty-update`. Setting up an `origin` is [client]'s standing go for those pushes, and `repo_sync: off` in `me/settings.md` withdraws it. When two computers changed the same lines, the sync stops with both versions in the file: settle it with [client], then sync again. A file that can't be merged line by line (changed on one computer and deleted on the other, or not plain text) waits for [client]'s call: `python3 tools/repo.py resolve PATH` keeps this computer's, `--theirs` takes the other's, `--drop` lets it go. If the same task ID was given out on both, the sync says to run `python3 tools/tasks.py lint --fix`.
- **Updating.** `python3 tools/repo.py update --check` lists what's new in the template; `python3 tools/repo.py update` merges it once everything is saved. If [client] edited a product file that the template also changed, it stops with both versions in the file. That's why customisations live in `me/`.
- **Left out:** files that only make sense on one machine (locks, temporary files, the memory pass's log), and team workspaces, which are repositories of their own (each listed in `workspaces/.gitignore`, a file of [client]'s that their computers share).
- **Never saved as a bare link.** A symlinked `me/` or `workspaces/`, or a git repository inside them (an old backup, a code checkout), would be committed as a link with nothing behind it, so the sync refuses until it's fixed: move that `.git` folder aside, or move the folder out of Marty and register it with `/marty-sources`.
- Run git for this Marty only through `repo.py`, and for a team workspace only through `team.py`.

## Workspaces

A workspace is an ongoing area of [client]'s life that holds projects and has no end date: their employer, a client, their own business, or "personal". Most people have one. Add another when work genuinely separates: a second client, a side business, a board seat.

- **One workspace:** Marty never asks which one. Commands and the task tool default to it.
- **Several:** each one is a boundary. Never use one workspace's people, notes, or tasks in output meant for another (a report, a draft, meeting prep). The session brief and the week plan cover all of them because they're for [client] alone.
- **People belong to a workspace** (`workspaces/<ws>/people/`). Someone [client] works with in two workspaces gets a profile in each, so nothing crosses the boundary. `me/people/` is for someone tied to no single workspace (a mentor, a former manager).
- **Leaving a workspace** (a new job, a finished client; for a team workspace, see Team workspaces below) archives it: `/marty-close-project` each live project, then move the folder to `workspaces/_archive/<ws>/`. Lasting lessons are promoted to `me/` first.

## Team workspaces

A workspace several people share, each from their own Marty: co-founders, a small team. It keeps the usual layout, becomes its own git repository (everyone needs git and access to one private repository), and is cloned into each member's Marty at `workspaces/<ws>/`. Each member's own Marty repository leaves that folder out (`team.py` sees to it), so saving or updating a Marty never touches the team's data, and none of a member's own history goes into the team's. `/marty-team` sets one up, joins one, and checks in on teammates.

```
workspaces/<ws>/                      its own git repository, cloned by every member
  team.md                             `- jo: Jo Lee (J)` under Members (or Former members): handle, full name, ID letter
  workspace.md  decisions.md  open-threads.md  sources.md  people/  skills/     shared, one copy each
  tasks/<handle>.md                   each person's tasks that belong to no project
  projects/<p>/
    project.md                        `- lead: <handle>`: who keeps its goal and milestones current
    tasks/<handle>.md                 each person's tasks in the project
    meetings/{type}-{label}-{date}-{handle}.md                   filed once, by whoever files it first
```

The rules. The tools enforce them, because an instruction alone doesn't reliably hold. They stop mistakes between people who trust each other, not a determined teammate: anyone with the repository can rewrite it, and a change to `team.md` is flagged to everyone at their next sync.

- **You write only your own files**: your `tasks/<handle>.md` files, and the notes and reports you filed, whose names end in `-<your handle>` (`group-pricing-2026-12-14-dana.md`; a second one the same day is `…-2026-12-14-2-dana.md`). The one exception is a task you own that sits in someone else's file: you can tick it off, re-date it, or note it, and only its lines change. `tasks.py` refuses anything else, and `python3 tools/team.py sync` refuses to commit it (`team.py restore` undoes such a change). Never edit a teammate's file by hand: a refusal is the answer.
- **In the files, owners are handles.** A task with no owner belongs to the person whose file it's in. Keep saying "me" and teammates' names: `tasks.py` writes handles (`owner:jo`) and never writes `me`. A task you capture for a teammate stays in your own file with their handle, and your brief shows it as one you're waiting on. New IDs carry the writer's letter (`DAT-J12`), so two people never take the same one.
- **Everything else is shared, and edited in place in small edits**: `workspace.md`, decisions, open threads, workstreams, `knowledge-map.md`, client profiles, sources, evidence, team skills. Git merges edits to different lines. When two people change the same spot, `team.py sync` stops and shows both versions: keep both, or one when it's the same thing recorded twice. Each project's lead keeps its `project.md` current (goal, target, health, milestones); for a project [client] doesn't lead, propose those changes to its lead.
- **Each meeting is filed once.** `/marty-process-transcript` syncs first and checks the project's `meetings/`. If a teammate already filed the meeting, you add only your own tasks.
- **Nothing private goes in.** Everyone with the repository can read every file in it, whatever the file is called. Your `me/` stays outside it, and so do your profiles of teammates (in `me/people/`; `team.py sync` refuses one in the shared `people/`): a team workspace's `people/` holds clients and partners. Its `.gitignore` keeps raw transcripts, `ideas/`, and source state on each person's machine. The background memory pass never writes to a team workspace, because it reads private conversations.
- **Your own settings for the workspace** live in `me/workspaces/<ws>.md`, not in its shared files, because a teammate's Marty would read them as its own person's: your role and who you report to, the `report_to` for `/marty-report`, your calendar and DMs, and a coaching level for this workspace (in place of an `operating-mode.md` line). `team.py init` moves them there, and `join` starts the file.
- **When it syncs.** `python3 tools/team.py sync` runs at session start, after capturing or changing tasks there, after `/marty-process-transcript` files a meeting, and at `/marty-update`. It commits your changes, pulls, pushes, and says what teammates changed. It flags a change to anything that steers every member's Marty: a team skill, `team.md`, a `CLAUDE.md`, a project's `config/` or `operating-mode.md`. Setting up or joining a team workspace is [client]'s standing go for it to push. It commits every file in the folder, so nothing goes there [client] wouldn't show the team. Run git in the folder only through `team.py`.
- **Your other computers.** Once a workspace becomes a team workspace, it leaves your Marty's repository on every computer of yours: the next `repo.py sync` on another one takes its old copy out and says so, keeping on disk any edits there that hadn't been synced. Run `/marty-team join` on that computer; it moves the old copy to `me/_left-behind/<ws>-<date>/`, to redo those edits in the team workspace and then delete. If the other computer had already pushed edits to the workspace before the change reached it, the sync here keeps its versions in `me/_left-behind/<ws>-<date>-other-computer/` for the same.
- **Team skills** live in the workspace's `skills/`, listed in `skills/SKILLS.md`, and apply only to that workspace's work.
- **Folder sources are per machine.** A folder one person registers is a path on their computer, so it shows as missing for everyone else. Share material as links, or in the repository.
- **Closing a team project** is its lead's call. Each member settles their own open tasks (done, dropped, or moved), then the lead archives the folder, which `team.py sync` accepts.
- **Leaving the team.** Move or hand over your open tasks, move your line in `team.md` from Members to Former members, sync, then delete your copy of the folder. Never close the team's projects on the way out. Once someone is under Former members, any member may reassign or move the tasks left in their files (`tasks.py set ID owner=<handle>`, `tasks.py move`). A file of anyone `team.md` doesn't list stays untouchable, and a line in `team.md` that doesn't read stops every write until it's fixed.

## Projects

A project is work with a goal: a launch, a hire, a migration, a book. Create one with `/marty-new-project {name}`. It's active immediately, with defaults for everything (owner [client], health on track, no target date). The goal is one sentence, and even that can wait: `/marty-review` asks once for a missing goal or success criteria, at most once a month per project.

**Header fields** (top of `project.md`, `- key: value` lines the task tool reads):

| Field | Values | Default |
|-------|--------|---------|
| `status` | active · paused · done | active |
| `health` | on track · at risk · off track | on track |
| `owner` | me, or a name | me |
| `lead` | in a team workspace, instead of `owner`: the member's handle | whoever created it |
| `key` | 1–10 capitals or digits, starting with a letter, unique across all workspaces (archived ones included): the task-ID prefix | picked by `scaffold.py` (same rule as `tasks.py key "{Name}"`) |
| `started` | date | creation day |
| `target` | date or none | none |

Session start loads every `active` project, or with more than three, only the ones in play (`core/session-start.md`). `paused` projects keep their files; the brief names them on one `paused:` line and lists none of their tasks until resumed.

**Milestones** live in the `project.md` table (`M1`, `M2`… with target date and status `planned | in progress | done | dropped`). Tasks link to them with `ms:M2`. `/marty-roadmap` maintains them; the brief flags the next one and any that are late.

**Health** is [client]'s call, proposed by Marty: at the weekly review, or when overdue tasks, a late milestone, or a blocker say the label is wrong.

**The coaching check** (kill criteria and payoff, at the bottom of `project.md`) is optional. Marty offers it when the project starts and again when it drifts, and runs it with `commitment-framing` when [client] says yes.

## Workstreams

Big projects have parallel strands of work: "pricing", "the vendor migration", "hiring the lead". Each gets a file in `workstreams/` (from `tools/templates/workspace/project/workstreams/workstream.md`): a current-state paragraph at the top, then a dated log. The project's `knowledge-map.md` indexes them with trigger words. Session start reads only the index, and a workstream file is read when the conversation enters it.

Tasks for a workstream carry `ws:<file-name>`. Decisions stay in `decisions.md`, with the workstream log pointing to them. Meetings stay in `meetings/`, with the log linking them. A workstream closes when its work is done: its file moves to `_archive/workstreams/` and its knowledge-map row moves to the **Closed** table with a one-line outcome.

Small projects don't need workstreams. Tasks, decisions, and meeting notes are enough.

## Threads vs projects

`open-threads.md` (in `me/` and each workspace) holds ongoing topics that aren't projects: a career question, a relationship being worked on, a reorg. When a thread acquires a goal, success criteria, and an arc, it graduates: `/marty-new-project`, then a pointer from the thread to the project and the thread closes.

## Meetings

`/marty-process-transcript` turns a meeting into a note, `meetings/{type}-{label}-{date}.md`, in the project it belongs to, or in the workspace's `meetings/` when it spans projects (a 1:1 with a manager). It saves the raw transcript beside the note in `meetings/transcripts/` (same base name), captures every action as a task with `src:` pointing at the note, logs decisions, and updates workstreams (or, for a workspace meeting, threads) and people. A meeting is an event, never a workstream or thread of its own. A conversation with another Claude session counts as one: a note in `meetings/agent-{topic}-{date}.md` (what was asked, what came back, what was decided), with tasks and decisions captured the usual way. So does a handoff from an agent elsewhere (a claude.ai chat, another tool): its documents are filed as evidence (below), and the note records what was decided and what's next. `/marty-process-transcript` takes the record of a conversation (a transcript, or notes or a summary of one); a prepared document (a plan, a brief, a spec) is filed as evidence instead.

## Sources and evidence

- `sources/registry.md`: everything outside the project folder that it draws context from.
  - **Connected apps** (a Slack channel, a Notion page, a Google Doc, a repo, a tracker), reached through Claude Code's connectors: `/marty-reconcile` pulls them, snapshots to `sources/pulled/`, and proposes task and decision updates. Session start flags sources more than 48 hours stale.
  - **Local folders** (`type: folder`): any directory on this machine (an app's code, a data dump, a research folder), with `what` (what's in it) and `use-when` (the topics that should send Marty there). They stay where they are; nothing is copied. When the conversation touches a folder's `use-when` topics, Marty runs `python3 tools/sources.py peek <name>` (README, layout, newest files) and then reads only what bears on the question. With `watch: yes`, `/marty-reconcile` also reports new and changed files (`sources.py changes`). Register with `/marty-sources`.
  - **Links** (`type: link`): a web address with `name`, `what`, and `use-when` (a claude.ai document or artifact, a Figma file, a page). Never pulled or watched: when the conversation touches its topics, Marty opens it with a tool that can read it, or says it can't and asks. Register with `/marty-sources`.
  - Claude Code asks before reading outside the Marty folder. `/marty-sources check` lists registered folders it can't read yet, with the `additionalDirectories` setting that lets it, applied only with [client]'s OK.
- `evidence/`: documents copied in from outside (decks, contracts, exports, a handoff from another agent, a prototype), with a `README.md` manifest: one line per file or folder saying what it is, where it came from, and when to read it. Files that arrive together keep their own dated folder (`evidence/handoff-2026-11-30/`). Session start reads the manifest only; a document is read when [client] asks or agrees. Filing a document also files what it settles: decisions [client] made or accepted go to `decisions.md`, commitments to `tasks.md`, open questions to `project.md` (for a workspace's `evidence/`: its `decisions.md`, `tasks.md`, and `open-threads.md`), and anyone new to `people/`. A plan or recommendation [client] hasn't agreed to is not yet a decision or a task (`core/tasks.md`, Capture rules): list its steps for [client] to pick from, or keep them as open questions. A filed document is a record: never edit it, and note corrections in the manifest. Copy a document in when it's a fixed reference; register a folder instead when the material is large or keeps changing. Anything copied in stays in this Marty's repository history, so register a folder for a file over about 50 MB (GitHub refuses files over 100 MB).
- A workstream's `knowledge-map.md` row can point straight at a registered folder (or a file inside one) in its **Read first** / **Also check** columns, when that folder is the material for that workstream.
- Workspace-wide sources (DMs, calendar, folders and links shared across projects) live in the workspace's `sources.md`, and documents that span its projects (a market study, a company brief) in its own `evidence/`.

## Weeks and reports

- **One week file per person, not per workspace**, because capacity is [client]'s, however many workspaces there are. `/marty-plan` writes `me/weeks/<YYYY>-W<ww>.md` (from `tools/templates/profile/weeks/week.md`): the week's focus and priorities, with one section per workspace when there are several and one cap of 3–5 priorities across all of them. `/marty-review` adds the review: done against plan, what slipped, health, the pattern, next week's adjustment.
- **Weekends.** On Saturday or Sunday, `/marty-plan` plans the coming week. `/marty-review` reviews the most recent week that has a plan and no review yet, so a Monday-morning review of last week works.
- `/marty-report` reads only its own workspace's section of the week file, and saves each report to the project's (or workspace's) `reports/` folder, so the next one knows what was already said.

## Lifecycle

1. **Active**: created by `/marty-new-project`; in the brief; tasks flowing.
2. **Paused**: `status: paused`. Named on the brief's `paused:` line only, files intact. Resume by setting `active`.
3. **Done**: `/marty-close-project` runs the close-out below and moves the folder to `projects/_archive/<p>/`.

## Close-out

When a project ends (delivered, killed, or abandoned), `/marty-close-project` runs this protocol (in a team workspace, see Closing a team project above):

1. **Reflect.** What happened against the goal, success criteria, and milestones? Confirm the framing with [client].
2. **Open tasks.** Each one is done, dropped with a reason, or moved to where it now belongs (`tasks.py move`). Nothing open is archived.
3. **Behavioural learnings.** Patterns from the project (what slipped, what [client] did well, decisions under pressure) go to `me/me.md`, dated and referencing the project.
4. **Promote decisions** with lasting relevance to the workspace's `decisions.md` (or `me/decisions.md` for career-level ones).
5. **Promote threads** that outlive the project to the workspace's `open-threads.md`.
6. **Promote people.** Anyone in `stakeholders/` who's now an ongoing relationship moves to the workspace's `people/`.
7. **Archive.** Set `status: done`, then move the folder to `workspaces/<ws>/projects/_archive/<p>/`.
8. **Confirm** what was promoted, moved, and archived.
