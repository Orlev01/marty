---
name: marty-prep
description: Prep for a meeting or 1:1 — what you owe them, what they owe you, open decisions, and an agenda
---

Prepare for a meeting or 1:1 in two minutes: what [client] owes them, what they owe [client], open decisions, the last conversation, and a short agenda. Run: `/marty-prep {person | meeting}`. With no argument: the next meeting on today's calendar with someone from an active project.

## Step 1: Resolve the workspace, then who

- **Workspace first.** With one, use it. With several, the one this meeting belongs to (the conversation, the attendees, the calendar); ask if it's unclear. Everything below comes from that workspace and `me/`, never from another workspace.
- **A person:** find their profile in that workspace's `people/` (then `me/people/`). Match the first name against `people/index.md`; if two match, ask which. No profile: prep from tasks, notes, and the calendar alone, and offer once to create one (`python3 tools/scaffold.py person {ws} {firstname-lastname} --name "{Full Name}"`).
- **A meeting:** look it up on the calendar (if a connector is live) for time and attendees. Prep the one or two attendees who matter most.
- **Nothing:** today's next calendar event with a key person. With no calendar connector, ask who.

## Step 2: Gather (in parallel)

- `python3 tools/tasks.py person {firstname-lastname} --workspace {ws}`: what they own, what [client] owes them, and what they and [client] closed recently. Use the profile's file name; a first name works when it's unique in the workspace, and otherwise the tool lists the candidates. For a teammate in a team workspace, their handle from `team.md` works too, and their profile is in `me/people/`.
- Their profile: relationship, current dynamic, what they care about, how to engage.
- The most recent meeting notes with them: the newest one or two files that name them, in the workspace's `meetings/` (1:1s and meetings that span projects) and in its active projects' `meetings/`. Read their **Immediate Follow-ups** and **Key Quotes**.
- Active decisions that involve them: search the workspace's and its projects' `decisions.md` files for their name.
- Optionally, if a chat connector is live and their DM is in the workspace's `sources.md`: the last 7 days, skimmed for anything unanswered.

## Step 3: Write the prep (short, scannable)

```
# Prep — {Name} — {when}

**Goal for this meeting:** {one line: propose it, [client] adjusts}

**You owe them**
- {ID title, due/overdue: deliver it or say when}

**They owe you**
- {ID title, waiting Nd: ask, or let it ride}

**Agenda**
1. {3–5 items in order: owed items, open decisions, their priorities, your ask}

**Ask:** {the one or two questions worth asking}
**Watch:** {one line from their profile on how to engage; one line from me/me.md if a pattern applies}
```

If something [client] owes is overdue, put it first and suggest how to own it in one sentence. If the meeting is a hard conversation (feedback, a no, a conflict), offer `hard-conversation-prep`.

## Step 4: Capture

Read-only by default. Offer to capture anything the prep surfaced as tasks, such as "send the deck before the meeting". After the meeting: `/marty-process-transcript`, which turns the transcript into a note, tasks, decisions, and profile updates.
