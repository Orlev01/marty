# AI Rollout Patterns

## Trigger

[client] is planning, executing, or troubleshooting an internal AI adoption initiative. Questions like "how should we structure the rollout," "what does good look like for adoption programs," "why is adoption stalling in department X."

## Lens

> **Context:** comes from [client]'s own files, never from this one: the workspace's `workspace.md` (What This Is, Your Role, Norms) and the active project's `project.md` (Goal, Success Criteria, Stakeholders, Risks). If they don't say how the rollout is organised and what target [client] is measured on, ask once, then record the answer there: facts about the initiative in `project.md`, facts about the organisation or [client]'s role in `workspace.md`.

Advice must account for the constraints in that context: how sensitive or regulated the data is, how the organisation is structured, and how much direct authority [client] has over the teams involved.

Values that typically shape this skill (map each to the closest one in `me/values.md`; drop any with no counterpart):
- **Ship-small-test-fast** — prefer lightweight proof points over elaborate rollout plans
- **Data validates intuition** — adoption metrics must drive decisions, not anecdotes
- **Impact over optics** — real usage over visible activity

## Required Source Material

- Any strategic model [client] uses for the rollout
- The rollout approach already chosen, if any (one of the three models below, or a mix)
- Lighthouse use cases already running or planned

## Core Knowledge

### Three Adoption Models

**Bottom-up grassroots.** Let usage grow organically. Fast start, but it plateaus with the early adopters; reaching the majority takes structural support. Good for a discovery phase; insufficient as a standalone strategy.

**Top-down mandate.** Leadership declares "use it." Generates compliance, not adoption. People check the box without building real habits. Resentment risk is high, and the metric invites gaming.

**Champion-led federated (hub-and-spoke).** A central team provides tools, context, and measurement. Champions inside each department provide local relevance, use-case curation, and peer credibility. It combines top-down support (sponsorship, tooling, metrics) with bottom-up energy (champions, real use cases, organic discovery). It needs the most coordination of the three, and it only works if champions get real time for the role.

### Lighthouse Projects

A lighthouse is a visible, high-impact use case that creates an "aha moment" for a department or function. Characteristics:
- Runs on a daily or weekly cadence (not a one-time project)
- Has a clear, measurable metric
- Is well-documented and reproducible
- Creates visible value that others want to replicate

The purpose is not the lighthouse itself — it's the conversation the lighthouse starts. "Did you see what support did with ticket replies? I want that for my workflow."

### Adoption Curves and Stall Points

Early adopters come easily. The hard middle is people who are willing but need a reason specific to their work. The last stretch to near-universal use needs structural change: default tools, onboarding, retiring the alternatives.

Common stall points:
- Champions burn out a few months in, without rotation or recognition
- Tooling friction (sign-in problems, integrations that break, slow onboarding)
- "I don't see how it helps MY job" — no use cases specific to the function
- Privacy and security concerns blocking high-value use cases, especially where the data is sensitive or regulated. Scope them early with the people who own those risks; don't route around them.

### Measurement

Leading indicators: stickiness (daily vs monthly active users), time-to-first-use for new hires, champion activity, growth of the use-case backlog.

Lagging indicators: breadth (the share of staff using it regularly), density (how much each person uses it), depth (use of advanced features: integrations, shared workspaces, automations).

Define the metric's denominator before reporting it (who counts as "staff": contractors? part-time? people on leave?), and agree a stated threshold for what counts as success.

Usage is not value. Pair usage numbers with a few before-and-after measures from the lighthouse workflows (time per ticket, cycle time, error rate). That is the honest basis for any return-on-investment claim.

## Out of Scope

- Specific technical implementation of AI tools (that's engineering work, not coaching)
- External customer-facing AI features
- AI safety/alignment research
- Legal and regulatory questions about data (escalate, per the escalation protocol in `core/coaching-posture.md`)
