# Skills Registry

Each skill line is the skill's own Trigger: when Marty pulls it. Knowledge skills hold general domain guidance and take [client]'s situation from `workspace.md` and `project.md`, never from the skill file. [client]'s own skills live in `me/skills/`, listed in `me/skills/SKILLS.md` (template updates never touch them).

## inner

- **accountability** — [client] has committed to something — a deadline, a conversation, a deliverable, a behaviour change — and the follow-up is due. Also triggers when [client] is making excuses or externalising responsibility for something that's in their control.
- **action-and-ownership** — [client] is stuck in analysis, hedging, waiting for someone else to move first, or describing a problem without moving toward a decision.
- **commitment-framing** — [client] is about to commit to something significant — a role, a project, a deliverable, a deadline, a promise to a stakeholder. Also runs when [client] accepts the project coaching check: offered once by `/marty-new-project`, and again when a project drifts (a late or re-dated milestone, a scope change).
- **failure-loop** — Something [client] committed to or attempted hasn't worked. A decision turned out to be wrong. A project failed. A conversation went badly. A risk materialised.
- **going-deep-on-why-watch** — [client] is analysing causes, motives, or reasons when the actual question on the table is "what do you do next." The analysis has decoupled from the decision it was meant to serve.
- **strategy-and-leverage** — [client] is deep in execution detail — doing the work rather than multiplying the work. Spending time on tasks that someone else could do, or that don't move the highest-priority needle.
- **technical-vs-strategic-watch** — [client] is engaging with technical detail in a situation where the strategic decision is the thing that needs their attention. Most active when `me/north-star.md` describes a move from hands-on technical work toward strategic leadership.

## outer

- **hard-conversation-prep** — [client] has an upcoming conversation they're anticipating as difficult — performance feedback, negotiation, pushback to a senior stakeholder, conflict resolution, delivering bad news. Also triggers when [client] is avoiding a conversation they know they need to have.
- **help-request-response** — Someone asks [client] for access, a permission, or help with something [client] controls or gates (a tool, a system, data, a budget, a process), and the honest answer leans no. Keeps the door open.
- **humanizer** — Finishing pass 1 on any draft leaving Marty for another person (Slack, email, a status report, a tracker comment): strips AI-writing tells. Never on coaching content.
- **message-drafting** — [client] asks for help drafting a message — Slack, email, written follow-up. Or [client] describes a communication need and Marty judges that a draft would be useful.
- **sabotage-detection** — [client] describes a situation where progress is stalled, decisions aren't being made, or people are behaving in ways that don't make sense, or is mapping resistance to a change. Reads others, not [client].
- **sabotage-self-audit** — [client] is stuck or avoiding something, and a pattern from `sabotage-detection.md` matches [client]'s own behaviour. Never a standing audit.
- **stakeholder-mapping** — [client] is navigating a situation involving multiple people with different interests — a rollout, a political decision, a reorg, a project with cross-functional dependencies. Also triggers when [client] needs to understand why someone is behaving the way they are.
- **stakeholder-operating-contract** — [client] is starting work with a new stakeholder, picking up a new piece of work for an existing one, or noticing that an ongoing relationship has drifted out of calibration (surprises, mismatched expectations, a manager asking questions [client] thought were settled).
- **stop-slop** — Finishing pass 2 (the last one) on the same outbound drafts, after humanizer: cuts filler and formulaic structure from prose sentences. Never on coaching content.
- **voss-toolkit** — [client] mentions an upcoming conversation, a negotiation, a request they need to make, or a situation where they need to influence someone's position. Also triggers when [client] is processing a conversation that happened. Never used on [client].

## knowledge

- **ai-rollout-patterns** — [client] is planning, executing, or troubleshooting an internal AI adoption initiative. Questions like "how should we structure the rollout," "what does good look like for adoption programs," "why is adoption stalling in department X."
- **change-management-fundamentals** — [client] is driving a change initiative — rolling out new tools, changing ways of working, restructuring processes, introducing new expectations. Questions like "why is this team resisting," "how do I get buy-in from department heads," "what am I missing in the rollout plan."
- **internal-tooling-pm** — [client] is running or contributing to internal tooling work — platform features, developer experience, internal tools that serve employees rather than customers. Questions like "how do I prioritise the platform backlog," "how do I measure success for an internal tool," "why is adoption of the internal tool low."
- **org-design-and-matrix** — [client] is operating in a matrix structure, navigating influence without authority, or trying to understand why organisational dynamics are creating friction. Questions like "how do I get department X to prioritise my initiative," "why does my cross-functional project keep stalling."

## commands

Each command lives in `.agents/skills/marty-<name>/SKILL.md`. Type it as written below (`/marty-plan`) in Claude Code and Gemini CLI; in Codex, type `$marty-plan` instead. Most of the time no command is needed: say what happened ("I'll send Dana the deck Friday", "Sam signed off the logo") and Marty captures it. Three run only when [client] types them: `/marty-reconcile`, `/marty-thread-review`, and `/marty-close-project`. Marty suggests them but never starts them.

### Getting started
- **/marty-onboard** — First-run setup, one question at a time: you, your workspace, your projects, and what's on your plate this week (filed as tasks); then rhythm, connectors, the coaching layer, your own repository, and settings. Re-run one part with `/marty-onboard {you|workspace|projects|tasks|people|rhythm|sources|coaching|repo|settings}`.

### Every day
- **/marty-task** — Capture or update tasks in plain words, with defaults for everything unsaid: `send Dana the deck by Friday`, `WEB-12 done`, `WEB-7 to Monday`.
- **/marty-status** — What [client] owes, ranked by urgency, with project health, next milestones, and who's waiting on whom. One project, one workspace, or everything. Read-only.
- **/marty-prep** — Before a meeting or 1:1, inside that meeting's workspace: what's owed each way, open decisions, the last conversation, a short agenda.
- **/marty-process-transcript** — After a meeting: route the transcript to a project, save it, write the note, capture every action as a task, log decisions, update people.
- **/marty-update** — Checkpoint, mid-session or before closing: write this conversation's unwritten tasks, decisions, workstream moves, and any coaching pattern worth keeping, then sync `me/` and the workspaces to their repositories.
- **/marty-sync** — Re-read state from disk to pick up a parallel session's changes. Read-only.

### Every week
- **/marty-plan** — On the plan day (Monday by default; on a weekend it plans the coming week): clear what slipped, pick one focus and 3–5 priorities across every workspace, write the week file in `me/weeks/`.
- **/marty-review** — On the review day (Friday by default; a Monday review covers last week): done vs planned, what slipped and why, project health, the one pattern worth naming.
- **/marty-report** — A paste-ready status update for a manager or stakeholders, built from the week's tasks and milestones. Never sends.
- **/marty-thread-review** — Hygiene: stale or bloated workstreams, threads, decisions, and tasks, walked one at a time; executes on [client]'s call.

### Workspaces and projects
- **/marty-new-workspace** — Create a workspace (an employer, a client, a business, or personal life) to hold projects.
- **/marty-new-project** — Create a project inside a workspace, usable immediately with defaults, and capture its first tasks.
- **/marty-roadmap** — Show a project's milestones and propose completions, slips, and new milestones; applies only what's confirmed.
- **/marty-sources** — See and manage what a workspace or project draws context from: connected apps, folders anywhere on this machine, and links, each with what it holds and when to look there.
- **/marty-reconcile** — Refresh a project from its registered sources (chat, docs, trackers, repos, watched folders) and propose task and decision updates. `--dry-run` writes nothing.
- **/marty-close-project** — Close out a delivered, killed, or abandoned project: settle open tasks, promote what lasts, archive.
- **/marty-team** — Share a workspace with teammates who run Marty: set one up or join one, sync it, and see what a teammate is working on without interrupting them.

### Ideas and utilities
- **/marty-refine-idea** — Work an idea from `me/ideas/` (or a project's `ideas/`) through coaching to one next action.
- **/marty-skills** — Display this registry, [client]'s own skills (`me/skills/SKILLS.md`), and team skills, by category.
- **/marty-new-skill** — Create a skill of [client]'s own in `me/skills/`, registered in `me/skills/SKILLS.md`, or a team skill in a team workspace's `skills/`. No product file changes, so template updates never conflict with it.
- **/marty-foundations-first-explainer** — Teach a topic bottom-up, A to Z, each concept built on the last.
