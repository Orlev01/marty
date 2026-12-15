# Marty

A project manager that coaches you, built on Claude Code.

Marty keeps your work moving:
- Every commitment you mention becomes a task.
- Every meeting is filed as decisions and actions.
- Every session starts from what's due, what slipped, and who's waiting on whom.

And because Marty sees how your work actually goes, it coaches you. It notices the task you keep re-dating, the conversation you keep putting off, and the week you planned with eight priorities and finished two. Then it pushes back, peer to peer, against your own standards.

---

## What It Is

Marty is a folder you open in Claude Code: small markdown files and a few deterministic Python scripts. There's no app, no database, and no separate account. Open Claude Code in the folder and Marty reads how it should work (`core/`), who you are (`me/`), and what you're working on (`workspaces/`), then runs your projects with you from that context, session after session.

Your data is plain markdown you can read, edit, or delete, kept in `me/` and `workspaces/`. Your Marty is your own git repository: you clone this template, and your copy, data and all, is saved in a private repository only you can reach. This template never holds anyone's data, so you won't see those two folders here on GitHub. Like anything in a Claude Code session, what Marty reads goes to Anthropic's API (see [Privacy](#privacy-and-backups)).

---

## How It's Organised

**You → workspaces → projects → tasks.** A workspace is an ongoing area (your employer, a client, your own business, personal life) that holds projects; each project holds its tasks, decisions, and notes. Most people have one workspace. Add another for a second client or a side business, and Marty keeps them separate.

```
marty/
  CLAUDE.md          ← the manifest; Claude reads this first
  SKILLS.md          ← every skill and command, with triggers
  SPEC.md            ← the design and the reasons behind it; not needed to use Marty
  core/              ← Marty's rulebook: tasks, projects, memory, coaching posture
  skills/            ← coaching and domain skills, loaded on demand
  tools/             ← the task engine, scaffolding, sources, your repository, team sync, transcript save, memory pass, migration
    templates/       ← blank forms scaffold.py copies (so they live with the tools), never your data:
      profile/                 becomes your me/
      workspace/               becomes each workspace; the project/ inside it becomes each project
  .claude/commands/  ← the /marty-* slash commands

  ── yours: saved in your own private repository, never in this template (so GitHub doesn't show them here) ──
  me/                ← about YOU, across all your workspaces (created by /marty-onboard)
    settings.md  values.md  north-star.md  me.md  decisions.md  open-threads.md
    weeks/                     your weekly plan and review, one file per week, across all workspaces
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

**Product vs your data.** Everything outside `me/` and `workspaces/` is the product: it comes from this template, and `python3 tools/repo.py update` brings in each new version. Everything inside them is yours. They appear when you run `/marty-onboard`, and they're saved with the rest of your Marty in your own private repository, never in this template. The blank forms they start from are in `tools/templates/`. The full model is in `core/project-structure.md`.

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
- [Claude Code](https://code.claude.com/docs/en/setup), signed in with a Claude plan or an Anthropic API account. Marty runs on that usage.
- git, and Python 3.8 or newer (no packages to install). On macOS, `xcode-select --install` provides both.
- macOS or Linux. On Windows, use WSL.

```bash
git clone https://github.com/Orlev01/marty.git
cd marty
claude
```

If Claude Code asks whether to trust the folder, say yes. Then type **`/marty-onboard`**. It's a guided setup, one question at a time:

1. You, your workspace, and your current projects.
2. "What's on your plate this week?" Marty files everything you list as tasks, then shows you your list.
3. Optional: key people, your weekly rhythm, your connectors, coaching, your own repository, and settings. Every one is skippable.

Steps 1 and 2 take about ten minutes. Paste a bio, a project brief, or your to-do list to go faster.

**Your own repository.** Your Marty is yours: one git repository holding the product and your data. Onboarding sets it up, or do it yourself:
1. Create a completely empty **private** repository (GitHub, GitLab, anywhere): no README, `.gitignore`, or license. Don't use GitHub's Fork or "Use this template": a fork of a public repository is always public. Make sure this computer can push to it (for GitHub, run `gh auth login` once, or use an SSH key).
2. Run `python3 tools/repo.py setup --origin <its URL>` to see the plan, then the same with `--apply`. This template becomes a remote named `marty` that you only fetch updates from, and your repository becomes `origin`. Marty checks that a GitHub repository is private and that it can reach it; for another host, which it can't check, add `--confirm-private` once you've made sure. With no repository yet, leave out `--origin`: Marty then saves on this computer only, and you can add one later.
3. From then on Marty saves your Marty and pushes it at the start of each session and at `/marty-update` (`python3 tools/repo.py sync`). `repo_sync: off` in `me/settings.md` leaves that to you.

On a second computer, clone your own repository instead of this template, then run `python3 tools/repo.py setup --apply`. Run `/marty-update` before switching computers, so the other one gets everything. A few things stay on each computer: `.claude/settings.local.json` (the memory-pass hook, folder access), folder sources (their paths are this computer's), and team workspaces (join each one there with `/marty-team join`).

**Permissions.** Claude Code asks before Marty runs a script or edits a file. During onboarding you'll approve `python3 tools/scaffold.py` (creates your folders), `python3 tools/tasks.py` (the task engine), `python3 tools/repo.py` (saves your Marty to your repository), and some file edits; later, `python3 tools/sources.py`. Choose "don't ask again" for the scripts and capture stays instant. The task and scaffolding scripts write only inside `me/` and `workspaces/`, and `repo.py` commits and pushes only to your own repository, never to this template.

**Connectors (optional).** Marty reaches your calendar, Slack, Notion, Google Drive, trackers, and meeting transcripts only through connectors: MCP servers you set up in Claude Code itself ([how](https://code.claude.com/docs/en/mcp)), or connectors you've enabled on claude.ai, which appear when Claude Code is signed in to the same account. Marty uses whatever is connected and skips the rest. Without any, everything works from what you type and paste; you just don't get the calendar glance at session start, the meeting pick-list in `/marty-process-transcript`, or app pulls in `/marty-reconcile`. `/marty-onboard sources` shows what you have.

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

Claude Code asks before reading outside the Marty folder. `/marty-sources check` shows the setting that grants access (a short JSON snippet for `.claude/settings.local.json`, or `/add-dir <path>` for one session).

---

## Working as a Team

Several people can each run their own Marty and share a workspace: co-founders, or a small team. You see what the others are working on without asking them, and nobody's private coaching is shared.

You need git, and one private repository (on GitHub, say) that everyone can reach.

- **One shared repository.** The shared workspace becomes its own private git repository, cloned into each person's Marty at `workspaces/<ws>/`. Your own Marty repository leaves that folder out, so saving or updating your Marty never touches the team's data.
- **Each person writes only their own files.** Your tasks live in `tasks/<you>.md`, in the workspace and in each project. Task IDs carry your letter (`DAT-J12`), so two people never take the same one. In a teammate's file you can only tick off, re-date, or note a task that's yours. The tools enforce this, because AI agents don't reliably follow written rules about where to write.
- **Everything else is shared, and edited in small steps:** the workspace's description, decisions, workstreams, client profiles, and team skills. When two people change the same spot, Marty shows both versions and asks which to keep.
- **Your brief is your work, plus one line per teammate:** how many tasks they have open, what's overdue, what they're doing, and the date of their latest task update. Ask "what's Jo working on?" for the full list.
- **Private stays private.** Your `me/` never enters the shared repository, and neither do your notes on teammates, your own settings for the workspace (your role, your calendar), or raw meeting transcripts. The background memory pass never writes there.

`/marty-team setup <workspace>` turns a workspace into a team workspace: it lists what to check before sharing, and shows its plan before changing anything. A teammate runs `/marty-team join <url> <workspace>`. After that, Marty syncs at the start of each session, after filing a meeting, and at `/marty-update`. Details: `core/project-structure.md` (Team workspaces).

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

---

## Background Memory Pass (Optional)

By default, Marty writes as things happen in the session, and `/marty-update` checkpoints. If you want a safety net, a Stop hook (a command Claude Code runs after each reply) can send each exchange to a small, cheap model. It catches commitments, decisions, and patterns the conversation didn't stop to record.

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

It fetches this template's new version, lists what's new, and merges it into your Marty. (Not `/marty-update`, which saves the conversation to your files.) It needs your own repository set up first (Getting Started). `python3 tools/repo.py update --check` only lists what's new. Save first: Marty does at the start of each session, or run `python3 tools/repo.py sync`. Your data is never touched, because the template has no files in `me/` or `workspaces/`. If you edited a product file that the template changed too, the update stops and lists it. In each file, keep your edit, take the template's, or combine them, delete the conflict-marker lines, then run `python3 tools/repo.py sync`. Changes you make in `me/` never conflict (see [Customising](#customising)).

**Does `git remote -v` show `origin` as this template (github.com/Orlev01/marty)?** Then you set up Marty before it became your own repository, and git ignored your data instead of saving it. Update the old way once, with `git pull`. If you gave `me/`, `workspaces/`, or a workspace folder its own git repository as a backup, move that `.git` folder somewhere safe first, or its files stay out of your Marty's repository. Then run `python3 tools/repo.py setup --origin <URL of your empty private repository>` to see the plan, the same with `--apply`, and `python3 tools/repo.py sync`. Until you do, `git status` lists `me/` and `workspaces/` as new: they're no longer ignored, because they now belong in your own repository.

**Cloned before 12 December 2026?** The template's history was replaced that day, so `git pull` stops with an error about divergent branches or unrelated histories. Nothing of yours is lost; git never tracked your data then.
- If you have `me/` and `workspaces/` folders, run `git fetch origin`, then `git reset --hard origin/main`. It updates the product files and leaves your two folders alone. It also discards any edits you made to product files, so copy those somewhere first. Then set up your own repository as in the paragraph above.
- If you have `missions/` or `memory/` folders, follow the next paragraph. The migration moves you onto the new history by itself.

**Added or changed a blank form before 14 December 2026?** The forms now live in `tools/templates/` (until 12 December, `core/templates/`), named for what they create: `profile/` (was `me/`), `workspace/` (was `workspaces/{workspace}/`), and `workspace/project/` (was `workspaces/{workspace}/projects/{project}/`), with `person.md`, `week.md` and `workstream.md` as the single-file forms. Put your version under `me/templates/` at the new path, where Marty looks first and updates never reach, moving each file rather than its folder (`tools/templates/README.md` lists every old and new path). `scaffold.py` lists any copy it still finds under the old names.

**Coming from an older Marty** (one with `missions/`, `memory/`, and `people/` folders, before workspaces)? A plain `git pull` may refuse, because onboarding used to write your answers into tracked files. Run the migration straight from the new code instead:

```bash
git fetch origin
git show origin/main:tools/migrate.py | python3 - --workspace "Acme"           # shows the plan
git show origin/main:tools/migrate.py | python3 - --workspace "Acme" --apply   # does it
```

If `git pull` already worked, the new code is in place: run `python3 tools/migrate.py --workspace "Acme"`, then the same with `--apply`.

It backs up anything you edited to `me/_from-old-layout/`, pulls, and moves your data into the new folders:
- memory goes to `me/`
- missions become projects in the workspace you name
- open threads become workstreams
- your settings carry over; check `name:` and `coaching:` in `me/settings.md` afterwards

Then run `/marty-thread-review` on each project to turn the old `**Open:**` markers into tasks.

---

## Design Principles

- **Capture first, never a form.** Defaults do the paperwork, so recording work never interrupts it.
- **Deterministic where possible.** IDs, dates, file copies, and views live in code (`tools/`). The model spends tokens on judgment.
- **One home per fact.** A task lives in `tasks.md`, a decision in `decisions.md`, a pattern in `me.md`. Everything else points to it.
- **Coach from the evidence.** Coaching names what the work shows, with specifics, then gives one instruction, not five.
- **Inner before outer.** When a situation involves both managing yourself and managing others, Marty addresses the inner work first.
- **Composable.** Small single-purpose files. Skills load on demand; core rarely changes.
- **Your Marty is yours.** Your copy is your own repository, data and all. The template only sends updates.

---

## Privacy and Backups

Your data is stored as plain files in `me/` and `workspaces/`, saved with the rest of your Marty in its own repository: on your computer, and on your private `origin` if you set one up. Like any Claude Code session, what Marty reads is sent to Anthropic's API to produce responses (and the optional memory pass sends each exchange to a small model). Check your organisation's policy before keeping work data here, and before pushing it to a repository outside your organisation.

- Claude Code keeps its own session logs (under `~/.claude/projects/`), apart from Marty's folders.
- Raw meeting transcripts are saved beside their notes in `meetings/transcripts/`. Treat them as sensitive: they go to your own private repository with everything else, but a team workspace keeps them on your machine.
- A team workspace is shared: everyone in it can read every file it holds, so nothing private goes there. Its `.gitignore` keeps raw transcripts on your machine.
- Marty drafts messages and reports; it sends or posts nothing unless you explicitly tell it to.
- `repo.py` never pushes to this template (its push URL is disabled), and checks that a GitHub repository is private before its first push there.
- The memory pass's log, locks, and temporary files stay on each machine, out of git.

**Backups.** Your private repository is the backup: each sync pushes your Marty there, data included, with its full history. Without one, back up the Marty folder like any important folder (Time Machine, a synced drive). Never use a GitHub fork of this template for it: a fork of a public repository is always public.

---

## License

MIT
