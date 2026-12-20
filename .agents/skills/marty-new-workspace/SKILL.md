---
name: marty-new-workspace
description: Create a workspace (an employer, a client, your own business, or personal life) to hold projects
---

Create a workspace: the ongoing area of [client]'s life that holds projects, people, and a task list of its own. Run: `/marty-new-workspace {name}`.

## Arguments

The text after the command is the workspace's name ("Acme", "Personal", "Northwind (client)"). If there's none, ask for one before doing anything.

## Protocol

1. **Guard.** Run `python3 tools/tasks.py projects`. If a workspace with this name or slug exists, stop and say so. If [client] already has one workspace, confirm a second is right: separate workspaces suit separate organisations (a second client, a side business, a board seat), not separate projects at the same company. A project at the same place belongs in the existing workspace (`/marty-new-project`).
2. **Kind.** If the conversation doesn't already say, ask once: "Is this your employer, a client, your own business, or personal?" Skipped → `other`.
3. **Create it:**
   ```
   python3 tools/scaffold.py workspace {slug} --name "{Name}" --kind "{kind}"
   ```
   The slug is the name lower-cased with hyphens. The key (task-ID prefix) is picked automatically and is unique; pass `--key` only if [client] asks for a specific one.
4. **Two optional questions, one at a time, each skippable.** Write each answer into `workspace.md` as it lands:
   - "What's your role there, and who do you report to?" → the role section of `workspace.md`; set `report_to:` under Reporting to the manager's name.
   - "Who are the two or three people who matter most to your work there?" → for each one: `python3 tools/scaffold.py person {slug} {firstname-lastname} --name "{Full Name}" --role "{role}"`, and a link under **Key People**. A first name only is fine to ask about; files always use first and last name.
5. **Next.** Offer to create the first project here (`/marty-new-project`), or to capture what's on [client]'s plate in this workspace as tasks right now. If teammates who run Marty will share it, mention `/marty-team setup {slug}`.

## Output

```
Workspace created: {Name}  (workspaces/{slug}/, key {KEY}, {kind})
Files: workspace.md · tasks.md · decisions.md · open-threads.md · sources.md · people/index.md
{one line per question answered, or "Role and key people: still to fill"}
```

## What this does NOT do

- Overwrite or merge into an existing workspace.
- Invent a role, a manager, or people [client] didn't name.
- Register sources. That's done in `workspaces/{slug}/sources.md`: by hand, with `/marty-sources` (folders and links, `--to {slug}/`), or in `/marty-onboard sources`.
