# config/ — per-project command extensions

Some Marty commands read an optional extension file in a project's `config/` folder, named after the command. No file means the command's generic behaviour. A project's `config/` holds only the extension files it uses, and is created when the first one is; this note stays in `tools/templates/` and is never copied.

## `marty-status.md`

Customises how `/marty-status` groups this project's tasks.

```markdown
# Status config

## Groups
Bucket tasks into these groups (in order), by their ws: tag or the rule given:
- {Group A} — {which tasks belong here}
- {Group B} — {which tasks belong here}

## Extra action sources
Besides tasks.md, also surface:
- {file or artifact} — {what counts as an action there}
```

## `marty-process-transcript.md`

Gives `/marty-process-transcript` this project's own meeting taxonomy, question sets, signals, and post-steps.

```markdown
# Transcript-processing config

## Types
{type-id} — {when a transcript is this type; filename prefix if different}

## Type-specific extraction
For `{type-id}` transcripts, additionally extract:
- {section name} — {what to pull}

## Post-steps
After the meeting note is written:
1. {e.g. append value/ROI signals to a signal log artifact}
```

## `marty-reconcile.md`

Extends `/marty-reconcile` with this project's specifics.

```markdown
# Reconcile config

## Extra evidence types
{type-id} — {what in pulled content counts as this type}

## Registries to match
- {registry file or tracker} — {what pulled items should be matched against it}

## No-close list
Workstreams and tasks that are update-only (never auto-closed):
- {name or ID} — {why it stays open}

## Post-steps
After updates are applied:
1. {e.g. check milestones against what moved}
```

## `marty-report.md`

Shapes `/marty-report` for this project's audience.

```markdown
# Report config

## Audience
{who reads it, and what they care about}

## Structure
{the sections, in order — e.g. one block per pillar or workstream}

## Never include
{internal-only material: private artifacts, people notes, anything not for this audience}
```
