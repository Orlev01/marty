---
name: marty-roadmap
description: Show a project's milestones and roadmap, and propose updates (completions, slips, new milestones)
---

Keep a project's milestones honest: show the roadmap, propose what should change, and apply only what [client] confirms. Run: `/marty-roadmap [project] [--gantt]`.

## Step 1: Load

Resolve the project from the argument, the conversation, or by asking if several are active. Read `project.md`: milestones, target, health. Run:

```
python3 tools/tasks.py milestones --to {project}
python3 tools/tasks.py list --to {project} --status all --json
```

Also read the Active section of `decisions.md` and the knowledge-map's current-state column. Freshness: only if `sources/registry.md` lists a real connected app or watched folder (not `{placeholder}` rows; links don't count) and its last pull in `sources/state.md` is more than 48 hours old, say so and suggest `/marty-reconcile {project}` first.

## Step 2: Show the roadmap

One table: `ID · milestone · target · status · open/closed tasks · LATE?`. Then the project target and health on one line. With `--gantt`, or three or more dated milestones and [client] asks for a visual, also write a Mermaid `gantt` block to `artifacts/roadmap.md` (create the folder on demand) and say where it is.

## Step 3: Propose changes (numbered, three kinds)

- **Completions:** a milestone whose tasks are all closed, or with clear evidence it's done: "M2 looks complete: WEB-14 and WEB-15 closed, launch confirmed in the 12-10 meeting. Mark done?"
- **Status or date changes:** open milestone tasks overdue, the target passed, or a dependency moved: "M3 is slipping: 2 of 4 tasks overdue. Move the target to 01-29, or cut scope?"
- **New milestones:** only if something emerged that fits no existing one. Propose name, target, and which tasks it gathers.

Also propose tagging untagged tasks that clearly deliver a milestone (`ms:M3`).

## Step 4: Apply what's confirmed

In a team workspace, only the project's lead edits its milestones: if [client] doesn't lead it, turn the confirmed changes into a proposal for the lead. Otherwise, edit the milestone table in `project.md`; tag tasks with `python3 tools/tasks.py set ID ms=M3`. A milestone re-dated or cut is a decision: add a dated entry to `decisions.md` with the reason. Repeated slips are coaching evidence for `/marty-review`; don't coach here.

## Rules

- **Never add, reword, or re-date a milestone without asking.** Milestones are commitments to other people and often get read aloud to them.
- **Milestones are few.** If a proposal would push past about seven, suggest merging instead.
- If the project's target date no longer works, say so plainly with the evidence, and propose the new date or the scope cut. Don't quietly let it slide.
