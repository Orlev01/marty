# Workspaces and Projects

How [client]'s work is organised on disk, and the lifecycle of each piece. Everything here lives under two folders, `me/` and `workspaces/`. They're [client]'s data, kept apart from the app around them: each saves to a private repository of its own, or stays on this computer (Where your data saves, below). The Marty template never has a file in them, so its updates never touch them.

## The shape

```
me/                                   [client] across every workspace
  settings.md  values.md  north-star.md  me.md  decisions.md  open-threads.md
  weeks/                              <YYYY>-W<ww>.md: the week's plan and review, across all workspaces
  people/  ideas/  memory-pass.log
  workspaces/<ws>.md                  [client]'s own settings for a workspace, and its `- repo:` line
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

## Where your data saves

The Marty folder is the app: a clone of the public Marty template that nobody saves to. Its `.gitignore` leaves out `me/` and `workspaces/`, so the app's repository never holds anyone's data. Each data folder saves to a place of its own:

- **The app** (everything outside `me/` and `workspaces/`) comes from the template, and `python3 tools/repo.py update` moves it to the latest version.
- **`me/`** can be its own private repository: the backup, and how a second computer gets it. `python3 tools/repo.py setup --me URL`.
- **A team workspace** (it has a `team.md`) is a repository shared with teammates (Team workspaces, below).
- **Any other workspace** can have a private repository of its own (`python3 tools/repo.py setup --workspace WS URL`), or stay on this computer.

No repository sits inside another one, so each folder saves to exactly one place.

- **Setting up.** `setup` shows the plan, and the same command with `--apply` does it. URL is a completely empty private repository of [client]'s. Setup refuses the template, a public GitHub repository, and one this computer can't reach; for a host it can't check, `--confirm-private` records [client]'s word. It also makes sure the app can never push to the template.
- **The `- repo:` lines.** `me/workspaces/<ws>.md` holds a `- repo: URL` line for each workspace that has a repository, written by `setup`, `team.py remote`, and `team.py join`. That list is how a second computer finds everything.
- **One sync.** `python3 tools/repo.py sync` saves everything in one command: `me/`, every private workspace repository, and every team workspace. For each, it commits what changed, brings in what another computer (or a teammate) pushed, and pushes. Marty runs it as `sync --auto` at session start and at `/marty-update`. Setting up a repository is [client]'s standing go for those pushes; `repo_sync: off` in `me/settings.md` withdraws it for `me/` and private workspaces (team workspaces still sync). When two computers changed the same lines, the sync stops with both versions in the file: settle it with [client], then sync again. A file that can't be merged line by line (changed on one computer and deleted on the other, or not plain text) waits for [client]'s call: `python3 tools/repo.py resolve PATH` keeps this computer's, `--theirs` takes the other's, `--drop` lets it go. `python3 tools/repo.py status` shows where each folder saves and what isn't saved yet.
- **Updating replaces, never merges.** `python3 tools/repo.py update --check` lists what's new in the template; `update` moves the app to it. If [client] edited a product file, the update first copies their version to `me/_product-edits/<date>/` and restores the original, so nothing is lost. Move what's worth keeping into `me/` (a skill of [client]'s own, a template override): that's where customisations live.
- **A second computer.** Clone the template into a fresh folder, then run `python3 tools/repo.py restore ME_URL`: it fetches `me/`, then every workspace its `- repo:` lines list, team workspaces included. Then `python3 tools/repo.py sync`. Run `/marty-update` before switching computers, so the other one gets everything.
- **An older Marty** (from before the app and the data were kept apart) saved the product and [client]'s data in one repository, so `update` refuses it and says why. Clone the template into a fresh folder beside it, and there run `python3 tools/repo.py adopt OLD_FOLDER`, then the same with `--apply`. It copies `me/` and `workspaces/` across (team workspaces keep their own git history) and leaves the old folder as it was, as the backup. Then `setup --me` with a new, empty private repository; the old repository stays as an archive. A Marty from before workspaces then also needs `python3 tools/migrate.py` (README, Updating).
- **Left on each computer:** locks, temporary files, source state, the memory pass's log, and the agent's own settings for this computer (in Claude Code, `.claude/settings.local.json`).
- Run git for `me/` and a private workspace only through `repo.py`, and for a team workspace only through `team.py`.

## Workspaces

A workspace is an ongoing area of [client]'s life that holds projects and has no end date: their employer, a client, their own business, or "personal". Most people have one. Add another when work genuinely separates: a second client, a side business, a board seat.

- **One workspace:** Marty never asks which one. Commands and the task tool default to it.
- **Several:** each one is a boundary. Never use one workspace's people, notes, or tasks in output meant for another (a report, a draft, meeting prep). The session brief and the week plan cover all of them because they're for [client] alone.
- **People belong to a workspace** (`workspaces/<ws>/people/`). Someone [client] works with in two workspaces gets a profile in each, so nothing crosses the boundary. `me/people/` is for someone tied to no single workspace (a mentor, a former manager).
- **Leaving a workspace** (a new job, a finished client; for a team workspace, see Team workspaces below) archives it: `/marty-close-project` each live project, then move the folder to `workspaces/_archive/<ws>/`. Lasting lessons are promoted to `me/` first. If the workspace has a repository of its own, sync it before the move, then delete the `- repo:` line in `me/workspaces/<ws>.md`, so another computer doesn't fetch it again.

## Team workspaces

A workspace several people share, each from their own Marty: co-founders, a small team. It keeps the usual layout, becomes its own git repository (everyone needs git and access to one private repository), and is cloned into each member's Marty at `workspaces/<ws>/`. The app's repository leaves `workspaces/` out, so updating Marty never touches the team's data, and nothing from a member's `me/` goes into it. `/marty-team` sets one up, joins one, and checks in on teammates.

```
workspaces/<ws>/                      its own git repository, cloned by every member
  team.md                             `- Jo Lee` under Members (or Former members): known as jo-lee, the slug of their name;
                                      `## Settings`: the workspace's name, and whether raw transcripts are shared
  workspace.md  decisions.md  open-threads.md  sources.md  people/  skills/     shared, one copy each
  tasks/<handle>.md                   each person's tasks that belong to no project
  projects/<p>/
    project.md                        `- lead: <handle>`: who keeps its goal and milestones current
    tasks/<handle>.md                 each person's tasks in the project
    meetings/{type}-{label}-{date}-{handle}.md                   filed once, by whoever files it first
```

The rules. Every member may change anything in the workspace, and git records who changed what. The tools hold the few rules that keep people from colliding and keep private things out, because an instruction alone doesn't reliably hold. They catch mistakes between people who trust each other, not a determined teammate: anyone with the repository can rewrite it, and a change to `team.md` is flagged to everyone at their next sync.

- **Anyone may change any task where it stands**: tick it off, re-date it, note it, reassign it, drop it, or move it, with `tasks.py`, in whichever file it's in. Only that task's lines change.
- **Your new tasks go in your own file**, `tasks/<your handle>.md`, in the workspace and in each project, so two people never add to the same list. IDs are plain (`DAT-12`). If two people take the same number before syncing, `team.py sync` gives the one that wasn't shared yet the next free number, notes the old one under it, and says so. `lint --fix` and `archive` touch only your own files, so no one's Marty re-files someone else's list.
- **In the files, owners are handles.** A task with no owner belongs to the person whose file it's in. Keep saying "me" and teammates' names: `tasks.py` writes handles (`owner:jo-lee`) and never writes `me`. A task you capture for a teammate stays in your own file with their handle, and your brief shows it as one you're waiting on.
- **Notes and reports carry their author's handle** at the end of the name (`group-pricing-2026-12-14-dana.md`; a second one the same day is `…-2026-12-14-2-dana.md`), so two people never file under the same name.
- **Everything else is shared, and edited in place in small edits**: `workspace.md`, decisions, open threads, workstreams, `knowledge-map.md`, client profiles, sources, evidence, team skills. Each project's lead keeps its `project.md` current (goal, target, health, milestones); for a project [client] doesn't lead, propose those changes to its lead.
- **Merging, entry by entry.** Git merges task lists task by task and `decisions.md` entry by entry (through a merge driver `team.py` sets up), and other files line by line. So two people changing different tasks or different decisions never conflict. Only two different edits to the same task, the same decision, or the same lines do: `team.py sync` then stops and shows both versions. Keep both, or one when it's the same thing recorded twice. A file that can't be merged line by line (deleted on one side, or not plain text) waits for [client]'s call: `python3 tools/team.py resolve WS PATH` keeps [client]'s, `--theirs` takes the teammate's, `--drop` lets it go.
- **Sync refuses only three things**: a shared `tasks.md` (tasks go in `tasks/<handle>.md`), an ID used twice, and a profile of a teammate in the shared `people/` (it belongs in `me/people/`). Fix it the way sync says, or undo the change with `python3 tools/team.py restore WS PATH`, then sync again.
- **Sync names your tasks a teammate changed**: any task you own, or in your files, that someone else ticked off, re-dated, reassigned, dropped, or noted since your last sync. Marty mentions the ones that matter now.
- **Each meeting is filed once.** `/marty-process-transcript` syncs first and checks the project's `meetings/`. If a teammate already filed the meeting, you add only your own tasks.
- **Nothing private goes in.** Everyone with the repository can read every file in it, whatever the file is called. Your `me/` stays outside it, and so do your profiles of teammates (in `me/people/`): a team workspace's `people/` holds clients and partners. Its `.gitignore` keeps `ideas/` and source state on each person's computer, and raw transcripts too unless the team shares them (below). The background memory pass never writes to a team workspace, because it reads private conversations.
- **Raw transcripts are local or shared**, as the team chooses: `- transcripts: local` or `- transcripts: shared` under `## Settings` in `team.md`. Local is the default: the `.gitignore` line `**/meetings/transcripts/` keeps each raw transcript on the computer that filed it, and teammates get the meeting note, not the raw words. Shared commits transcripts for everyone, so each person files and processes their own meetings, and teammates can read the raw words. Nothing puts the `.gitignore` line back in a shared workspace, and a `.gitignore` with that line taken out by hand counts as shared. `python3 tools/team.py settings WS --transcripts shared` (or `local`) changes it for everyone at their next sync. Switching to shared also commits the transcripts each member already has in the workspace, once the change reaches them, so check them first. Switching back to local keeps the transcripts already in the repository there, and leaves new ones on each computer.
- **Your own settings for the workspace** live in `me/workspaces/<ws>.md`, not in its shared files, because a teammate's Marty would read them as its own person's: your role and who you report to, the `report_to` for `/marty-report`, your calendar and DMs, and a coaching level for this workspace (in place of an `operating-mode.md` line). `team.py init` moves them there, and `join` starts the file, with the `- repo:` line your other computers fetch it by.
- **Setting one up.** `python3 tools/team.py init WS --member "First Last" …` (everyone, you included; add `--transcripts shared` to share raw transcripts) shows the plan, and `--apply` does it. It turns the names in every task's `owner:` and `for:` into members' handles, open or closed, archives included: first names, full names, slugs of profiles in the workspace's `people/`, and `me` (you as owner in your own list is left blank). The plan lists any value it can't match, such as a client, which stays as it is; fix any that's a teammate written another way. It writes `team.md` with `## Settings`: `- workspace: WS`, the folder name teammates join as, and the transcripts setting. It refuses a workspace that already has git history (a private repository of its own, say), because every past version would be shared: move its `.git` folder somewhere private first. Then `team.py remote WS URL` points it at the team's empty private repository, and each teammate runs `/marty-team join <url> <ws>`.
- **Joining.** `/marty-team join <url> <ws>` runs `python3 tools/team.py join <url> <ws>`, which clones the workspace into `workspaces/<ws>/`. Give the name every time. Without it, `join` uses the name `team.md` records, and with none recorded it refuses and asks for one. It never guesses from the repository's name, which may differ (a repository called `marty` can hold the acme workspace). `python3 tools/team.py settings WS` records the name in a `team.md` that lacks it.
- **Joining with your own copy of the work.** If you tracked this work in a workspace of the same name before joining, `join` refuses that folder. `python3 tools/team.py set-aside <ws>` shows the plan, and `--apply` renames your folder to `<ws>-old` and gives its keys, and every ID in it, a letter O on the end (`ACM-12` becomes `ACMO-12`), so nothing clashes with the team's. Then join, and move each open task across with `tasks.py move` (it gets a new ID in the team workspace and leaves a tombstone behind). Merge client and partner profiles into the team's `people/`, and keep profiles of teammates in `me/people/`. Move anything else worth keeping by hand, archive `workspaces/<ws>-old/` to `workspaces/_archive/`, and sync. `/marty-team` (join) walks through it.
- **When it syncs.** At session start, `python3 tools/repo.py sync --auto` syncs every team workspace along with `me/`. `python3 tools/team.py sync [WS]` syncs just the team workspaces (or one): after capturing or changing tasks there, after `/marty-process-transcript` files a meeting, and at `/marty-update`. It commits your changes, pulls, pushes, and says what teammates changed. It flags a change to anything that steers every member's Marty: a team skill, `team.md`, an agent instructions file (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`), a project's `config/` or `operating-mode.md`. Setting up or joining a team workspace is [client]'s standing go for it to push. It commits every file in the folder, so nothing goes there [client] wouldn't show the team. Run git in the folder only through `team.py`.
- **Your other computers.** On a new one, `python3 tools/repo.py restore` fetches team workspaces too, from the `- repo:` lines in `me/workspaces/`. On one that already runs Marty, `/marty-team join <url> <ws>` there. If that computer still has its own copy of the workspace from before it was shared, `join` moves it to `me/_left-behind/<ws>-<date>/` when an older Marty had marked it as a team workspace. Any other folder of that name stops `join`: set it aside with `team.py set-aside`, as above, then join. Either way, the team already has that copy's tasks, so don't move them across: redo any edits the team's copy lacks, then delete the old one. With local transcripts, a raw transcript stays on the computer that filed it: your other computers get the meeting note, not the raw words.
- **Sharing one project with someone outside the team** (a contractor, a client). GitHub grants access per repository, not per folder, so anyone invited to the workspace sees all of it. `python3 tools/team.py share-project WS/PROJECT --as NEWWS --member "First Last" …` moves the project into a team workspace of its own, with just the people who should see it, you included: it shows the plan, and `--apply` does it. The old workspace's `workspace.md` notes where the project went (if that workspace is a team one, its next sync takes the project out for everyone there). Then give the new workspace its own empty private repository with `team.py remote`, and each member joins it by its name (`/marty-team join <url> NEWWS`).
- **Connectors.** The workspace's `sources.md` lists, under `## Connectors`, the tools its work lives in (`python3 tools/sources.py connector-add NAME --workspace WS --url … --what …`). Each person connects them in their own agent, signed in as themselves, so each Marty sees only what its person may see; `python3 tools/sources.py connectors` shows what this computer's agent is missing and how to add it. Tools only you use (your calendar) are listed in `me/connectors.md`.
- **Team skills** live in the workspace's `skills/`, listed in `skills/SKILLS.md`, and apply only to that workspace's work.
- **Folder sources are per machine.** A folder one person registers is a path on their computer, so it shows as missing for everyone else. Share material as links, or in the repository.
- **Closing a team project** is its lead's call. Each member settles their own open tasks (done, dropped, or moved), then the lead archives the folder.
- **Leaving the team.** Move or hand over your open tasks, move your line in `team.md` from Members to Former members, sync, then delete your copy of the folder and its `- repo:` line in `me/workspaces/<ws>.md`. Deleting the folder deletes what only your computer had: `ideas/`, and your raw transcripts when the team keeps them local, so copy out any you want first. Shared transcripts stay with the team. Never close the team's projects on the way out. A former member's line stays, so their files and IDs still read, and any member may reassign or move the tasks left in their files (`tasks.py set ID owner=<handle>`, `tasks.py move`). A line in `team.md` that doesn't read stops every write until it's fixed.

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

`/marty-process-transcript` turns a meeting into a note, `meetings/{type}-{label}-{date}.md`, in the project it belongs to, or in the workspace's `meetings/` when it spans projects (a 1:1 with a manager). It saves the raw transcript beside the note in `meetings/transcripts/` (same base name), captures every action as a task with `src:` pointing at the note, logs decisions, and updates workstreams (or, for a workspace meeting, threads) and people. A meeting is an event, never a workstream or thread of its own. A conversation with another agent session counts as one: a note in `meetings/agent-{topic}-{date}.md` (what was asked, what came back, what was decided), with tasks and decisions captured the usual way. So does a handoff from an agent elsewhere (a claude.ai chat, another tool): its documents are filed as evidence (below), and the note records what was decided and what's next. `/marty-process-transcript` takes the record of a conversation (a transcript, or notes or a summary of one); a prepared document (a plan, a brief, a spec) is filed as evidence instead.

## Sources and evidence

- `sources/registry.md`: everything outside the project folder that it draws context from.
  - **Connected apps** (a Slack channel, a Notion page, a Google Doc, a repo, a tracker), reached through your agent's connectors (MCP servers): `/marty-reconcile` pulls them, snapshots to `sources/pulled/`, and proposes task and decision updates. Session start flags sources more than 48 hours stale.
  - **Local folders** (`type: folder`): any directory on this machine (an app's code, a data dump, a research folder), with `what` (what's in it) and `use-when` (the topics that should send Marty there). They stay where they are; nothing is copied. When the conversation touches a folder's `use-when` topics, Marty runs `python3 tools/sources.py peek <name>` (README, layout, newest files) and then reads only what bears on the question. With `watch: yes`, `/marty-reconcile` also reports new and changed files (`sources.py changes`). Register with `/marty-sources`.
  - **Links** (`type: link`): a web address with `name`, `what`, and `use-when` (a claude.ai document or artifact, a Figma file, a page). Never pulled or watched: when the conversation touches its topics, Marty opens it with a tool that can read it, or says it can't and asks. Register with `/marty-sources`.
  - Your agent may ask before reading outside the Marty folder. `/marty-sources check` lists registered folders it can't read yet, and how to give it access (in Claude Code, the `additionalDirectories` setting, or `/add-dir` for one session), applied only with [client]'s OK.
- `evidence/`: documents copied in from outside (decks, contracts, exports, a handoff from another agent, a prototype), with a `README.md` manifest: one line per file or folder saying what it is, where it came from, and when to read it. Files that arrive together keep their own dated folder (`evidence/handoff-2026-11-30/`). Session start reads the manifest only; a document is read when [client] asks or agrees. Filing a document also files what it settles: decisions [client] made or accepted go to `decisions.md`, commitments to `tasks.md`, open questions to `project.md` (for a workspace's `evidence/`: its `decisions.md`, `tasks.md`, and `open-threads.md`), and anyone new to `people/`. A plan or recommendation [client] hasn't agreed to is not yet a decision or a task (`core/tasks.md`, Capture rules): list its steps for [client] to pick from, or keep them as open questions. A filed document is a record: never edit it, and note corrections in the manifest. Copy a document in when it's a fixed reference; register a folder instead when the material is large or keeps changing. Anything copied in stays in the workspace's repository history, if it has one, so register a folder for a file over about 50 MB (GitHub refuses files over 100 MB).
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
