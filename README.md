# Marty

A project manager that coaches you, run by the AI coding agent you already use: Claude Code, OpenAI's Codex CLI, or Google's Gemini CLI.

Marty keeps your work moving:
- Every commitment you mention becomes a task.
- Every meeting is filed as decisions and actions.
- Every session starts from what's due, what slipped, and who's waiting on whom.

And because Marty sees how your work actually goes, it coaches you. It notices the task you keep re-dating, the conversation you keep putting off, and the week you planned with eight priorities and finished two. Then it pushes back, peer to peer, against your own standards.

---

## What It Is

Marty is a folder you open in your coding agent: small markdown files and a few deterministic Python scripts. There's no server, no database, and no separate account. Open your agent in the folder and Marty reads how it should work (`core/`), who you are (`me/`), and what you're working on (`workspaces/`), then runs your projects with you from that context, session after session. Teammates can each use a different agent: Marty works the same in all three.

Your data is plain markdown you can read, edit, or delete, kept in `me/` and `workspaces/`. The rest of the folder is the app: a copy of this template that you never save to, so updating it never touches your data. Your data saves to private repositories of your own, or stays on your computer; this template never holds anyone's data, so you won't see those two folders here on GitHub. Like anything in an agent session, what Marty reads goes to your agent's model provider (see [Privacy](#privacy-and-backups)).

---

## How It's Organised

**You → workspaces → projects → tasks.** A workspace is an ongoing area (your employer, a client, your own business, personal life) that holds projects; each project holds its tasks, decisions, and notes. Most people have one workspace. Add another for a second client or a side business, and Marty keeps them separate.

```
marty/
  AGENTS.md          ← the rulebook every agent reads first
  CLAUDE.md          ← loads AGENTS.md and the core files in Claude Code
  GEMINI.md          ← the same, in Gemini CLI
  SKILLS.md          ← every skill and command, with triggers
  SPEC.md            ← the design and the reasons behind it; not needed to use Marty
  MAINTAINING.md     ← for whoever maintains this template; dev/ holds its rehearsal and privacy check
  core/              ← Marty's rulebook: tasks, projects, memory, coaching posture
  skills/            ← coaching and domain skills, loaded on demand
  .agents/skills/    ← the /marty-* commands, one folder each (Codex reads them here)
  .claude/ .gemini/  ← command wrappers for Claude Code and Gemini CLI, written by tools/agents.py
  tools/             ← the task engine, scaffolding, sources, your repositories, team sync, transcript save, memory pass, migration
    templates/       ← blank forms scaffold.py copies (so they live with the tools), never your data:
      profile/                 becomes your me/
      workspace/               becomes each workspace; the project/ inside it becomes each project

  ── yours: saved in your own private repositories, never in this template (so GitHub doesn't show them here) ──
  me/                ← about YOU, across all your workspaces (created by /marty-onboard)
    settings.md  values.md  north-star.md  me.md  decisions.md  open-threads.md
    weeks/                     your weekly plan and review, one file per week, across all workspaces
    workspaces/                your own settings for each workspace, and where it saves
  workspaces/        ← YOUR work (created by /marty-onboard)
    acme/                      a workspace
      workspace.md             your role, key people, tools, who you report to
      tasks.md                 tasks that belong to no project
      decisions.md  open-threads.md  sources.md
      people/                  who you work with there
      meetings/                meetings that span projects (a 1:1 with your manager)
      projects/
        website-refresh/       a project
          project.md           status, health, goal, milestones, risks
          tasks.md             one line per task
          decisions.md
          knowledge-map.md     index of the project's workstreams
          workstreams/         the running story of each strand of work (when needed)
          meetings/            meeting notes, with raw transcripts beside them
          sources/             what the project draws on beyond its folder
```

**The app vs your data.** Everything outside `me/` and `workspaces/` is the app: it comes from this template, and `python3 tools/repo.py update` moves it to each new version. Everything inside them is yours. They appear when you run `/marty-onboard`, and each saves to a private repository of your own if you set one up, never to this template. The blank forms they start from are in `tools/templates/`. The full model is in `core/project-structure.md`.

**Files or folders?** Lists are files: a workspace's or project's tasks, decisions, open threads and sources each sit in one file, next to its `workspace.md` or `project.md`. Things that each need their own page (people, projects, meetings, workstreams) get a folder with one file per item. A project's `sources/` is a folder because `/marty-reconcile` also keeps snapshots there.

**The words Marty uses**, one meaning each:
- **Workspace:** an ongoing area with no end date (an employer, a client, your business, personal life). It holds projects, people, and a task list for things that belong to no project.
- **Project:** work with a goal and, eventually, an end (a launch, a hire, a migration). It has tasks, decisions, milestones, and a health label.
- **Task:** one action, one line in a `tasks.md`, with an ID like `WEB-12`.
- **Workstream:** one strand of a big project ("pricing", "the vendor migration"), kept as a running log. Small projects don't need any.
- **Thread:** an ongoing topic that isn't a project (a career question, a reorg), kept in `open-threads.md`. When it gets a goal, it becomes a project.
- **Decision:** what was decided or is being weighed, why, and what to watch, in a `decisions.md`.
- **Meeting note:** a meeting's record in `meetings/`: what was decided and who does what next. Every action in it also becomes a task.
- **Knowledge map:** a project's index of its workstreams. Marty reads the index at session start and opens a workstream only when the conversation turns to it.
- **Brief:** the digest `tools/tasks.py brief` prints at the start of every session.
- **Sources:** what a project or workspace draws on beyond its own folder: connected apps, folders on your machine, and links.
- **Coaching check:** an optional pair of questions for a project (what would make you stop, and what's in it for you), offered when it starts and when it drifts.
- **Signals:** patterns in your task data, like a task re-dated twice, that Marty coaches from.

---

## Getting Started

You need:
- An AI coding agent: [Claude Code](https://code.claude.com/docs/en/setup) (signed in with a Claude plan or an Anthropic API account), OpenAI's Codex CLI, or Google's Gemini CLI. Marty runs on that agent's usage.
- git, and Python 3.8 or newer (no packages to install). On macOS, `xcode-select --install` provides both.
- macOS or Linux. On Windows, use WSL.

```bash
git clone https://github.com/Orlev01/marty.git
cd marty
claude        # or codex, or gemini
```

If your agent asks whether to trust the folder, say yes. Then type **`/marty-onboard`** (in Codex, **`$marty-onboard`**). Every command in this README is written `/marty-…`; in Codex, type `$marty-…` instead. It's a guided setup, one question at a time:

1. You, your workspace, and your current projects.
2. "What's on your plate this week?" Marty files everything you list as tasks, then shows you your list.
3. Optional: key people, your weekly rhythm, your connectors, coaching, a backup repository, and settings. Every one is skippable.

Steps 1 and 2 take about ten minutes. Paste a bio, a project brief, or your to-do list to go faster.

### Your data and backups

The Marty folder is the app, and it never saves your data. Your data saves in its own private repositories: `me/` in one, and each workspace you want backed up in one of its own. Onboarding sets this up, or do it yourself:

1. Create a completely empty **private** repository (GitHub, GitLab, anywhere): no README, `.gitignore`, or license. Don't use GitHub's Fork or "Use this template": a fork of a public repository is always public. Make sure this computer can push to it (for GitHub, run `gh auth login` once, or use an SSH key).
2. Run `python3 tools/repo.py setup --me <its URL>` to see the plan, then the same with `--apply`. Marty checks that a GitHub repository is private and that it can reach it; for another host, which it can't check, add `--confirm-private` once you've made sure.
3. For each workspace you want backed up too, make another empty private repository and run `python3 tools/repo.py setup --workspace <workspace> <its URL>`, then the same with `--apply`. A team workspace already has its own (see [Working as a Team](#working-as-a-team)). A workspace without one stays on this computer only.
4. From then on Marty saves and pushes everything at the start of each session and at `/marty-update`, in one sync (`python3 tools/repo.py sync`). `repo_sync: off` in `me/settings.md` leaves that to you. `python3 tools/repo.py status` shows where each folder saves.

**A second computer.** Clone this template there as above, then in the new folder run `python3 tools/repo.py restore <URL of your me/ repository>`. It fetches `me/`, then every workspace that has a repository, team workspaces included. Then run `python3 tools/repo.py sync`. Run `/marty-update` before switching computers, so the other one gets everything. A few things stay on each computer: your agent's own settings for it (in Claude Code, `.claude/settings.local.json`: the memory-pass hook, folder access), folder sources (their paths are this computer's), any workspace without a repository, and a team workspace's raw transcripts, unless the team shares them.

**Permissions.** Your agent may ask before Marty runs a script or edits a file. Marty's scripts all run as `python3 tools/<name>.py`; approve them for good and capture stays instant. In Claude Code they're already approved: `.claude/settings.json` allows `tasks.py`, `scaffold.py`, `sources.py`, `repo.py`, `team.py`, `save_transcript.py`, `migrate.py`, and `agents.py`, so only file edits and other commands ask. The task and scaffolding scripts write only inside `me/` and `workspaces/`, and `repo.py` and `team.py` push only to your own and your team's repositories, never to this template.

**Codex's sandbox.** Codex runs commands in a sandbox that may block network access. Marty's sync and update (`repo.py`, `team.py`) need to reach GitHub, so approve them when Codex asks, or allow network access in Codex's own settings.

**Connectors (optional).** Marty reaches your calendar, Slack, Notion, Google Drive, trackers, and meeting transcripts only through connectors: MCP servers you set up in your agent itself. In Claude Code ([how](https://code.claude.com/docs/en/mcp)), the connectors you've enabled on claude.ai also appear when it's signed in to the same account. Codex CLI and Gemini CLI each have MCP settings of their own. Marty uses whatever is connected and skips the rest. Without any, everything works from what you type and paste; you just don't get the calendar glance at session start, the meeting pick-list in `/marty-process-transcript`, or app pulls in `/marty-reconcile`. `/marty-onboard sources` shows what you have.

---

## A Week With Marty

**Every session** starts with Marty running `tools/tasks.py brief`. If something is urgent (an overdue P0 or P1, something due today, a meeting soon), Marty leads with it; otherwise it stays quiet until you speak. Ask for `/marty-status` any time for the full picture. The brief looks like this:

```
Marty brief · Mon 2026-12-14

== Acme ==
  Website Refresh [WEB] · on track · target 2027-01-31 · next M1 Beta live (2026-12-20)
    overdue   WEB-9 Send Dana the revised budget (due Fri 12-11, P1, for Dana)
    due soon  WEB-10 Book launch venue (Thu 12-17) · WEB-12 Send pricing deck to Dana (Fri 12-18)
    waiting   Sam: WEB-3 Approve logo (13d)
    4 open

Totals: 4 open · 3 added / 1 done in 7 days
You owe: Dana (2)
Signals: WEB-3 waiting on Sam 13d (nudge?) · WEB-9 re-dated 2x
```

**During the day,** just talk. "I'll get Sam the copy edits by Wednesday" becomes `WEB-13 … due:2026-12-16 for:Sam`, with no form to fill. `/marty-task WEB-13 done` closes it. After a meeting, `/marty-process-transcript` files the note and captures every action, for you and for everyone else. Before a 1:1, `/marty-prep dana` tells you what you owe Dana, what Dana owes you, and what to raise.

**On Monday,** `/marty-plan` clears what slipped and picks one focus and 3–5 priorities: one plan across all your workspaces. **On Friday,** `/marty-review` compares done against planned, checks each project's health, and names the one pattern worth looking at. `/marty-report` drafts a paste-ready update for your manager; you send it.

---

## Tasks

A task is one line in a `tasks.md`. Only the title is required:

```
- [ ] WEB-12 Send pricing deck to Dana pri:P1 due:2026-12-18 for:Dana added:2026-12-11
```

Everything you don't say takes a default:

| Field | Default | Filled from what you said |
|-------|---------|---------------------------|
| project | the workspace's own list | the project you're talking about |
| owner | you | "Dana will send it" |
| status | to do | "waiting on Sam", "stuck on", "working on" |
| priority | P2 (configurable) | only your words: "urgent", "ASAP", "today" (P1), "blocking" (P0), "someday" (P3) |
| due | none | "by Friday", "next week", "end of month" |
| for | nobody | "send the deck to Dana" (Dana is waiting on it) |

A deadline or a promise sets `due` and `for`, never priority: Marty doesn't guess how important something is.

`tools/tasks.py` does the bookkeeping without spending model tokens. It assigns IDs, resolves "fri" to a date, counts re-dates, and prints the views (`brief`, `list`, `person`, `week`, `milestones`, `projects`). The files stay plain markdown you can edit by hand. Full rules: `core/tasks.md`.

Marty is your *personal* layer over your team's tracker, not a replacement for Jira, Linear, or Asana. A task can carry a `link:` to the team's ticket, and `/marty-reconcile` can pull its status.

---

## Sources

A project can draw on more than what's in its folder:
- **Connected apps:** a Slack channel, a Notion page, a Google Doc, a repo, a tracker (through a connector). `/marty-reconcile` pulls them and proposes task and decision updates.
- **Folders anywhere on your machine:** the app's code, a data dump, a research folder. Each is registered with what it holds and when Marty should look there.
- **Links:** a claude.ai document or artifact, a Figma file, a web page. Marty opens one when the conversation reaches its topics, and never pulls it.

```
- type: folder, path: ~/Data/acme-research, name: Research data, what: interview notes and survey exports, use-when: user research, pricing feedback, personas, watch: yes
```

Each source is one line in the project's `sources/registry.md` (or, for one that spans projects, the workspace's `sources.md`); `/marty-sources add <path or link>` writes it for you. When the conversation turns to those topics, Marty takes a quick look at the folder (README, layout, newest files), or opens the link, and reads only what bears on the question. Nothing is copied. For a project's folder with `watch: yes`, `/marty-reconcile` also reports new and changed files.

**Documents** you bring in (a deck, a contract, a handoff from another agent) are copied into the project's `evidence/` folder, or the workspace's for one that spans projects, with a one-line entry in its `README.md`. Marty reads that list at session start and a document when you ask, and files what it settles, assigns, and asks like anything else; a plan you haven't agreed to stays a proposal.

Your agent may ask before reading outside the Marty folder. `/marty-sources check` lists the folders it can't read yet and how to give it access (in Claude Code, a short JSON snippet for `.claude/settings.local.json`, or `/add-dir <path>` for one session).

---

## Working as a Team

Several people can each run their own Marty and share a workspace: co-founders, or a small team. You see what the others are working on without asking them, and nobody's private coaching is shared.

You need git, and one private repository (on GitHub, say) that everyone can reach.

- **One shared repository.** The shared workspace becomes its own private git repository, cloned into each person's Marty at `workspaces/<ws>/`. Updating Marty never touches it.
- **Anyone can change anything.** Tick off a teammate's task, re-date it, reassign it, fix a decision: it changes where it is, and git records who changed what. When a teammate changes one of your tasks, Marty tells you at the next sync.
- **Everyone is known by their name.** `team.md` lists each person as `- First Last`, and Marty knows them by the slug of that name (`jo-lee`): their task files, `owner:` fields, and meeting notes use it. When a workspace becomes a team one, Marty turns the names already in its tasks (`owner:Jo`, `for:Dana Reyes`, `for:me`) into these handles, and lists any it can't match, like a client's, before changing anything.
- **New tasks go in your own file,** `tasks/<you>.md`, in the workspace and in each project. Task IDs are plain (`DAT-12`). If two people take the same number before syncing, the one who syncs second gets theirs renumbered, and Marty says so.
- **Connectors are listed once, signed in to by each person.** The workspace's `sources.md` lists the tools its work lives in (Linear, Slack, a drive). Each person connects them in their own agent with their own account, and `/marty-sources connectors` (`python3 tools/sources.py connectors`) shows what their agent is missing and the exact step to add it. Tools only you use, like your calendar, go in your own `me/connectors.md`.
- **Edits merge.** Marty merges task lists task by task and decisions entry by entry, so two people working at once rarely clash. Only two different edits to the same task, the same decision, or the same lines of a note do: then Marty shows both versions and asks which to keep.
- **Your brief is your work, plus one line per teammate:** how many tasks they have open, what's overdue, what they're doing, and the date of their latest task update. Ask "what's Jo working on?" for the full list.
- **Private stays private.** Your `me/` never enters the shared repository, and neither do your notes on teammates or your own settings for the workspace (your role, your calendar). The background memory pass never writes there.
- **Raw meeting transcripts stay on each computer, unless the team shares them.** By default teammates get the meeting note, not the raw words. A team that wants each person to file their own meetings, with the raw words there for everyone, can share them: `/marty-team setup` asks, and `python3 tools/team.py settings <workspace> --transcripts shared` (or `local`) changes it later.
- **Sharing one project with someone outside the team** (a contractor, a client). Access is per repository, so anyone you invite sees the whole workspace. Instead, Marty can move that one project into a team workspace of its own, with its own repository and just the people who should see it (`python3 tools/team.py share-project`, which shows its plan before changing anything).

`/marty-team setup <workspace>` turns a workspace into a team workspace: it lists what to check before sharing, and shows its plan before changing anything. A teammate runs `/marty-team join <url> <workspace>`, with the workspace's name (`team.md` records it; Marty never guesses it from the repository's name). If they already track that work in a workspace of the same name, `/marty-team join` sets theirs aside first and moves their open tasks across. After that, Marty syncs at the start of each session (along with your own data), after filing a meeting, and at `/marty-update`. Details: `core/project-structure.md` (Team workspaces).

---

## The Coaching Layer

Coaching runs underneath the project management, and the task list gives it evidence:

| What the work shows | What Marty does |
|---------------------|-----------------|
| A task re-dated twice | Asks what's actually in the way |
| Far more started than finished, or a pile of P0s | Pushes you to choose |
| A promise to someone, untouched for two weeks | Offers to prep the conversation you're avoiding |
| A decision deferred again | Asks what you're waiting for, then makes you commit |

The full list, and which skill each signal pulls, is in `core/tasks.md`.

Marty audits you against **your own** stated values and north star (`me/values.md`, `me/north-star.md`, set during onboarding or later). It coaches through one analogy at a time (the default is the cornerman: you're the fighter, Marty is between rounds), and logs the patterns it sees in `me/me.md` so the coaching compounds.

Set `coaching: light` in `me/settings.md` and Marty saves the coaching for the weekly review, unless you ask or something will hurt you this week.

**Skills.** Marty pulls a skill when the moment calls for one: inner skills (managing yourself), outer skills (working with others), and knowledge skills (domain know-how), each listed with its trigger in `SKILLS.md`. The knowledge skills are a starter set for one kind of work: leading change inside an organisation (change management, matrix org design, internal tools, AI adoption). They read your situation from `workspace.md` and `project.md`. Add your own in `me/skills/` (see [Customising](#customising)).

---

## Commands

The everyday ones:

| Command | What it does |
|---------|--------------|
| `/marty-onboard` | First-run setup; ends with your task list |
| `/marty-task` | Capture or update tasks in plain words |
| `/marty-status` | What you owe, ranked, plus who's waiting on whom |
| `/marty-prep` | Two-minute prep for a meeting or 1:1 |
| `/marty-process-transcript` | After a meeting: note, tasks, decisions, people |
| `/marty-plan` / `/marty-review` | The weekly loop |
| `/marty-report` | A paste-ready status update |
| `/marty-update` | Checkpoint this conversation to disk |

Also: `/marty-new-workspace`, `/marty-new-project`, `/marty-team`, `/marty-sources`, `/marty-roadmap`, `/marty-reconcile`, `/marty-thread-review`, `/marty-close-project`, and more. The full list, grouped, is in `SKILLS.md`, or run `/marty-skills`.

In Codex, type each as `$marty-…` (`$marty-plan`), or pick it from `/skills`. Each command lives once, in `.agents/skills/marty-<name>/SKILL.md`; `python3 tools/agents.py` writes the Claude Code and Gemini CLI wrappers from it.

---

## Background Memory Pass (Optional, Claude Code Only)

By default, Marty writes as things happen in the session, and `/marty-update` checkpoints. In Claude Code, if you want a safety net, a Stop hook (a command Claude Code runs after each reply) can send each exchange to a small, cheap model. It catches commitments, decisions, and patterns the conversation didn't stop to record. Codex and Gemini CLI don't have it: there, in-session writes and `/marty-update` are the checkpoints.

A deny-by-default write gate (`tools/memory_gate.py`) limits it in code:
- It can only add lines to memory and task files. It can add a task, but never tick, change, hide, or delete anything.
- It makes at most 3 edits per pass.
- Every run is logged to `me/memory-pass.log`.

It's off until you opt in. `/marty-onboard` walks you through it, or see "Hook setup" in `tools/README.md` and set `memory_mode: auto` in `me/settings.md`.

---

## Customising

Your changes go in `me/`, so updates never fight them:
- **Settings:** `me/settings.md` (coaching level, weekly rhythm, task defaults, the memory pass).
- **Your own skills:** `/marty-new-skill` writes them to `me/skills/` and registers them in `me/skills/SKILLS.md`, which Marty reads next to the built-in `SKILLS.md`.
- **Templates:** to change how new projects, people, or weeks start, copy the file from `tools/templates/` to the same path under `me/templates/` (for example `me/templates/workspace/project/project.md`) and edit the copy. `scaffold.py`, which creates new files from the forms, uses yours first.
- **Your coaching frame:** write `me/analogy.md` to replace the cornerman.

---

## Updating

```bash
python3 tools/repo.py update
```

It moves the app to this template's latest version and lists what's new. (Not `/marty-update`, which saves the conversation to your files.) `python3 tools/repo.py update --check` only lists what's new. Your data is never touched: it isn't part of the app. If you edited a product file, the update first copies your version to `me/_product-edits/<date>/`, then puts the template's back, so nothing is lost and nothing needs merging. Move what you want to keep into `me/` (see [Customising](#customising)). Start a new session afterwards, so your agent reads the new version.

A team that keeps its own fork of the template can point updates at it: set the `MARTY_TEMPLATE_URL` environment variable to the fork's URL. The fork holds only the app, never anyone's data.

**Set up before this version?** If your Marty folder has no `AGENTS.md`, it's from before the app and your data were kept apart: it saved both in one repository (or left your data out of git), so `repo.py update` can't move it. Bring your data into a fresh copy instead:

1. Clone a fresh copy beside the old folder: `git clone https://github.com/Orlev01/marty.git marty-new`.
2. In the new folder, run `python3 tools/repo.py adopt <old folder>` to see what it copies, then the same with `--apply`. It brings `me/` and `workspaces/` across (team workspaces keep their own history), plus Claude Code's settings for this computer, if any. The old folder isn't changed: it's your backup.
3. Create a **new**, completely empty private repository for `me/`, and run `python3 tools/repo.py setup --me <its URL>`, then the same with `--apply`. Don't reuse your old Marty's repository: it holds the app too. Keep it as an archive. Add `--workspace` for each workspace you want backed up (adopt lists them).
4. Run `python3 tools/repo.py sync`, then open your agent in the new folder. Once all is well, you can rename the folders so the new one has the old name.

**Older still** (your old folder has `missions/` and `memory/`, from before workspaces)? Do steps 1 and 2. Adopt brings those folders across, but not your edits to files the template owned then: copy `core/values.md`, `core/north-star.md`, `core/active-config.md` and `sources.md` from the old folder to the same places in the new one, and an edited `core/active-analogy.md` to `me/analogy.md`. Then, in the new folder, run the migration, `python3 tools/migrate.py --workspace "Acme"` to see the plan and the same with `--apply`. It moves your data into the new folders, and writes its report to `me/_from-old-layout/`:
- memory goes to `me/`
- missions become projects in the workspace you name
- open threads become workstreams
- your settings carry over; check `name:` and `coaching:` in `me/settings.md` afterwards

Then do steps 3 and 4, and run `/marty-thread-review` on each project to turn the old `**Open:**` markers into tasks.

**Joining a team whose work you already track?** If your Marty has a workspace with the same name as the team's (you tracked the work before the team shared it), `join` refuses that folder. Once your Marty is on this version (the steps above, or `repo.py update`), `/marty-team join` walks you through this, or do it yourself:

1. `python3 tools/team.py set-aside <workspace>` shows the plan, and the same with `--apply` does it: your folder becomes `<workspace>-old`, and its keys and every ID in it get a letter O on the end (`ACM-12` becomes `ACMO-12`), so nothing clashes with the team's.
2. `/marty-team join <url> <workspace>` (or `python3 tools/team.py join <url> <workspace>`).
3. Move each open task across: `python3 tools/tasks.py move ACMO-12 --to <workspace>/<project>` (or `--to <workspace>/` for the workspace's own list). It gets a new ID in the team workspace and leaves a tombstone behind.
4. Merge your client and partner profiles from `workspaces/<workspace>-old/people/` into the team's `people/`. Profiles of teammates go to `me/people/`, never the shared `people/`.
5. Move anything else worth keeping (decisions, notes) by hand.
6. Archive the old workspace: move `workspaces/<workspace>-old/` to `workspaces/_archive/<workspace>-old/`. Then `python3 tools/team.py sync <workspace>`.

**Added or changed a blank form before 14 December 2026?** The forms now live in `tools/templates/` (until 12 December, `core/templates/`), named for what they create: `profile/` (was `me/`), `workspace/` (was `workspaces/{workspace}/`), and `workspace/project/` (was `workspaces/{workspace}/projects/{project}/`), with `person.md`, `week.md` and `workstream.md` as the single-file forms. Put your version under `me/templates/` at the new path, where Marty looks first and updates never reach, moving each file rather than its folder (`tools/templates/README.md` lists every old and new path). `scaffold.py` lists any copy it still finds under the old names.

---

## Design Principles

- **Capture first, never a form.** Defaults do the paperwork, so recording work never interrupts it.
- **Deterministic where possible.** IDs, dates, file copies, and views live in code (`tools/`). The model spends tokens on judgment.
- **One home per fact.** A task lives in `tasks.md`, a decision in `decisions.md`, a pattern in `me.md`. Everything else points to it.
- **Coach from the evidence.** Coaching names what the work shows, with specifics, then gives one instruction, not five.
- **Inner before outer.** When a situation involves both managing yourself and managing others, Marty addresses the inner work first.
- **Composable.** Small single-purpose files. Skills load on demand; core rarely changes.
- **The app and your data stay apart.** The Marty folder is the app, replaced by each update; your data saves to repositories of your own.
- **Any agent.** One rulebook (`AGENTS.md`) and one set of commands, for Claude Code, Codex CLI, and Gemini CLI.

---

## Privacy and Backups

Your data is stored as plain files in `me/` and `workspaces/`: on your computer, and in the private repositories you set up for them. Like any agent session, what Marty reads is sent to your agent's model provider (Anthropic, OpenAI, or Google) to produce responses, and the optional memory pass in Claude Code sends each exchange to a small model. Check your organisation's policy before keeping work data here, and before pushing it to a repository outside your organisation.

- Your agent keeps its own session logs (Claude Code's are under `~/.claude/projects/`), apart from Marty's folders.
- Raw meeting transcripts are saved beside their notes in `meetings/transcripts/`. Treat them as sensitive: they go to the workspace's own private repository, if it has one.
- A team workspace is shared: everyone in it can read every file it holds, so nothing private goes there. Its `.gitignore` keeps raw transcripts on your computer, unless the team chose to share them (`- transcripts: shared` in its `team.md`): then everyone in the team can read them.
- Marty drafts messages and reports; it sends or posts nothing unless you explicitly tell it to.
- `repo.py` never pushes to this template (it disables the app's push to it), and checks that a GitHub repository is private before it pushes there.
- The memory pass's log, locks, and temporary files stay on each machine, out of git.

**Backups.** Your private repositories are the backup: each sync pushes `me/` and every workspace that has one, with full history. A folder without one is on this computer only, so back up the Marty folder like any important folder (Time Machine, a synced drive). Never use a GitHub fork of this template for your data: a fork of a public repository is always public.

---

## License

MIT
