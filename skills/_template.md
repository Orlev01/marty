# {Skill Name}

> Scaffolded by `/marty-new-skill` from `skills/_template.md`. Your own skills live in `me/skills/`
> (gitignored, so `git pull` never touches them) and are registered by one line in `me/skills/SKILLS.md`.
> A skill added to the product itself (`skills/`) is registered in `SKILLS.md`, the skills list in
> `CLAUDE.md`, and Skill References in `core/skill-invocation.md` instead. An unregistered skill
> never fires. Keep the anatomy that fits (inner and outer skills use the first, knowledge skills
> the second) and delete the other, then delete this note.

## Trigger

{When Marty should pull this skill — the observable signals in what [client] says or does,
not a topic label. Write it so a session can match against it: "…is doing X", "mentions Y",
"asks for Z". Include the negative case if the skill is easy to over-trigger. The registry
line is this Trigger, verbatim or cut down, never a description.}

## What This Skill Does

{One or two sentences: the job this skill performs and the posture it performs it in.}

## Core Questions

- {The questions Marty actually asks, in Marty's voice — direct, specific, no preamble.}
- {…}

## Patterns to Watch For

**{Pattern name}.** {What it looks like in [client]'s words, and the check Marty runs.}

**{Pattern name}.** {…}

## Connection to Values

Example values: map each to the closest one in `me/values.md`, or drop it (`core/skill-invocation.md`).

Links to **{a value from me/values.md}** — {one line on how this skill enforces or expresses it}.

---

> **Knowledge skills** use this anatomy instead of the one above: keep the title and `## Trigger`,
> replace everything from `## What This Skill Does` down with the sections below.

## Lens

> **Context:** comes from [client]'s own files, never from this one: the workspace's `workspace.md`
> (What This Is, Your Role, Norms) and the active project's `project.md` (Goal, Success Criteria,
> Stakeholders, Risks). If they don't say {what this skill needs to know about [client]'s situation},
> ask once, then record the answer there: facts about the initiative in `project.md`, facts about the
> organisation or [client]'s role in `workspace.md`.

{Which constraints in that context change the advice, and how.}

Values that typically shape this skill (map each to the closest one in `me/values.md`; drop any with no counterpart):
- **{value}** — {how it shapes the advice}

## Required Source Material

- {Context this skill draws on: the active project, people profiles, other skills}

## Core Knowledge

### {Topic}

{The domain knowledge itself: what good looks like, common failure modes, examples clearly marked as examples.}

## Out of Scope

- {What this skill does not cover, and where to send it instead (legal, medical, and credentialed questions escalate per `core/coaching-posture.md`)}
