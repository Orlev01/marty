#!/usr/bin/env python3
"""Marty background memory pass.

Registered as a Claude Code Stop hook (.claude/settings.local.json). After each
exchange:

  entry (hook) mode — reads the hook JSON on stdin. If Settings memory_mode is
  not "auto", or a pass is already running, or this IS a memory-pass session,
  exit 0 immediately. Otherwise spawn --worker fully detached and exit 0.
  The live conversation is never delayed by this hook.

  --worker TRANSCRIPT — deterministic code (no model) extracts the last
  user+assistant exchange from the session .jsonl, then a headless
  `claude -p` on a cheap model — run from a neutral cwd, so no Marty persona
  loads and no hook recursion is possible — applies core/memory.md routing
  rules and edits memory and task files directly, or does nothing. New tasks
  go in without an ID; tasks.py gives them one at the next brief. One line
  per run is appended to me/memory-pass.log.

The headless run gets only Read/Grep/Glob/Edit/Write and no MCP servers, and a
PreToolUse write gate (memory_gate.py) judges every write. A claude CLI too old
to restrict the tool list (no --tools flag) means no pass at all: it's logged
and skipped rather than run unrestricted.

Env:
  MARTY_MEMORY_PASS=1    set on the worker and its headless run; entry exits if present
  MARTY_MEMORY_DRYRUN=1  worker logs what it would run and skips the claude call
  MARTY_MEMORY_DEBUG=1   also append the headless run's full reply to me/memory-pass.debug.log

Self-test: python3 tools/memory_pass.py --self-test (temp files only).
"""
from __future__ import annotations

import datetime
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CONFIG = REPO / "me" / "settings.md"
LOG = REPO / "me" / "memory-pass.log"
LOCK = REPO / "me" / ".memory-pass.lock"
NEUTRAL = Path.home() / ".claude" / "marty-memory-pass"
GATE = REPO / "tools" / "memory_gate.py"
TOOLS = "Read,Grep,Glob,Edit,Write"

META_PREFIXES = (
    "Caveat:", "<command-name>", "<local-command", "<system-reminder>",
    "[SYSTEM NOTIFICATION", "<task-notification>",
)

USER_CAP_HEAD, USER_CAP_TAIL = 8000, 4000
ASST_CAP_HEAD, ASST_CAP_TAIL = 5000, 3000


def log(msg: str):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    one_line = " ".join(str(msg).split())  # the log is one line per run
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(f"{stamp} | {one_line}\n")


def setting(key: str, default: str) -> str:
    try:
        text = CONFIG.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return default
    m = re.search(rf"^[\s\-*]*{re.escape(key)}:\s*(\S+)", text, re.MULTILINE)
    return m.group(1) if m else default


def truncate(text: str, head: int, tail: int) -> str:
    if len(text) <= head + tail + 40:
        return text
    return text[:head] + "\n[... truncated ...]\n" + text[-tail:]


def blocks_text(content) -> str:
    return "\n".join(b.get("text", "") for b in content
                     if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str))


def extract_last_exchange(transcript: Path):
    """Return (user_text, assistant_text, note). user_text None => skip."""
    entries = []
    with open(transcript, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(e, dict):
                continue
            etype = e.get("type")
            if etype not in ("user", "assistant") or e.get("isMeta"):
                continue
            msg = e.get("message")
            content = msg.get("content") if isinstance(msg, dict) else None
            if etype == "user":
                if isinstance(content, str):
                    text = content
                elif isinstance(content, list):
                    if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
                        continue
                    text = blocks_text(content)
                else:
                    continue
                entries.append(("user", text))
            else:
                if isinstance(content, list):
                    text = blocks_text(content)
                    if text.strip():
                        entries.append(("assistant", text))

    last_user = None
    for i in range(len(entries) - 1, -1, -1):
        if entries[i][0] == "user":
            last_user = i
            break
    if last_user is None:
        return None, None, "no user message in transcript"
    utext = entries[last_user][1]
    if not utext.strip() or utext.lstrip().startswith(META_PREFIXES):
        return None, None, "last turn is non-conversational (command/system)"
    atext = "\n".join(t for k, t in entries[last_user + 1:] if k == "assistant")
    return (truncate(utext, USER_CAP_HEAD, USER_CAP_TAIL),
            truncate(atext, ASST_CAP_HEAD, ASST_CAP_TAIL), "")


PROMPT_TEMPLATE = """You are Marty's background memory updater, running out-of-band after one \
exchange of a live session between the user and Marty (their project manager and coach). Decide \
whether the exchange below contains anything worth recording; if so make the MINIMAL file edits. \
Most exchanges need nothing — then reply exactly NO-WRITE and change no files.

Worth recording (per {repo}/core/memory.md): a commitment or action someone will take (a task); a \
decision made or deferred; a workstream or ongoing topic that meaningfully moved; Marty and the user \
disagree, or Marty was wrong about the user and got corrected; a significant behavioural pattern. \
NOT worth recording: analysis, options, drafts, questions, plans not yet agreed, routine \
back-and-forth, anything already written to a file during the exchange.

Where things live. Find projects with Glob {repo}/workspaces/*/projects/*/project.md (each has a \
"## Goal") and their knowledge-map.md trigger words. Route EACH item on its own subject: one \
message can hold a website decision and an unrelated task. An item goes to a project only when \
its subject clearly belongs to that project's goal or workstreams; otherwise use the workspace's \
own files. If unsure which workspace, skip that item. Never write in a workspace that has a team.md: \
it's shared with teammates, so skip every item that belongs there.
- A task -> the project's tasks.md, or the workspace's tasks.md if it fits no project. Add one line \
under "## Open": "- [ ] Title added:{today} src:memory-pass" plus only the fields that were said \
(owner:Name, due:YYYY-MM-DD, for:Name). NEVER write a task ID (no "KEY-N" before the title): \
tasks.py gives the line its ID at the next brief. pri only for an explicit urgency word: "urgent", \
"ASAP", "today" -> pri:P1; "blocking" -> pri:P0; "someday", "low priority", "nice to have" -> \
pri:P3; anything else gets no pri. Never compute a date yourself: look it up in the calendar below \
(weeks run Monday to Sunday: "Friday" = the first Friday after today; "next Wednesday" = Wednesday \
in the "next week" row; "end of month" = the month's last day). Read the file first and skip the \
task if it is already there. You cannot tick, change, annotate, or remove existing tasks.
- A decision -> the project's decisions.md (under "## Active": "### Title ({today})" with Context / \
Decision / What to watch); the workspace's decisions.md if it spans projects; \
{repo}/me/decisions.md if it is career-level.
- A workstream moved -> append "- {today} — ..." to the Log of the matching existing file in the \
project's workstreams/ folder (never create a new file).
- A workspace topic moved -> "**Update ({today}):** ..." under it in the workspace's open-threads.md.
- About the user themselves -> {repo}/me/me.md (behaviour, corrections, disagreements) or \
{repo}/me/open-threads.md (career threads).

Hard rules:
- Read a file before editing it; match its existing format.
- Append only, as whole new lines. Use Edit with old_string = one existing line that appears once \
(such as "## Open" or the last line of a log) and new_string = that same line followed by your new \
lines. Never change, re-indent, or add text to an existing line; never use replace_all; never put \
"~~" or "<!--" in what you add; add a "### " entry right before the next heading or at the end, \
never inside another entry.
- Meetings are not workstreams or threads: never create an entry whose subject is a meeting.
- One home per fact; never write the same fact into two files.
- At most 3 file edits per pass. When in doubt: NO-WRITE.
- These limits are ALSO code-enforced by a tool gate. If a Write/Edit is denied, you violated \
one — do not retry it verbatim; fix the violation or finish with NO-WRITE.
- Today is {today}.

Calendar (use it for every date):
{calendar}

Work through every item before stopping: check each candidate (task, decision, workstream, \
behaviour) against the list above, and write each one that qualifies, up to the cap.

End your reply with exactly one line:
WRITES: <n> | <one-line summary or "none">

=== EXCHANGE ===
[User]
{user}

[Marty]
{assistant}
"""


def pass_running() -> bool:
    """True when the lock names a live process. A stale lock (dead pid, junk) is removed."""
    if not LOCK.exists():
        return False
    try:
        pid = int(LOCK.read_text().strip())
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True  # the process exists; it just isn't ours to signal
    except (ValueError, ProcessLookupError, OSError):
        try:
            LOCK.unlink()
        except OSError:
            pass
        return False


def take_lock() -> bool:
    """Atomically create the pid lock; False when another live pass holds it."""
    for _ in range(2):
        try:
            fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            if pass_running():
                return False
            continue
        with os.fdopen(fd, "w") as fh:
            fh.write(str(os.getpid()))
        return True
    return False


def entry():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    if not isinstance(data, dict) or os.environ.get("MARTY_MEMORY_PASS"):
        sys.exit(0)
    if data.get("stop_hook_active"):
        sys.exit(0)
    if setting("memory_mode", "manual") != "auto":
        sys.exit(0)
    tp = data.get("transcript_path")
    if not isinstance(tp, str) or not Path(tp).is_file():
        log("entry skip: no transcript_path in hook input")
        sys.exit(0)
    if pass_running():
        log("entry skip: a pass is already running")
        sys.exit(0)
    NEUTRAL.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "MARTY_MEMORY_PASS": "1"}
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as out:
        subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--worker", tp],
            env=env, cwd=str(NEUTRAL), stdout=out, stderr=out,
            start_new_session=True,
        )
    sys.exit(0)


def gate_command() -> str:
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(GATE))}"


def write_gate_settings():
    """Register the PreToolUse write gate for the neutral-cwd headless run.
    Refreshed every pass so the gate path stays correct if the repo moves."""
    cfg_dir = NEUTRAL / ".claude"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    settings = {"hooks": {"PreToolUse": [{
        "matcher": "Write|Edit|MultiEdit|NotebookEdit",
        "hooks": [{"type": "command", "command": gate_command(), "timeout": 10}],
    }]}}
    (cfg_dir / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")


def cli_flags(claude_bin: str, *flags: str) -> set:
    """Which of these optional flags this claude CLI supports (older CLIs lack some)."""
    try:
        out = subprocess.run([claude_bin, "--help"], capture_output=True, text=True,
                             timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return set()
    return {f for f in flags if re.search(rf"(^|[\s,]){re.escape(f)}([\s,]|$)", out, re.MULTILINE)}


def calendar_text(today_d: datetime.date) -> str:
    monday = today_d - datetime.timedelta(days=today_d.weekday())
    return "\n".join(
        f"{label}: " + "  ".join(
            (monday + datetime.timedelta(days=w * 7 + d)).strftime("%a %Y-%m-%d")
            + (" (today)" if monday + datetime.timedelta(days=w * 7 + d) == today_d else "")
            for d in range(7))
        for w, label in enumerate(("this week", "next week", "in 2 weeks", "in 3 weeks")))


def worker(transcript_path: str):
    if not take_lock():
        log("skip: a pass is already running")
        return
    try:
        user, assistant, note = extract_last_exchange(Path(transcript_path))
        if user is None:
            log(f"skip: {note}")
            return
        if len(user.strip()) < 30 and len(assistant.strip()) < 200:
            log("skip: trivial exchange")
            return
        today_d = datetime.date.today()
        today = today_d.isoformat()
        prompt = PROMPT_TEMPLATE.format(repo=REPO, today=today, calendar=calendar_text(today_d),
                                        user=user, assistant=assistant)
        claude_bin = shutil.which("claude") or str(Path.home() / ".claude" / "local" / "claude")
        if not Path(claude_bin).exists():
            log("error: claude binary not found")
            return
        # Only these five tools may exist in the run (so no Bash or connector tool a user allowed
        # globally can sidestep the write gate), and no MCP servers load. A CLI that can't promise
        # that gets no pass at all.
        supported = cli_flags(claude_bin, "--tools", "--strict-mcp-config")
        if "--tools" not in supported:
            log("skip: this claude CLI has no --tools flag, so the pass can't be limited to "
                f"{TOOLS} (update Claude Code)")
            return
        write_gate_settings()
        cmd = [
            claude_bin, "-p", prompt,
            "--model", setting("memory_pass_model", "claude-haiku-4-5"),
            "--allowedTools", TOOLS,
            "--tools", TOOLS,
            "--permission-mode", "acceptEdits",
            "--add-dir", str(REPO),
            "--max-turns", "20",
        ]
        if "--strict-mcp-config" in supported:
            cmd += ["--strict-mcp-config"]
        if os.environ.get("MARTY_MEMORY_DRYRUN"):
            log(f"dry-run: exchange u={len(user)}c a={len(assistant)}c | gate settings "
                f"written | would run {Path(claude_bin).name} -p (prompt {len(prompt)}c, "
                f"model {cmd[4]}, tools {TOOLS})")
            return
        t0 = datetime.datetime.now()
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=420,
                                 cwd=str(NEUTRAL))
        except subprocess.TimeoutExpired:
            log("error: headless pass timed out (420s)")
            return
        dur = int((datetime.datetime.now() - t0).total_seconds())
        if os.environ.get("MARTY_MEMORY_DEBUG"):
            with open(LOG.with_name("memory-pass.debug.log"), "a", encoding="utf-8") as fh:
                fh.write(f"\n===== {t0.isoformat(timespec='seconds')} rc={res.returncode}\n{res.stdout}\n{res.stderr}\n")
        out_lines = [l for l in res.stdout.strip().splitlines() if l.strip()]
        summary = next((l for l in reversed(out_lines) if l.startswith("WRITES:")),
                       (out_lines[-1][:150] if out_lines else f"rc={res.returncode}"))
        if res.returncode != 0:
            err = res.stderr.strip().splitlines()
            summary += f" | stderr: {err[-1][:120]}" if err else ""
        log(f"pass done rc={res.returncode} {dur}s | {summary[:250]}")
    finally:
        try:
            LOCK.unlink()
        except OSError:
            pass


def self_test() -> int:
    import tempfile
    global REPO, CONFIG, LOG, LOCK, NEUTRAL, GATE
    saved = (REPO, CONFIG, LOG, LOCK, NEUTRAL, GATE, os.environ.get("PATH"), os.environ.get("MARTY_MEMORY_DRYRUN"))
    tmp = Path(tempfile.mkdtemp(prefix="marty-pass-test-")).resolve()
    REPO = tmp / "repo with 'quotes' and $dollar"
    CONFIG, LOG, LOCK = REPO / "me" / "settings.md", REPO / "me" / "memory-pass.log", REPO / "me" / ".memory-pass.lock"
    NEUTRAL, GATE = tmp / "neutral", REPO / "tools" / "memory_gate.py"
    (REPO / "me").mkdir(parents=True)
    passed = failed = 0

    def check(name, got, want):
        nonlocal passed, failed
        ok = got == want
        passed += ok
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n      got  {got!r}\n      want {want!r}"))

    def last_log():
        return LOG.read_text(encoding="utf-8").strip().splitlines()[-1].split(" | ", 1)[1]

    try:
        tr = tmp / "session.jsonl"
        rows = [5, "just a string", {"type": "user", "message": "not a dict"},
                {"type": "user", "message": {"content": "Earlier question"}},
                {"type": "assistant", "message": {"content": [{"type": "text", "text": "Earlier answer"}]}},
                {"type": "user", "message": {"content": [{"type": "text", "text": "I told Sam I'd send the deck by Friday, "
                                                          "and we decided to go with vendor B."}]}},
                {"type": "assistant", "message": {"content": [{"type": "text", "text": "Noted."}, {"type": "tool_use"}]}},
                {"type": "user", "message": {"content": [{"type": "tool_result", "content": "x"}]}},
                {"type": "assistant", "message": {"content": [{"type": "text", "text": "Added WEB-4."}]}}]
        tr.write_text("\n".join(json.dumps(r) for r in rows) + "\n{broken json\n", encoding="utf-8")
        u, a, note = extract_last_exchange(tr)
        check("last exchange extracted past junk and non-dict lines",
              (u.startswith("I told Sam"), a, note), (True, "Noted.\nAdded WEB-4.", ""))
        tr2 = tmp / "meta.jsonl"
        tr2.write_text(json.dumps({"type": "user", "message": {"content": "<command-name>/clear</command-name>"}}) + "\n",
                       encoding="utf-8")
        check("a command-only turn is skipped", extract_last_exchange(tr2)[0], None)

        check("the prompt asks for tasks without an ID", ("NEVER write a task ID" in PROMPT_TEMPLATE,
              "KEY-N Title" in PROMPT_TEMPLATE, "src:memory-pass" in PROMPT_TEMPLATE), (True, False, True))
        check("the prompt keeps the calendar", "next week: Mon 2026-12-21" in calendar_text(datetime.date(2026, 12, 14)), True)

        tiny = tmp / "tiny.jsonl"
        tiny.write_text("\n".join(json.dumps(r) for r in (
            {"type": "user", "message": {"content": "thanks"}},
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Sure."}]}})) + "\n", encoding="utf-8")
        worker(str(tiny))
        check("a trivial exchange is skipped", last_log(), "skip: trivial exchange")
        check("the lock is released after a run", LOCK.exists(), False)

        bin_dir = tmp / "bin"
        bin_dir.mkdir()
        fake = bin_dir / "claude"
        fake.write_text("#!/bin/sh\necho 'Usage: claude [options]'\necho '  --model <m>'\necho '  --allowedTools <t>'\n", encoding="utf-8")
        fake.chmod(0o755)
        os.environ["PATH"] = str(bin_dir) + os.pathsep + (saved[6] or "")
        os.environ["MARTY_MEMORY_DRYRUN"] = "1"
        worker(str(tr))
        check("an old CLI without --tools gets no pass (fail closed)", last_log().startswith("skip: this claude CLI has no --tools"), True)
        fake.write_text("#!/bin/sh\necho 'Usage: claude [options]'\necho '  --tools <t>'\necho '  --strict-mcp-config'\n", encoding="utf-8")
        worker(str(tr))
        check("a CLI with --tools runs (dry run)", (last_log().startswith("dry-run:"), "tools Read,Grep,Glob,Edit,Write" in last_log()),
              (True, True))
        hook = json.loads((NEUTRAL / ".claude" / "settings.json").read_text(encoding="utf-8"))
        cmdline = hook["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        check("the gate command survives quotes and $ in the repo path", shlex.split(cmdline), [sys.executable, str(GATE)])

        LOCK.write_text(str(os.getpid()))
        check("a live lock means a pass is running", pass_running(), True)
        worker(str(tr))
        check("a second worker doesn't run alongside", last_log(), "skip: a pass is already running")
        LOCK.write_text("999999999")
        check("a stale lock is cleared", (pass_running(), LOCK.exists()), (False, False))
        LOCK.write_text("1")  # pid 1 exists but belongs to root: os.kill raises PermissionError
        check("a lock held by someone else's live process counts as running",
              pass_running() if os.getuid() != 0 else True, True)
        LOCK.unlink()
        log("multi\nline\nmessage")
        check("a log entry is always one line", last_log(), "multi line message")
    finally:
        REPO, CONFIG, LOG, LOCK, NEUTRAL, GATE = saved[:6]
        if saved[6] is None:
            os.environ.pop("PATH", None)
        else:
            os.environ["PATH"] = saved[6]
        if saved[7] is None:
            os.environ.pop("MARTY_MEMORY_DRYRUN", None)
        else:
            os.environ["MARTY_MEMORY_DRYRUN"] = saved[7]
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    if len(sys.argv) >= 3 and sys.argv[1] == "--worker":
        try:
            worker(sys.argv[2])
        except Exception as e:  # one log line, never a multi-line traceback in the log
            log(f"error: {e!r}"[:300])
    else:
        entry()
