---
name: marty-skills
description: Display every Marty skill and command, organized by category
---

Display every Marty skill and command, organized by category. Run `/marty-skills`.

## Protocol

Read `SKILLS.md`, the product's complete registry, `me/skills/SKILLS.md` if it exists ([client]'s own skills, written by `/marty-new-skill`), and each team workspace's `workspaces/{ws}/skills/SKILLS.md` if it exists (team skills, shared with teammates). Display them as a clean, scannable list in four groups, each entry with its one-line trigger:

- **Inner skills** (self-coaching) — the `## inner` sections
- **Outer skills** (influence & communication) — the `## outer` sections
- **Knowledge skills** (domain expertise) — the `## knowledge` sections
- **Commands** — the `## commands` section of `SKILLS.md`, keeping its sub-groups

Mark [client]'s own skills as theirs, and team skills with their workspace. Show every entry in both registries, never a hardcoded subset, so this index can't drift from them. If a skill file in `skills/` (other than `_template.md`), in `me/skills/`, or in a team workspace's `skills/` is missing from its registry, list it at the end as **unregistered**: Marty's routing never fires it until it's registered. Read-only.
