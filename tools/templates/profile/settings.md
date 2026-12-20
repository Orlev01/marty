# Settings

Your Marty settings. Read at session start and by the `tools/` scripts. Keep the `- key: value` format, one per line; anything after `#` is a comment. Yours: it saves with the rest of `me/`, in your own private repository if you set one up.

## You

- name: [client]                 # what Marty calls you
- pronouns: they/them            # how Marty refers to you in its notes; change it if you prefer others
- coaching: standard             # standard = coach whenever it helps · light = save it for the weekly review, unless you ask or it would hurt you this week
- disagreement: upfront          # upfront = Marty leads with it when it thinks you're wrong · once = raises it once, then lets it go unless the stakes change
- greeting: none                 # a signature line to open every session with, in quotes, or none

The coaching frame is the cornerman (`core/active-analogy.md`). To use your own, write it in `me/analogy.md`.

## Rhythm

- plan_day: monday               # Marty offers /marty-plan on this day if the week has no plan yet
- review_day: friday             # Marty offers /marty-review on this day

## Task defaults

- task_default_priority: P2      # priority for tasks nobody ranked (P0 highest, P3 lowest)
- due_soon_days: 7               # "due soon" window in the brief and /marty-status
- stale_days: 14                 # an open task untouched this long is flagged stale
- waiting_nudge_days: 5          # waiting on someone this long → Marty suggests a nudge

## Background and connectors

- memory_mode: manual            # auto = after each exchange, a background pass sends it to memory_pass_model to catch what wasn't written (Claude Code only; needs the hook: "Hook setup" in tools/README.md) · manual = in-session writes and /marty-update only
- memory_pass_model: claude-haiku-4-5
- repo_sync: on                  # on = Marty saves and pushes me/ and your private workspace repositories at session start and at /marty-update · off = only when you ask (team workspaces still sync)
- calendar_at_session_start: on  # off = skip the calendar glance at session start
- transcript_source_granola: ask # ask = offer recent meetings from the Granola connector · auto = pull the latest (and say so) · off = never mention
- transcript_source_gmeet: ask    # Google Meet transcripts via Drive, same three modes
- transcript_source_notion: ask   # Notion meeting notes, same three modes
