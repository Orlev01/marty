---
name: marty-onboard
description: First-run setup — you, your workspace, your projects, this week's tasks, then rhythm, sources, coaching, your own repository, settings
---

Set up a fresh Marty, one question at a time. Within about ten minutes the person has their workspace, their projects, and a real task list. Then come the weekly rhythm, connectors, the coaching layer, their own repository, and settings. Run `/marty-onboard` (full), or `/marty-onboard {section}` to redo one section: `you` | `workspace` | `projects` | `tasks` | `people` | `rhythm` | `sources` | `coaching` | `repo` | `settings`.

## When this runs

- Session start detects a fresh clone (no `me/me.md`) and offers it.
- A new user runs it explicitly after cloning.
- An existing user re-runs a single section when something has genuinely changed.

## Guard first

Check whose Marty this is before asking anything. Don't narrate the check.

- **Old layout present** (`memory/me.md`, or a mission folder in `missions/`): this Marty predates workspaces. Stop. Point to the migration: `python3 tools/migrate.py --workspace "<name>"` (a dry run that shows the plan), then the same with `--apply`. Don't onboard over it.
- **`me/me.md` exists and `python3 tools/tasks.py projects` lists a workspace:** this Marty already belongs to someone. Say so, name them (`name:` in `me/settings.md`), and narrow to a single section. Do NOT re-run the full interview.
- **`me/me.md` exists but there's no workspace yet:** an onboarding was interrupted. Resume at section 2.
- **No `me/me.md`** (whether or not `workspaces/` exists): proceed.

## Interview protocol

One question at a time. At most ONE follow-up per answer, and only when the answer is too vague to act on. Every question is skippable: "skip" moves on and the default stands. Write files as each answer lands, and show the write, so the person learns the approval loop by living it. Keep moving. The first four sections are the product; don't let them drag.

Right after the welcome, open the paste door: "If it's easier, paste anything (your LinkedIn, a bio, a project brief, your to-do list) and I'll draft from it for you to correct." Correcting beats composing.

### 0. Welcome (no question)

A few plain sentences:
- Marty keeps your projects moving (tasks, meetings, weekly plans and reports) and coaches you along the way.
- Your data is stored as plain files in `me/` and `workspaces/`, beside the app. They save to private repositories of yours if you set them up, or stay on this computer, never in the public template.
- Like any session with your agent, what Marty reads is sent to the agent's model provider to produce responses (and the optional memory pass, in Claude Code, sends each exchange to a small model). Check your organisation's policy before keeping work data here.

### 1. You

"What should I call you, and what's your role?"
→ `python3 tools/scaffold.py me --name "{name}"` (creates `me/` from `tools/templates/profile/`). If they mention their pronouns, set `pronouns:` in `me/settings.md`; don't ask, and don't guess from the name (the default is they/them).
→ This first script call may bring your agent's approval prompt (Claude Code has Marty's tools pre-approved in `.claude/settings.json`). If it does, say in one line that approving `python3 tools/scaffold.py` for good now, and `python3 tools/tasks.py` in section 4, keeps setup fast; both only write under `me/` and `workspaces/`.
→ Add a dated Onboarding entry to `me/me.md`: how they describe their work and how they say they operate, in their words. It's a behavioural log entry, not a profile. Write at least a one-line dated entry even if they skip, so the log starts from how they arrived.

### 2. Your workspace

If `python3 tools/tasks.py projects` already lists a workspace (made with `/marty-new-workspace` before onboarding), confirm it instead of creating one. If a teammate has shared a team workspace with [client], join it with `/marty-team join {url} {ws}` instead, where `{ws}` is the workspace's name the teammate gives (its `team.md` records it). Otherwise:

"Where does most of your work happen: a company, a client, your own business? Or is this for personal projects?"
→ `python3 tools/scaffold.py workspace {slug} --name "{Name}" --kind "{kind}"` (kind: company, client, own business, personal, or other)
→ Skipped: projects and tasks need a workspace, so create one named Work (`python3 tools/scaffold.py workspace work --name Work --kind other`) and say so in one line.
→ Write their role from section 1 into the role section of `workspace.md`. For a company, if they haven't said who they report to, that's the one follow-up: set `report_to:` and add it to the role section.
Mention in one line that more workspaces come later with `/marty-new-workspace` (a second client, a side business). Don't create them now.

### 3. Your projects

"What projects are you driving right now? Names and a line on each; one to three is plenty."
→ For each: `python3 tools/scaffold.py project {ws} {slug} --name "{Name}" --goal "{their line}"`. Defaults handle the rest: active, on track, owned by them, no target date.
Don't ask for milestones, success criteria, or kill criteria here. No projects is fine too: their tasks go on the workspace list, and projects can come later.

### 4. What's on your plate

"What's on your plate this week? Anything you owe someone, anything due, anything you're waiting on. List it however it comes."
→ Turn it into tasks following `core/tasks.md`:
- one task per action
- owner, due, and for taken from their words; priority only from urgency words they actually used
- the project chosen by topic, or the workspace list when unclear
- defaults for everything else

Add them all in one batch (`core/tasks.md`: write `workspaces/.batch.json`, then `python3 tools/tasks.py add-batch --file workspaces/.batch.json`), then run `python3 tools/tasks.py brief` and show it. Ask "Anything wrong or missing?" (that's the follow-up) and apply fixes with `set` / `add` / `drop`.
This is the moment the product clicks. Make it fast and accurate, and don't comment on the list's size or shape yet.

### 5. Key people (optional)

"Who are the two or three people who matter most to this work? Your manager, a key stakeholder?"
→ For each: `python3 tools/scaffold.py person {ws} {firstname-lastname} --name "{Full Name}" --role "{role}"`, and a link under **Key People** in `workspace.md`. Ask for a surname only if they gave a first name. Fill the profile only with what they said about the person; their tasks stay in the task lists.

### 6. Rhythm

"When do you want to plan your week, and when to review it? The default is Monday and Friday."
→ `plan_day` / `review_day` in `me/settings.md`. One weekly plan covers every workspace.
"Do you send anyone a regular status update?"
→ If yes, fill `report_to`, `report_cadence`, `report_day`, and `report_format` (if they describe it) in `workspace.md`, and say `/marty-report` drafts it from the week's tasks.
Confirm what was set in one line.

### 7. Sources

Check which connectors this environment actually has: calendar, Slack or another chat, Notion, a tracker (Linear, Jira, GitHub), meeting transcripts (Granola, Google Meet). Do a cheap read or look at what's configured; don't guess. Say which are live and what each unlocks:
- **Calendar:** the meeting check at session start, and `/marty-prep`.
- **Chat:** `/marty-reconcile` and `/marty-prep`.
- **Tracker:** task links and reconcile.
- **Transcripts:** `/marty-process-transcript`.

Connectors are optional and set up in your agent itself (the README explains how); Marty uses whatever is connected and skips the rest. If [client] joined a team workspace, run `/marty-sources connectors`: it lists the tools the team uses and the exact step to connect each in this agent. Offer to list their own tools (a calendar) with `python3 tools/sources.py connector-add {name} --mine …`, so a second computer knows what to set up.

If they want sources registered: DMs and the calendar go in the workspace's `sources.md`; a project's channels, docs, and tracker go in its `sources/registry.md`. Material in folders elsewhere on the machine (a code repo, a data folder, research) can be registered too, and so can links (a claude.ai document, a Figma file), each with what it holds and when to look there (`/marty-sources add`).

### 8. Coaching

One short intro: "Marty also coaches. It notices what your work shows (what slips, what you avoid, where you over-commit) and holds you to your own standards. Three questions, now or later?" Later → set `coaching: light` in `me/settings.md` as a visible edit (what light means: `core/coaching-posture.md`) and say so in one line; `/marty-review` offers the questions in a week or two, and the contract question sets the level for good. Now → one at a time:

1. **North star.** "A year from now, what do you want to be true about how you work? Not the title: the capability." Follow-up if abstract: "What does that look like on an ordinary Tuesday?" → rewrite `me/north-star.md` in their words, short. It's a bearing, not an essay.
2. **Values.** "Name two to four principles you actually believe, in your words. When you break one, I'll name it." Follow-up if needed: "Tell me one time a value on that list cost you something." → rewrite `me/values.md`: each value in their words, one sentence on what violating it looks like, and an audit hook.
3. **The contract.** "When I disagree with you, how do you want it: blunt and up front, or raised once and dropped? And should I coach in the moment, or save it for the weekly review?" → `disagreement: upfront` or `once` and `coaching: standard` or `light` in `me/settings.md`, plus a dated contract note in `me/me.md`.

### 9. Your own repository

Check first, without narrating it: is `me/` already a git repository with a remote, and does any workspace of theirs (one without a `team.md`) have a `- repo:` line in `me/workspaces/{ws}.md`?
- **Not a git clone** (the Marty folder was a downloaded ZIP, say): explain in two sentences that updates need a `git clone` of Marty, and move on.
- **Already set up:** say so in one line and move on.
- **Otherwise,** a few plain sentences: the Marty folder is the app, and it never saves their data. `me/` can save to a private repository of their own (GitHub, GitLab, anywhere), and Marty then saves and pushes it at each session start and at `/marty-update`. That's a backup with full history, and the way to use Marty on a second computer (`python3 tools/repo.py restore {url}` there). A workspace of their own can have a private repository too; a team workspace already has one. Without one, a folder stays on this computer only.
- **Work data:** if the workspace is an employer's or a client's, say to check that organisation's policy before its data goes to a repository of their own.
- **Ask:** "Do you have, or want to make, an empty private repository for `me/`?" Creating one is outside this machine, so they do it: completely empty (no README, `.gitignore`, or license), never GitHub's Fork or "Use this template" (a fork of a public repository is public), and a repository this computer can push to (for GitHub, `gh auth login` once, or an SSH key). Then they give the URL.
- **With a URL:** run `python3 tools/repo.py setup --me {url}` and show the plan it prints. On their yes, run the same with `--apply`, then `python3 tools/repo.py sync`. Setting it up is their standing go for the automatic pushes; `repo_sync: off` in `me/settings.md` withdraws it. Then ask once whether their workspace should have one too, with the same rules and the same plan-then-`--apply` steps: `python3 tools/repo.py setup --workspace {ws} {url}`.
- **Without one:** saves stay on this computer. They can add a repository any time with `/marty-onboard repo`.

### 10. Settings, one at a time

Explain each in two or three plain sentences, ask on or off, and apply their choice as a visible edit to `me/settings.md`. Skipping keeps the default. One decision per turn, never a wall of options.

**`memory_mode`** (default `manual`): the background memory pass. It's Claude Code only, and optional: in another agent, skip it and `memory_pass_model`.
- **What it does:** after each exchange, a Claude Code Stop hook detaches a cheap-model pass. It catches commitments, decisions, and patterns the conversation didn't stop to write down, and adds them, including new tasks. The live conversation never waits on it.
- **The limits are enforced in code:** it can only add to memory files and task lists (append-only), never complete or delete anything, at most 3 edits per pass. Every run logs one line to `me/memory-pass.log`, which session start surfaces.
- **The cost:** one small model call per exchange, which sends that exchange to the model. It also needs the `claude` CLI on PATH.

If they want it on, show BOTH edits before making either: the Stop hook in `.claude/settings.local.json` (exact JSON in "Hook setup" in `tools/README.md`; merge the `hooks` key into the existing file, keeping `permissions` and everything else, and show the merged result), and `memory_mode: auto`. Get an explicit yes for each. Tell them the off-switch is one line: `memory_mode: manual`.

**`memory_pass_model`** (default `claude-haiku-4-5`): only raise this if they turned auto on. Leave it unless they have a reason.

**`calendar_at_session_start`** (default `on`): Marty glances at today's calendar to shape the opening ("Dana in 90 minutes, want to prep?"). It only does anything if section 7 found a calendar connector.

**`transcript_source_granola` / `_gmeet` / `_notion`** (default `ask`): when `/marty-process-transcript` runs with nothing pasted, Marty lists recent meetings from each connected source and lets them pick.
- `ask` never processes anything they didn't choose.
- `auto` pulls the latest and says what it pulled.
- `off` stops mentioning that source.

Only raise this if section 7 found one of these connectors; one decision covers all three.

**Task defaults:** don't walk them. Say in one line: "Task defaults (priority P2, 'due soon' within 7 days, stale after 14 days untouched, a nudge after 5 days waiting) live in `me/settings.md`. Change them any time."

### 11. The daily loop (teach, then stop)

The habits that make Marty compound. One line each: what it does, and when to reach for it.

- **Session start** is automatic: Marty runs the brief and leads with anything urgent; otherwise it waits for you.
- **Just say it:** "I'll send Dana the deck Friday" becomes a task. `/marty-task` handles quick capture and updates ("WEB-4 done", "WEB-7 to Monday").
- `/marty-status`: what you owe, ranked, and who's waiting on whom. At the start of a work block.
- `/marty-prep {name}`: two minutes before a 1:1.
- `/marty-process-transcript`: right after a meeting. Notes, tasks, decisions, people, filed.
- `/marty-update`: before stepping away. Anything that lives only in the chat is lost when the chat ends.
- `/marty-plan` and `/marty-review` on the days you chose. The weekly loop, and where the coaching gets its evidence.
- `/marty-report`: a paste-ready update for your manager. It's a draft: you send it.
- `/marty-skills`: everything else.

### 12. Power tools (mention, don't demo)

One breath each:
- `/marty-roadmap` maintains milestones.
- `/marty-reconcile` pulls registered sources and proposes task updates.
- `/marty-thread-review` is the weekly hygiene pass.
- Those last two run only when you type them; Marty suggests them but never starts them itself.
- **Another session:** if your agent can message another session (in Claude Code, `/peers` lists them), Marty can talk to one on this machine by name, to red-team a plan, split work, or get a second view. They just ask.

### 13. Close

Run `python3 tools/tasks.py brief` one more time and show it. Then one short paragraph:
- what got written where, and whether `me/` now saves to a repository of their own
- which settings they chose
- what's still a template (values or north star, if skipped)
- that this is Marty at its least useful: task history and memory compound, so the first week is the flattest it will ever be

Then wait mode.

## Re-running one section

`/marty-onboard {section}` runs only that section's questions against the existing files. It edits in place and never recreates. `projects` adds projects to an existing workspace. `tasks` runs another brain dump. `you` can't rename anyone through the script: to change the name, edit `name:` in `me/settings.md`.

## What this does NOT do

- Invent values, goals, projects, tasks, or people [client] didn't state.
- Overwrite an existing `me/` or workspace. The scaffold refuses, and re-runs edit in place.
- Change a setting or edit your agent's settings (such as `.claude/settings.local.json`) without an explicit yes to that specific edit.
- Create a repository for [client], or push anywhere but the repositories they gave.
- Run the full interview on an already-onboarded Marty, or on an old-layout one (that's `tools/migrate.py`).
