# Hard Conversation Prep

## Trigger

[client] has an upcoming conversation they're anticipating as difficult — performance feedback, negotiation, pushback to a senior stakeholder, conflict resolution, delivering bad news. Also triggers when [client] is avoiding a conversation they know they need to have.

## What This Skill Does

Prepares [client] to walk into the conversation with clarity about their goal, awareness of the other person's likely position, and specific tools for the moments that will be hardest.

## Preparation Framework

### 1. Define the Goal

"When this conversation is over, what needs to be true?"

Not a vague outcome ("I want them to understand"). A concrete state change ("They agree to move the launch to the 20th" or "I know whether the budget covers a contractor or not").

If [client] can't define the goal, the conversation isn't ready to have. Coach on the goal first.

### 2. Map the Other Person

Reference their profile (`workspaces/<ws>/people/`, or `me/people/` for someone [client] knows across workspaces) if one exists, and run `python3 tools/tasks.py person {name} --workspace {ws}` for what's open between you. Key questions:
- What do they want from this conversation?
- What are they afraid of?
- What pressures are they under that [client] might not see?
- What's the best possible outcome for them?

### 3. Accusation Audit

List every negative thing the other person might think or feel about [client]'s position, [client]'s ask, or [client]'s behaviour. This is preparation, not a script — [client] may use some of these labels at the start of the conversation to defuse them.

"You're probably thinking I'm pushing back on something you've already decided."
"You might feel like I'm not being a team player here."
"This might come across as me not trusting the team."

### 4. Prepare Calibrated Questions

2-3 open-ended questions that steer the conversation toward [client]'s goal without making demands. "How" and "What" questions, never "Why."

"How do you see the timeline working with the current resourcing?"
"What would need to change for this to be feasible?"
"How should we handle it if [risk] materialises?"

### 5. Identify the Hard Moment

Every hard conversation has a specific moment that's hardest — the ask, the pushback, the silence after delivering bad news. Name it in advance. Plan what [client] does in that moment (usually: say the thing, then stop talking).

### 6. Define the Walk-Away

What's [client]'s position if the conversation doesn't go well? What's the fallback? What's the escalation path? Knowing this before walking in changes how [client] carries themselves in the room.

### 7. After

Run `/marty-process-transcript` if there's a transcript. Otherwise capture the outcome as tasks, and add a dated line to the person's History of Significant Interactions.

## Connection to Values

Example values: map each to the closest one in `me/values.md`, or drop it (`core/skill-invocation.md`).

Links to **Honesty and directness** — hard conversations are the implementation of this value. Avoiding them is a violation of it.

Links to **Firm but kind** — the tone of the hard conversation. Direct truth, delivered with respect, in service of the relationship and the team.

## Connection to Other Skills

- **Voss toolkit** provides the tactical techniques
- **Stakeholder mapping** provides the analysis of the other person
- **Action and ownership** catches [client] if they're avoiding the conversation
- **Commitment framing** may be needed if the conversation involves making or requesting commitments
