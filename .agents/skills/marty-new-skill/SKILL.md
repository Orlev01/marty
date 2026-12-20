---
name: marty-new-skill
description: Create a coaching skill of your own in me/skills/ and register it there (no product files change)
---

Create a coaching skill of [client]'s own. It lives in `me/skills/`, where template updates never reach, so they never conflict with it and nothing personal reaches the product files. Run: `/marty-new-skill {name}` (name optional; ask if missing).

**A team skill** is the exception: one meant for everyone in a team workspace (a workspace with a `team.md`), such as how the team writes a proposal. Ask whether it's for [client] alone or for the team. A team skill goes in `workspaces/{ws}/skills/{category}/{name}.md`, registered in `workspaces/{ws}/skills/SKILLS.md` (same format, `# {Workspace} Skills`), and reaches teammates at the next `python3 tools/team.py sync`. It changes how every member's Marty behaves, so nothing personal goes in it, and [client] should say so to the team.

## Why registration matters

A skill Marty doesn't know about never fires. Marty finds the product's skills through `SKILLS.md` and [client]'s own through `me/skills/SKILLS.md`, which `AGENTS.md` says to read when it exists. This command writes the skill and its registry line together, so neither gets missed.

## Protocol — one question at a time

1. **Which category?** `inner` (self-management: how [client] manages themselves), `outer` (navigating other people), or `knowledge` (domain expertise that changes the answer). If the description spans two, the inner-first rule decides: does it primarily change what [client] does, or what they know?
2. **What's the trigger?** Get observable signals, not a topic: what would [client] be saying or doing when this skill should fire? Also ask when it should NOT fire if it's easy to over-trigger.
3. **What does it do?** The job and the posture. For inner/outer: what questions does Marty ask, what patterns does it watch for? For knowledge: what expertise does it hold, and what does "good" look like?
4. **Name it.** Kebab-case, like the existing files (e.g. `hard-conversation-prep`), and not the name of a skill in `SKILLS.md`.

## Build steps

1. Copy `skills/_template.md` to `me/skills/{category}/{name}.md` (create the folders if they don't exist) and write it from the answers. Match the house anatomy: `## Trigger`, `## What This Skill Does`, then the sections that fit (Core Questions / Patterns to Watch For for inner-outer; the domain content itself for knowledge), ending with `## Connection to Values` where a real link exists. Delete the template's scaffold note.
2. Register it in `me/skills/SKILLS.md`. The first time, create that file with a `# My Skills` heading and `## inner`, `## outer`, `## knowledge` sections. Add one bullet to the matching section, in `SKILLS.md`'s style plus the path: `- **{name}** (me/skills/{category}/{name}.md) — {trigger}`. The line is the skill's Trigger, verbatim or cut down, never a description.
3. Verify: search both files for `{name}` and show [client] the two hits. If one is missing, fix it before closing.
4. Close: one line on when Marty will now pull this skill, so [client] can test it deliberately in the next session.

## What this does NOT do

- Create a skill from a vague topic. If the trigger can't be stated as observable signals, keep asking before writing.
- Duplicate an existing skill. Check `SKILLS.md` and `me/skills/SKILLS.md` first; if one already covers most of it, name that skill and write the new one only for what it misses.
- Edit product files (`skills/`, `SKILLS.md`, `AGENTS.md`, `core/`). Contributing a skill to the product itself is a deliberate hand edit of those files, and a later update sets that edit aside in `me/_product-edits/` (README, "Updating").
- Touch anything in `workspaces/`, except a team skill's own two files.
