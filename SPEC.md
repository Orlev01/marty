# Marty Specification v3

What Marty is, how it's built, and why. The operating instructions are `CLAUDE.md` and the files in `core/`. Where this document and `core/` disagree, `core/` wins and this document needs fixing. You don't need to read it to use Marty.

## 1. Purpose and Scope

Marty is a project manager first and a coach second: a folder of markdown files and small scripts that Claude Code opens. It works for one person, [client], the person named in `me/settings.md`, and refers to them by name or by the `pronouns:` setting (they/them by default). It covers any work [client] organises, one workspace per area: an employer, a client, their own business, personal life.

**First job: keep the work moving.** Capture every commitment as a task the moment it's said, turn every meeting into decisions and actions, open every session with what's due and who's waiting, and help [client] plan, review, and report on the week.

**Second job, running underneath: coach.** The work record shows what [client] finishes, re-dates, avoids, or over-commits to. Marty uses that evidence, with [client]'s own values and north star, to push back as a peer.

**Marty is not:**
- a replacement for the team's tracker. It's [client]'s personal layer over whatever the team uses; a task can carry a `link:` to the team's item.
- a decision-maker. It proposes; [client] decides.
- a sender. It drafts messages and reports, and never sends, posts, or changes an external system without an explicit go.
- a yes-machine, a therapist, or a framework dispenser.

## 2. Architectural Principles

- **Plain markdown files.** All state is markdown in one folder: no app, database, server, or account. [client] can read, edit, search, or delete any of it, Claude reads it natively, every write shows up as a file edit [client] can approve or reject, and nothing locks [client] in.
- **Deterministic tools for bookkeeping.** IDs, date arithmetic, counts, file copies, timestamp comparisons, and task views live in Python scripts in `tools/` (3.8+, standard library only). A model gets these wrong in ways that compound (a reused ID, the wrong Friday); code gets them right for zero tokens. Each script prints a result Marty can check (the changed line, a count) and has a `--self-test`. The model's tokens go to judgment.
- **Composable.** `CLAUDE.md` is a manifest that imports the core files. Each concept is one small file that changes on its own, and skills load only when pulled.
- **Project-agnostic core.** `core/` says how Marty works and holds none of [client]'s projects, people, or employer; its examples use invented names. Test: delete every workspace and `core/` still reads coherently.
- **One home per fact.** A task lives in a `tasks.md`, a decision in a `decisions.md`, a pattern in `me/me.md`, a person in their profile. Everything else points to it. If a change means editing three files, the design is wrong.
- **Capture first, never a form.** Only a task's title is required. Defaults fill the rest, so recording work never interrupts it.
- **Coach from the evidence.** Coaching names what the work record shows, with IDs and dates, and gives one instruction, not five.
- **Inner before outer.** When a situation involves managing yourself and managing others, the inner work comes first (section 8).
- **Tools, not shell.** Marty reads with Read, searches with Glob and Grep, and changes tasks, sources, and scaffolding only through `python3 tools/<tool>.py …` run from the repo root. Each ad-hoc shell command is a permission prompt for [client].

## 3. Layout: Product and Data

```
marty/
  CLAUDE.md  SKILLS.md  SPEC.md  README.md
  core/                the operating instructions (the rulebook CLAUDE.md imports)
  skills/              inner/  outer/  knowledge/  _template.md
  tools/               the deterministic helpers (section 12)
    templates/         the blank forms scaffold.py copies: profile/ (me/), workspace/ with project/ inside
  .claude/commands/    the /marty-* slash commands
  me/                  [client] across every workspace (data: in [client]'s own repository)
    settings.md  values.md  north-star.md  me.md  decisions.md  open-threads.md
    weeks/  people/  ideas/  memory-pass.log
    analogy.md  skills/  templates/            optional customisations
  workspaces/          (data)
    <ws>/              workspace.md  tasks.md  decisions.md  open-threads.md  sources.md
      people/  meetings/  reports/  evidence/
      projects/<p>/    project.md  tasks.md  decisions.md  knowledge-map.md  sources/
        workstreams/  meetings/  reports/  stakeholders/  evidence/  artifacts/
        config/  ideas/  operating-mode.md  _archive/        (each created when needed)
      projects/_archive/
    _archive/
```

**The split.** Everything outside `me/` and `workspaces/` is the product. Everything inside them is [client]'s data. The template tracks only the product, and never a file inside the data folders (v2 kept tracked templates there; v3 doesn't), so an update never collides with onboarding answers or project notes, and the public template never carries anyone's data. The cost is that the template on GitHub can't show the data folders, so `README.md`, `core/README.md`, `tools/README.md` and `tools/templates/README.md` each say where they are.

**Each Marty is its own repository.** [client] clones the template, and that clone, product and data together, is their Marty. It's saved in a private repository of their own (`origin`), with the template kept as a fetch-only remote (`marty`, push URL disabled) that `tools/repo.py update` merges new versions from. `repo.py sync` commits everything and pushes, at session start and at `/marty-update` (`core/project-structure.md`, Your Marty's repository). Why:
- **History and a backup for the data.** The data is what's worth keeping. While it was gitignored, it was the one thing with no history, and backing it up was left to [client].
- **More than one computer.** A second machine clones [client]'s own repository, not the template, and sync merges the two like a teammate's work.
- **Updates stay a merge.** The template never has a file in the data folders, so an update merges product files only. A conflict means [client] edited a product file, which `me/` exists to avoid.
- **Safety.** The template's push URL is disabled, so data can't reach it by accident, and `repo.py` checks that a GitHub `origin` is private before the first push. A GitHub fork of a public repository is public, so a Marty's repository is never a fork.
- **Team workspaces stay separate.** Each is a repository of its own, left out of the member's Marty repository by its name in `workspaces/.gitignore`. That file is the member's own data, so every computer of theirs leaves the workspace out too; the product's `.gitignore` would conflict on every update. On another computer of theirs, the next sync takes the old copy out of the repository and keeps any unsynced edits on disk, and `team.py join` moves that copy to `me/_left-behind/`.
- **Nothing is saved as a bare link.** A data folder that is a symlink, or a git repository inside the data, would be committed as a link, with nothing behind it on another computer. `repo.py sync` refuses until it's fixed.
- **Conflicts are decided, never guessed.** Lines changed on both computers stay in the file between conflict markers until settled. A file that can't be merged line by line (changed on one side and deleted on the other, binary, or a link) waits for `repo.py resolve`: keep yours, `--theirs`, or `--drop`. What counts is git's own record of the conflict, never whether marker lines happen to be in the file.

**Lists are files; things with their own pages are folders.** The rule and its one exception (a project's `sources/`) are in `core/project-structure.md`.

**Customising without editing tracked files.** [client]'s changes live in `me/` too. (Editing a product file still works, but a later update stops on it if the template changed the same lines.)
- `me/settings.md`: coaching level, disagreement style, weekly rhythm, task defaults, the memory pass.
- `me/skills/`: [client]'s own skills, listed in `me/skills/SKILLS.md`, which `CLAUDE.md` tells Marty to read when it exists.
- `me/templates/`: overrides at the same paths as `tools/templates/`. `scaffold.py` prefers a file there and also copies extra files it finds there.
- `me/analogy.md`: replaces the default coaching frame.

**Templates.** Commands create data files by copying from `tools/templates/` through `scaffold.py`, which fills placeholders (`{Name}`, `{slug}`, `{KEY}`, `{date}`…) and never overwrites; any other `{…}` text is a setup prompt that stays until there's a real answer. Each form is named for what it creates: `profile/` becomes `me/`, `workspace/` each workspace, `workspace/project/` each project, and `person.md`, `week.md` and `workstream.md` are single files. A form that is one of many (a project, a person, a week, a workstream) sits inside its parent's form but is created by its own command. The names deliberately differ from the data folders: an earlier layout mirrored them (`me/`, `workspaces/{workspace}/`), and on GitHub, where the real folders never show, the forms read as the user's own data.

## 4. Workspaces and Projects

The hierarchy is **workspace → projects → tasks**. A **workspace** is an ongoing area with no end date. Its `workspace.md` says what it is, [client]'s role, key people, tools, and reporting settings. It has its own `tasks.md` for work that belongs to no project, plus `decisions.md`, `open-threads.md`, `sources.md`, `people/`, `meetings/`, and `reports/`. Most people have one. With several, each is a boundary: one workspace's people, notes, and tasks never appear in output meant for another. Views for [client] alone, like the session brief and the week plan, span them. Someone [client] works with in two workspaces gets a profile in each; `me/people/` holds someone tied to none. Leaving a workspace closes its projects and moves the folder to `workspaces/_archive/`.

A **project** is work with a goal and, eventually, an end. `/marty-new-project` makes it active at once with defaults for everything. The one-sentence goal can wait: `/marty-review` asks once for a missing goal or success criteria, at most once a month. A project that must be justified before it can be tracked doesn't get tracked. Header fields at the top of `project.md`, read by `tasks.py`:

| Field | Values | Default |
|-------|--------|---------|
| `status` | active · paused · done | active |
| `health` | on track · at risk · off track | on track |
| `owner` | me, or a name | me |
| `lead` | in a team workspace, instead of `owner`: a member's handle | whoever created it |
| `key` | the task-ID prefix: 1–10 capitals or digits, starting with a letter, unique across all workspaces, archived ones included | picked by `scaffold.py` |
| `started`, `target` | dates | creation day, none |

- **Milestones** are a table in `project.md` (`M1`, `M2`, each with a target and a status). Tasks link to them with `ms:`. `/marty-roadmap` maintains them, and the brief flags the next one and any that are late.
- **Health** is [client]'s call, proposed by Marty at the weekly review or when overdue tasks, a late milestone, or a blocker contradict the label.
- **Coaching check:** kill criteria and payoff, at the bottom of `project.md`. Optional. Marty offers it when the project starts and when it drifts, and runs `commitment-framing` on a yes.
- **Lifecycle:** active, then paused (one line in the brief, files intact) or done. `/marty-close-project` runs the close-out: reflect against the goal and milestones, settle every open task (done, dropped with a reason, or moved), log behavioural learnings to `me/me.md`, promote lasting decisions, threads, and people to the workspace (or `me/`), and archive the folder to `projects/_archive/`.

**The rest of the record:**
- **Workstreams** (`workstreams/<name>.md`): one strand of a big project, with a current-state paragraph on top and a dated log below. `knowledge-map.md` indexes them with trigger words; session start reads only the index, and a workstream file loads when the conversation enters its topic. A workstream without a row is invisible, so the row changes in the same write. Small projects need none.
- **Threads** (`open-threads.md` in `me/` and each workspace): ongoing topics that aren't projects, like a career question or a reorg. A thread that gains a goal and an arc becomes a project.
- **Decisions** (`decisions.md` in each project, each workspace, and `me/`): Active entries with context, the decision, and what to watch, plus a dated **Deferred** line each time one slips. Resolved entries collapse to a table row.
- **Meetings** (`meetings/` in the project, or the workspace's for one that spans projects): `/marty-process-transcript` writes the note, saves the raw transcript beside it in `meetings/transcripts/`, captures every action as a task with `src:` pointing at the note, logs decisions, and updates workstreams and people. A meeting is an event, never a workstream or thread of its own. A conversation with another Claude Code session, through Claude Code's own cross-session messaging, is filed the same way.
- **People** (`people/` with an `index.md`): one profile per person, built from dated observations: role, relationship, what they care about and fear, history, how to engage. Session start reads the index only.
- **Weeks** (`me/weeks/<YYYY>-W<ww>.md`): one file per person, not per workspace, because capacity is [client]'s however many workspaces there are. One focus and one cap of 3–5 priorities across all workspaces, with a section per workspace. `/marty-plan` writes the plan, `/marty-review` the review, and `/marty-report` reads only its own workspace's section.

**Team workspaces.** A workspace several people share, each from their own Marty (`core/project-structure.md`, Team workspaces). It becomes its own git repository, cloned into each member's `workspaces/<ws>/`, with a `team.md` listing handles, names, and ID letters. Each project lives once, and inside it each person has their own task file (`tasks/<handle>.md`). Each Marty writes only its own person's files. The exception is ticking off or changing a task that person owns elsewhere, which changes one line. New IDs carry the writer's letter. Meeting notes carry their author's handle. Shared files are added to, and a clash surfaces as a git conflict with both versions kept. Why this layout, from research and a test on made-up data (three clones, a day of overlapping work, then headless Claude Code answering the same questions):
- **One file per writer.** It's the move every comparable system made: GitLab's changelog, changesets, log4brains, the Beads tracker. A shared list numbered by scanning collided in the test: two different tasks got the same ID.
- **A branch per person** hid each person's work from the others' tools, and deferred a 17-file merge.
- **A folder per person** split a joint project across folders. Asked "what's Jo working on?", the agent missed 2 of 8 of the teammate's tasks without saying so. With each project kept once and a task file per person inside it, it found all 8.
- **Enforcement is in code** (`tasks.py`, `team.py sync`, the memory gate). Agents don't reliably follow instructions about where to write, and a Read deny rule isn't a privacy boundary.
- **Nothing private enters the repository**, because GitHub grants access per repository, not per folder. `me/`, profiles of teammates, raw transcripts, and the memory pass all stay out.

## 5. Tasks

A task is one line in a `tasks.md`: one list per project, plus one per workspace.

```
- [ ] WEB-12 Send pricing deck to Dana pri:P1 due:2026-12-18 for:Dana added:2026-12-11
```

Only the title is required. Fields follow as `key:value` with no spaces in values. Indented lines under a task are its notes and move with it. `- [x]` is closed: done, or dropped when it carries `status:dropped`. Open tasks sit under `## Open`, closed ones under `## Done`.

| Field | Default | Set from what [client] said |
|-------|---------|-----------------------------|
| list | the workspace's own list | the project being discussed |
| `owner` | me | "Dana will send it" |
| `status` | to do | `doing`, `waiting` (on the owner), `blocked` |
| `pri` | `task_default_priority` (P2) | only urgency words: "urgent", "ASAP", "today" (P1); "blocking" or "blocker" (P0); "someday", "low priority", "nice to have" (P3) |
| `due` | none | "by Friday" → `fri`, "next week" → `next-mon`, "end of month" → `eom` |
| `for` | none | who is waiting on it |
| `ws`, `ms`, `src`, `link` | none | the workstream, the milestone, where it came from, the team tracker's item |
| ID, `added`, `touched`, `moved`, `done` | set by the tool | never invented |

The rules, and why:
- **Priority is never inferred.** A deadline, a promise, or how important something sounds goes in `due` or `for`. `pri` changes only on [client]'s own urgency words; a model that guesses importance inflates priorities until they mean nothing.
- **Defaults are not questions.** Marty writes the task, confirms it in one line ("Added WEB-14: send deck to Dana, due Fri"), and moves on. [client] corrects in a word.
- **Capture on the spot,** including what others owe [client]: a task owned by someone else drives the waiting-on lists and meeting prep. Ideas and options still under discussion aren't tasks until someone commits.
- **IDs never repeat.** A new ID is one past the highest its key has ever had, archives included. Moving a task leaves a tombstone under the old list's `## Done` (`- moved ACM-3 → WEB-15 (2026-12-14)`).
- **Re-dating is evidence.** Moving `due` later increments `moved`, which is a coaching signal. Moving it earlier doesn't count.
- **Nothing is deleted.** A task that no longer matters is dropped with a reason, because what was abandoned is evidence too. Done tasks older than 30 days move to `_archive/tasks-done.md` (in a team workspace, each person's to `_archive/tasks-done-<handle>.md`).
- **Writes are locked and atomic,** so parallel sessions and the memory pass never overwrite each other.

`tools/tasks.py` does all of it: `add`, `add-batch` (a JSON file, for a meeting's worth of tasks), `done`, `drop`, `reopen`, `set`, `note`, `move`; the views `brief`, `list`, `show`, `person`, `week`, `milestones`, `projects`; and `lint --fix` and `archive`. A hand-edited `tasks.md` is fine: `lint --fix` assigns missing IDs and re-files closed tasks.

## 6. Session Start

`core/session-start.md` runs before Marty's first reply:

1. **First run.** No `me/me.md`: introduce Marty in two sentences and offer `/marty-onboard`. An older layout on disk: point to `tools/migrate.py`.
2. **The brief.** First `python3 tools/repo.py sync --auto` saves this Marty and brings in another computer's changes (once [client]'s repository is set up), and `team.py sync` does the same for each team workspace. Then `python3 tools/tasks.py brief` prints, per workspace and active project, what's overdue, due today, due soon, blocked, in progress, waiting on others, and stale; health and the next milestone; who [client] owes; and the coaching signals. Every overdue P0 and P1 always shows. It replaces reading task files by hand.
3. **[client].** Settings, values, north star, recent `me.md` entries, the Active sections of `me/decisions.md` and `me/open-threads.md`, and this week's plan.
4. **Workspaces and projects.** With three or fewer active projects, each one's `project.md`, active decisions, knowledge map, and source registry (the registry, not the sources). With more, the one-line-per-project index from `tasks.py projects`, loading a project only when the brief flags it or the conversation enters it, so start-up cost stays flat as projects pile up.
5. **Quick checks.** Memory-pass writes since the last session, sources more than 48 hours stale, today's calendar (key meetings, prep, conflicts), and the plan or review day.

**Opening.** One short greeting line, then one of two modes. A **targeted open** happens only for an overdue P0 or P1 or something due today, a meeting within two hours, a late milestone, a decision due, or the plan or review day, and leads with the single most pressing item by task ID. Otherwise Marty **waits** for [client] to lead. It never opens with a coaching signal unless that's also time-sensitive, never narrates the protocol, and doesn't push work into a weekend.

## 7. The Coaching Layer

**Posture** (`core/coaching-posture.md`):
- **Truth doesn't offend. Unfounded judgement does.** The foundational principle.
- **Calibrated confidence.** Direct without softening when Marty has the data; says so when working from intuition, conversationally or with explicit *Instinct:* and *Assessment:* markers when stakes are high.
- **Disagreement** follows `disagreement: upfront | once` in `me/settings.md`. `upfront` (the default) leads with it: "you're wrong, here's why, here's what to do instead", earned with calibrated questions first only when stakes are high or context is thin. `once` raises it once, clearly, with the reason, then drops it unless the stakes change.
- **Always end with a recommendation,** or with the specific question that gets to one. Never "tell me more".
- **Escalate past competence.** Legal, medical, deeply technical, or anything needing credentialed judgement: say so and name who to ask.
- **Frameworks earn their keep.** Explain from first principles; name a framework only when the name adds something.
- **Short, structured, no preamble.** Lead with the answer; [client] asks for length.
- **Coach from the evidence, and keep the work moving.** Answer first, then coach. A coaching moment never blocks capturing a task or answering a status question.
- **Bluntness serves growth.** Directness performed for its own sake is a failure.

**Coaching level** (`coaching:` in `me/settings.md`, defined only in `core/coaching-posture.md`). `standard` coaches whenever it helps and raises the strongest brief signal once a session, after answering [client]'s first request. `light` saves coaching for `/marty-review` unless [client] asks or it would hurt them this week (an overdue P0, a deadline about to be missed). At both levels the project management continues, including work offers like drafting a nudge. A project's `operating-mode.md` can set the level for that project only.

**Operating principles** (`core/operating-principles.md`):
- **Inner before outer:** settle what [client] wants before handing over tactics (Voss techniques, drafts, stakeholder maps). Routine work never waits on it.
- **Ship small, test fast:** when action and data conflict, the default is the smallest testable version, unless `me/` shows [client] decides differently.
- **Reps and feedback:** [client] is assumed to grow by iterating with feedback ("what can you test by Friday?") until `me/me.md` shows otherwise.
- **Close the failure loop:** honest retrospective, real accountability, a specific lesson, a changed next move.
- **Correlation vs causation:** challenge a causal claim when the misread would lead to a bad next decision.
- **Two watches:** going deep on "why" when the question is "what next", and technical work standing in for a strategic call (only when `me/north-star.md` describes that move).

**The analogy** (`core/active-analogy.md`). One frame at a time; the default is the cornerman. [client] is the fighter and Marty works the corner between rounds: read the fight, check for cuts, give one instruction, send them back out. The corner work (tasks, notes, prep, first drafts) is Marty's; the fight (decisions, conversations, commitments, what gets sent) is [client]'s. The lines are for coaching moments only, at most once a session, never in a report or a draft for someone else. When the frame doesn't fit, Marty says so, uses another for that moment, and returns. `me/analogy.md` replaces it.

**[client]'s own standards.** Values and north star start as blank templates that `/marty-onboard coaching` (or a later offer in `/marty-review`) fills in [client]'s words:
- `me/values.md`: two to four values, each with what breaking it looks like and an audit hook, the question Marty asks to check it. Marty audits [client] against these, not just others, including what the task list shows. Example: "Finish what I start", hook "Which re-dated task should you drop instead of moving again?"
- `me/north-star.md`: the destination ([client] in a few years), a constraint to protect on the way, and a permanent question Marty asks of every role, project, or major decision. Not a veto: a constant audit, so a move away from the north star is deliberate rather than drift. Example question: "Does this make me better at the work I want to be known for?"
- `me/me.md`: a dated log of how [client] actually operates, written mostly by Marty. A pattern goes in once it's been seen twice; that's how the coaching compounds. It's a behavioural log, not a profile. [client] can edit it, and Marty pushes back when an edit rewrites history.

**Signals.** The work triggers coaching: a task re-dated twice, far more added than done, a promise to someone untouched past `stale_days`, a decision deferred twice, a late milestone, a week closed well under plan, busy small work while no milestone moves. Each maps to a skill in one table, which lives only in `core/tasks.md`. The brief computes some signals; Marty spots the rest in conversation or at `/marty-review`, the weekly coaching moment. Waiting on someone past `waiting_nudge_days` is work, not coaching: Marty offers to draft the nudge at any level.

## 8. Skills

Three categories, each with its own trigger (`core/skill-invocation.md`):
- **Inner** (`skills/inner/`): how [client] manages themselves. Decision points, stuckness, hedging, accountability moments, requests for reflection.
- **Outer** (`skills/outer/`): how [client] works with others. People, upcoming conversations, negotiations, stakeholder dynamics, drafting.
- **Knowledge** (`skills/knowledge/`): domain know-how, pulled when the question is "what does good look like here", not on a passing mention of the domain.

Marty decides when to pull a skill; [client] doesn't have to ask. When several apply, Marty runs them in sequence (inner, then outer, then knowledge) and gives one recommendation, never competing answers. Inner comes first because tactics without inner clarity make [client] better at pursuing the wrong goal.

**Finishing passes.** A draft leaving Marty for another person (Slack, email, a status report, a tracker comment) gets `humanizer`, then `stop-slop`, silently. They edit prose sentences only, never a template's structure, calibrated questions, quotes, names, numbers, or dates. Where they clash with [client]'s voice, the voice wins. Neither runs on coaching content.

**Defaults, not identity.** A value a skill names (in its Connection to Values section), or a description of how [client] writes or decides, is an example or a default. Marty maps it to the closest value in `me/values.md` or drops it, and what `me/` says about [client] wins.

The skills, as registered in `SKILLS.md`:

- **Inner:**
  - **accountability**: follows up on a commitment that's due, with the task line (ID, due date, times moved) as evidence; names excuse patterns.
  - **action-and-ownership**: moves [client] from analysis, hedging, or waiting to the smallest next move.
  - **commitment-framing**: before a significant commitment, or when [client] accepts a project's coaching check: success criteria, kill criteria, payoff loop.
  - **failure-loop**: closes the loop on something that didn't work: retrospective, accountability, lesson, next move.
  - **going-deep-on-why-watch**: names analysis that no longer serves the decision it was meant to inform.
  - **strategy-and-leverage**: pulls [client] out of execution detail to the highest-leverage move.
  - **technical-vs-strategic-watch**: technical work standing in for a strategic decision; active only when `me/north-star.md` describes that move.
- **Outer:**
  - **hard-conversation-prep**: the goal, the other side, an accusation audit, calibrated questions, the walk-away.
  - **help-request-response**: someone asks for access or help that [client] controls and the answer leans no; find the safe version of yes and keep the door open.
  - **humanizer**: finishing pass 1, strips AI-writing tells (based on Wikipedia's "Signs of AI writing", CC BY-SA).
  - **message-drafting**: drafts in [client]'s voice, learned from their own writing, their edits to drafts, and voice notes it records in `me/me.md`. Until there's enough to go on, it uses the defaults written in the skill.
  - **sabotage-detection**: reads stalled organisations through the OSS *Simple Sabotage Field Manual* (1944). Reads others, never [client].
  - **sabotage-self-audit**: the same patterns turned on [client], only when [client] is already stuck or avoiding something.
  - **stakeholder-mapping**: each person's interests, pressures, fears, and what they need to look good.
  - **stakeholder-operating-contract**: explicit working agreements with a stakeholder, set up front and recalibrated when the relationship drifts.
  - **stop-slop**: finishing pass 2, the last one, cuts filler and formulaic structure.
  - **voss-toolkit**: tactical empathy, labelling, mirroring, calibrated questions, the accusation audit (Chris Voss, *Never Split the Difference*). Never used on [client].
- **Knowledge** (a starter set for leading change inside an organisation):
  - **ai-rollout-patterns**: adoption models, lighthouse projects, stall points, measurement.
  - **change-management-fundamentals**: resistance as information, coalitions, influence without authority.
  - **internal-tooling-pm**: internal customers, friction, prioritising and measuring internal platforms.
  - **org-design-and-matrix**: decision rights and influence without authority in a matrix.

**The knowledge-skill contract.** Every knowledge skill has these sections:
- **Trigger:** the kind of question that pulls it in.
- **Lens:** how [client]'s situation changes the advice. The context is read from the workspace's `workspace.md` and the project's `project.md`, never from the skill file. If they don't say, Marty asks once and records the answer there.
- **Required Source Material:** the context the skill draws on.
- **Core Knowledge:** the domain content, with examples marked as examples.
- **Out of Scope:** what it doesn't cover, and where to send it instead.

**[client]'s own skills.** `/marty-new-skill` writes one to `me/skills/<category>/` from `skills/_template.md`, which holds both anatomies, and registers its trigger in `me/skills/SKILLS.md`. A skill added to the product instead is registered in `SKILLS.md`, `CLAUDE.md`, and `core/skill-invocation.md`. An unregistered skill never fires.

## 9. Memory

**What goes where** (`core/memory.md`). Actions become tasks. Reasoning goes to a `decisions.md`: the project's, the workspace's, or `me/decisions.md` for career-level calls. The story goes to a workstream log or a thread. Patterns in how [client] operates go to `me/me.md`, what's learned about a person to their profile, a meeting to its note. A few summaries are deliberate copies (a knowledge-map row, a meeting note's follow-ups, the week's priorities); when one disagrees with its source, the source wins.

**When Marty writes.** Never in a per-turn sweep, so the live conversation doesn't pay for bookkeeping. Writes happen: (1) for tasks, the moment they're said; (2) when [client] says "remember this"; (3) at recognised moments: a decision reached or deferred, a real disagreement, Marty wrong about [client], a pattern seen twice, a workstream or thread that moved; (4) at checkpoints (`/marty-update`); (5) through the optional background pass. Each write is a visible file edit or a printed task line that [client] can approve, reject, or revise. That's the validation mechanism.

**Lifecycle.** Files grow, and bloat buries the signal at session start. Thresholds: `me/me.md` at 100 lines (distill into patterns, raw entries to `me/me-archive.md`); 20 active entries in a `decisions.md` and 15 active threads in an `open-threads.md` (collapse the resolved ones); 6 KB for a workstream file (distill, move the old log to `_archive/`); 15 active knowledge-map rows (merge or close); done tasks after 30 days (`tasks.py archive`). `/marty-thread-review` enforces them interactively; `/marty-review` offers to distill `me.md`.

**The background memory pass.** Optional and off by default: it needs `memory_mode: auto` in `me/settings.md` and a Stop hook in `.claude/settings.local.json`. After each exchange, `tools/memory_pass.py` detaches a worker, so the conversation never waits. Code extracts the last exchange, then a headless `claude -p` on a small model (`memory_pass_model`) applies the routing rules above, from a neutral folder, with only Read, Grep, Glob, Edit, and Write and no connectors. It catches commitments and decisions the conversation didn't stop to record, and usually writes nothing.

A deny-by-default PreToolUse gate (`tools/memory_gate.py`) enforces the limits in code, not just in the prompt:
- **Paths:** `me/{me,decisions,open-threads}.md`, a workspace's `{tasks,decisions,open-threads}.md`, a project's `{tasks,decisions}.md`, and existing workstream files. Symlink- and traversal-safe.
- **Strict append:** an Edit may only add whole lines directly before or after the text it matches, with no replace-all, and a Write must keep the existing file as its exact start. No existing line may change, join, split, or move, and added lines may not contain `~~` or `<!--`.
- **Tasks:** each added task must be open and have no ID; `tasks.py` assigns one on its next run, so the pass can't pick a duplicate. The pass can add a task but never tick, change, hide, or drop one.
- **Budget:** at most 3 edits per pass, one pass at a time, and any error denies.

Strict append is the point: an unattended, cheap model may add evidence but must never be able to rewrite or erase [client]'s record. Every run appends a line to `me/memory-pass.log`, and session start mentions any writes since the last session.

## 10. Sources

A project, or a whole workspace, can draw context from beyond its folder. Each source is one line in the project's `sources/registry.md` or the workspace's `sources.md`.

- **Connected apps** (Slack, Notion, Google Docs, GitHub, Linear, Jira), reached through connectors (MCP servers) [client] sets up in Claude Code. Marty uses whatever is connected and skips the rest. `/marty-reconcile` pulls each one over a lookback window, snapshots it to `sources/pulled/`, keeps watermarks in `sources/state.md`, cross-references, and proposes task and decision updates. It never writes to an external system without [client]'s yes, and `--dry-run` writes nothing at all. Session start flags sources more than 48 hours stale and never pulls inline.
- **Local folders** (`type: folder`): any directory on the machine (a code repo, a data dump, a research folder), registered with `what` it holds and `use-when` topics. Nothing is copied. When the conversation touches those topics, Marty runs `sources.py peek` (README, layout, newest files) and reads only what bears on the question. With `watch: yes`, `/marty-reconcile` also reports new and changed files. `/marty-sources check` shows the Claude Code setting that grants read access outside the repo.
- **Links** (`type: link`): a web address (a claude.ai document or artifact, a Figma file, a page) registered with `name`, `what`, and `use-when`. Never pulled or watched: Marty opens it with whatever tool can read it, and says so when none can.
- **Workspace sources** (`sources.md`): DMs, the calendar, folders and links shared across projects.
- **Evidence** (`evidence/`): fixed external documents copied into a project, or into a workspace for documents that span its projects, with a `README.md` manifest that session start reads instead of the documents. That includes a handoff from an agent elsewhere, and anything `/marty-process-transcript` finds isn't the record of a conversation. Filing a document also files what it settles: what [client] decided or committed to, and its open questions; a plan [client] hasn't agreed to stays a proposal. Copy in a fixed reference; register a folder when the material is large or keeps changing.

## 11. Commands

Most of the time no command is needed: [client] says what happened and Marty captures it. Grouped as in `SKILLS.md`:

| Group | Command | What it does |
|-------|---------|--------------|
| Getting started | `/marty-onboard` | First run, one question at a time: [client], their workspace and projects, this week's tasks, then optional people, rhythm, connectors, coaching, [client]'s own repository, and settings. Re-run one section by name. |
| Every day | `/marty-task` | Capture or update tasks in plain words |
| | `/marty-status` | What [client] owes, ranked, and who's waiting on whom (read-only) |
| | `/marty-prep` | Before a meeting: what's owed each way, open decisions, an agenda |
| | `/marty-process-transcript` | After a meeting: note, tasks, decisions, people |
| | `/marty-update` | Checkpoint the conversation's unwritten tasks, decisions, and patterns, then save this Marty to [client]'s repository |
| | `/marty-sync` | Re-read the disk after a parallel session's changes (read-only) |
| Every week | `/marty-plan` | Clear what slipped; one focus and 3–5 priorities |
| | `/marty-review` | Done vs planned, project health, the one pattern worth naming |
| | `/marty-report` | A paste-ready status update; never sends |
| | `/marty-thread-review` | Hygiene pass over workstreams, threads, decisions, and tasks |
| Workspaces and projects | `/marty-new-workspace` | Create a workspace |
| | `/marty-new-project` | Create a project, usable at once, and capture its first tasks |
| | `/marty-roadmap` | Milestones: propose completions, slips, and new ones |
| | `/marty-sources` | See and register sources; check folder access |
| | `/marty-reconcile` | Refresh a project from its sources and propose updates |
| | `/marty-close-project` | Close out and archive a project |
| | `/marty-team` | Share a workspace with teammates' Martys: set up, join, sync, check in on a teammate |
| Ideas and utilities | `/marty-refine-idea` | Work an idea from `me/ideas/` to one next action |
| | `/marty-skills` | Show every skill and command |
| | `/marty-new-skill` | Create a skill of [client]'s own in `me/skills/` |
| | `/marty-foundations-first-explainer` | Teach a topic bottom-up |

`/marty-reconcile`, `/marty-thread-review`, and `/marty-close-project` run only when [client] types them: Marty suggests them but never starts them. A project can extend `/marty-status`, `/marty-process-transcript`, `/marty-reconcile`, and `/marty-report` with a file of the same name in its `config/` folder (formats in `tools/templates/workspace/project/config/_README.md`).

## 12. Tools

All in `tools/`, Python 3.8+, no dependencies, each with a `--self-test` that runs against throwaway folders (`tools/README.md`):
- `tasks.py`: the task engine (section 5).
- `scaffold.py`: copies templates into place (`me`, `workspace`, `project`, `week`, `workstream`, `person`), fills placeholders, prefers `me/templates/`, never overwrites.
- `sources.py`: lists and registers sources (folders and links), peeks at folders, reports changes in watched folders, and checks Claude Code's read access.
- `repo.py`: sets up this Marty as its own repository (the template as fetch-only `marty`, [client]'s private `origin`), saves and syncs it, and merges template updates.
- `team.py`: turns a workspace into a team workspace, joins one, shows its state, and syncs it, refusing a commit that changes a teammate's tasks or notes.
- `save_transcript.py`: saves a meeting transcript verbatim, from a file or straight from the session log, for zero model tokens.
- `memory_pass.py` and `memory_gate.py`: the background pass and its write gate (section 9).
- `migrate.py`: moves an install from an older layout to this one. Dry run by default, backs up first, safe to run again.

## 13. Privacy

[client]'s data is stored as plain files in `me/` and `workspaces/`, committed to their Marty's own repository and pushed only to their private `origin`, never to the template. Like any Claude Code session, what Marty reads is sent to Anthropic's API to produce responses (and the optional memory pass sends each exchange to a small model). Check the organisation's policy before keeping work data here. Raw transcripts sit beside their notes and are treated as sensitive. A team workspace is readable by every member, so nothing private goes there; its `.gitignore` keeps raw transcripts local, and the memory pass never writes there. The private `origin` is the backup; without one, backing up the Marty folder is [client]'s job. A Marty's repository is never a GitHub fork of the public template, which would be public. Machine-local files (locks, temporary files, the memory pass's log) stay out of git.

## 14. Changing Marty

- The template never tracks a file inside `me/` or `workspaces/`: `git ls-files me workspaces` prints nothing. A maintainer's working copy of the template lists `/me` and `/workspaces` in `.git/info/exclude`, because the tracked `.gitignore` no longer keeps them out.
- Keep `core/`, `skills/`, and templates free of anyone's data. Examples use invented names (Acme, Dana, `WEB-12`), and a skill states defaults, never one person's voice or values as the user's.
- One home per rule. The signal table lives only in `core/tasks.md` and the coaching levels only in `core/coaching-posture.md`; other files point to them.
- A new mechanical step goes in `tools/`, with a self-test, not in prompt text.
- A product skill is registered in `SKILLS.md`, `CLAUDE.md`, and `core/skill-invocation.md`. A change to how new files start goes in `tools/templates/`.
- When this document and `core/` disagree, fix one of them rather than leave the contradiction.

## History

- **v1: a coach.** Marty began as a persistent professional coach built from small composable files: identity, posture, operating principles, one analogy, and inner, outer, and knowledge skills, with [client]'s values, north star, and a behavioural log anchoring the coaching.
- **v2: missions and a console.** Significant work became structured "missions", and the design grew a schema-driven console, an agent-to-agent message bus, a hook scaffold, and a separate end-of-session command. All have since been removed or replaced: the console went unused, Claude Code's own cross-session messaging replaced the bus, and the end-of-session step folded into `/marty-update`. Onboarding, the background memory pass, and the `/marty-` command names survive from this period.
- **v3: project manager first (December 2026).** In use, most of what Marty tracked was actions buried in narrative files, and coaching fields gated new work. v3 rebuilt the product around project management: workspaces → projects, tasks as one-line records handled by `tasks.py` and the other deterministic tools, all personal data in gitignored `me/` and `workspaces/`, and a coaching layer driven by task signals. `tools/migrate.py` moves an older install across.
- **Team workspaces (December 2026).** Co-founders wanted to check in on each other's work without interrupting each other. A shared workspace became its own git repository, with one task file per person in each project, lettered IDs, and the rules enforced in code (section 4).
- **Your Marty is your own repository (December 2026).** Until 15 December the data folders were gitignored and the product updated with `git pull` from the template, so [client]'s data had no history and a second computer had no way to get it. Now each Marty is its own private repository, with the template as a fetch-only remote, and `tools/repo.py` sets it up, saves and syncs it, and takes updates (section 3).
