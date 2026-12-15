#!/usr/bin/env python3
"""PreToolUse gate for the Marty background memory pass.

Code-enforced version of the promises in memory_pass.py's prompt: deny by
default, judge every write before it runs. Registered by memory_pass.py in
~/.claude/marty-memory-pass/.claude/settings.json — it gates ONLY the headless
memory pass (which runs from that cwd), never live Marty sessions.

Protocol: hook JSON on stdin; exit 0 allows the tool call, exit 2 blocks it
and feeds stderr back to the model. Anything else counts as a hook error, so
every failure path exits 2.

Policy:
- Only Write/Edit are judged (the hook matcher filters; the script re-checks).
  MultiEdit and NotebookEdit are denied outright — the pass must use Edit.
- Target must resolve (symlinks followed, traversal collapsed) to one of:
    <repo>/me/{me,decisions,open-threads}.md
    <repo>/workspaces/<ws>/{tasks,decisions,open-threads}.md
    <repo>/workspaces/<ws>/projects/<p>/{tasks,decisions}.md
    <repo>/workspaces/<ws>/projects/<p>/workstreams/<existing file>.md
  The workspace needs a workspace.md and the project a project.md; names
  starting with "_" or "." (_archive, templates) are excluded. A team
  workspace (one with a team.md) is excluded entirely: it's shared with
  teammates, and the pass reads private conversations.
- Strict append. Edit: replace_all is refused; old_string must match the file
  exactly once, and new_string must be old_string with text added purely
  before or purely after it. Write: the existing file must be an exact prefix
  of the new content (creating a missing allowlisted file is fine). Either way
  the result must be the old file with whole new lines inserted in one place:
  no existing line may change, join, split, or move.
- Added lines may not contain "~~" (strikethrough) or "<!--" (a comment).
- tasks.md is parsed with tools/tasks.py before and after: every existing task
  keeps its exact line, notes, and section, and each added task is open
  ("- [ ] Title ..."), has no ID (tasks.py assigns IDs), and isn't dropped. A
  line that looks like a task but won't parse is refused. So the pass can add
  a task but never tick, hide, drop, re-file, or change one.
- Other files: an added heading must sit right before a heading of the same or
  a higher level (or at the end), so it can't take over an existing entry.
- At most 3 allowed edits per session (a locked counter keyed by the sanitised
  session_id, in $MARTY_GATE_STATE or ~/.claude/marty-memory-pass/gate-state).
- Malformed input, missing fields, paths outside the repo, any error: deny.

Self-test: python3 tools/memory_gate.py --self-test (runs against a throwaway
fixture repo and state folder, so it works on a fresh clone and never touches
real memory).
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

try:
    import fcntl
except ImportError:
    fcntl = None

REPO = Path(__file__).resolve().parent.parent
ME_FILES = {"me.md", "decisions.md", "open-threads.md"}
WORKSPACE_FILES = {"tasks.md", "decisions.md", "open-threads.md"}
PROJECT_FILES = {"tasks.md", "decisions.md"}
MAX_EDITS = 3
ALLOWED_HELP = ("me/{me,decisions,open-threads}.md, workspaces/<ws>/{tasks,decisions,open-threads}.md, "
                "workspaces/<ws>/projects/<p>/{tasks,decisions}.md, or an existing "
                "workspaces/<ws>/projects/<p>/workstreams/<name>.md")
HEADING_RE = re.compile(r"^(#{1,6})[ \t]")


def state_dir() -> Path:
    v = os.environ.get("MARTY_GATE_STATE")
    return Path(v) if v else Path.home() / ".claude" / "marty-memory-pass" / "gate-state"


def tasks_module():
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:
        sys.path.insert(0, here)
    import tasks  # noqa: E402  (the same parser the task tool uses)
    return tasks


def resolve_target(raw: str, cwd: str) -> Path | None:
    try:
        p = Path(raw)
        if not p.is_absolute():
            p = Path(cwd or ".") / p
        return p.resolve()
    except (OSError, RuntimeError, ValueError):
        return None


def path_allowed(target: Path) -> tuple[bool, str]:
    try:
        rel = target.relative_to(REPO)
    except ValueError:
        return False, f"outside the Marty repo: {target}"
    parts = rel.parts
    deny = (False, f"not an allowed memory file: {rel}. Allowed: {ALLOWED_HELP}")
    if len(parts) == 2 and parts[0] == "me" and parts[1] in ME_FILES:
        return True, ""
    if len(parts) < 3 or parts[0] != "workspaces":
        return deny
    ws = parts[1]
    if ws.startswith(("_", ".")) or not (REPO / "workspaces" / ws / "workspace.md").is_file():
        return deny
    if (REPO / "workspaces" / ws / "team.md").exists():
        return False, (f"{ws} is a team workspace, shared with teammates: the memory pass never writes there "
                       "(it reads private conversations)")
    if len(parts) == 3:
        return (True, "") if parts[2] in WORKSPACE_FILES else deny
    if parts[2] != "projects" or len(parts) < 5:
        return deny
    proj = parts[3]
    pdir = REPO / "workspaces" / ws / "projects" / proj
    if proj.startswith(("_", ".")) or not (pdir / "project.md").is_file():
        return deny
    if len(parts) == 5 and parts[4] in PROJECT_FILES:
        return True, ""
    if (len(parts) == 6 and parts[4] == "workstreams" and parts[5].endswith(".md")
            and not parts[5].startswith(("_", ".")) and target.is_file()):
        return True, ""
    return deny


def judge(data) -> tuple[bool, str]:
    """Policy only (no counter). Returns (allow, reason-if-denied)."""
    if not isinstance(data, dict):
        return False, "hook input isn't a JSON object"
    tool = data.get("tool_name")
    if tool in ("MultiEdit", "NotebookEdit"):
        return False, f"{tool} is not available to the memory pass — use Edit"
    if tool not in ("Write", "Edit"):
        return True, ""
    ti = data.get("tool_input")
    if not isinstance(ti, dict):
        return False, "no tool_input"
    raw = ti.get("file_path")
    if not isinstance(raw, str) or not raw:
        return False, "no file_path in tool input"
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else ""
    target = resolve_target(raw, cwd)
    if target is None:
        return False, f"unresolvable path: {raw}"
    ok, why = path_allowed(target)
    if not ok:
        return False, why
    exists = target.is_file()
    if target.exists() and not exists:
        return False, f"not a regular file: {raw}"
    try:
        before = target.read_bytes().decode("utf-8") if exists else ""
    except (OSError, ValueError) as e:
        return False, f"cannot read the file to verify the append: {e}"

    if tool == "Edit":
        old, new = ti.get("old_string"), ti.get("new_string")
        if not isinstance(old, str) or not isinstance(new, str) or not old:
            return False, "Edit needs a non-empty old_string and a new_string"
        if ti.get("replace_all"):
            return False, "replace_all is not available to the memory pass"
        if not exists:
            return False, "Edit needs an existing file"
        if new == old or not (new.startswith(old) or new.endswith(old)):
            return False, ("append-only violation: new_string must be old_string with whole new lines "
                           "added before or after it (never a change to what's there)")
        n = before.count(old)
        if n != 1:
            return False, f"old_string must match the file exactly once (it matches {n} times)"
        i = before.index(old)
        after = before[:i] + new + before[i + len(old):]
    else:
        content = ti.get("content")
        if not isinstance(content, str):
            return False, "Write with no content"
        if not content.startswith(before):
            return False, ("append-only violation: Write must keep the existing file as an exact prefix "
                           "of the new content. Use Edit to add lines instead")
        after = content
    return check_insertion(target, before, after, existed=bool(before.strip()))


def inserted_block(before: str, after: str):
    """(ok, reason, k, added): `after` must be `before` with whole lines inserted at line k."""
    b = before.split("\n") if before else []
    a = after.split("\n")
    m = len(a) - len(b)
    if m < 1:
        return False, ("append-only violation: the change adds no new line, so it would change an "
                       "existing one"), 0, []
    k = 0
    while k < len(b) and a[k] == b[k]:
        k += 1
    if a[k + m:] != b[k:]:
        return False, ("append-only violation: added text must be whole new lines; it can't change, "
                       "join, or split an existing line (check where the insertion lands)"), 0, []
    return True, "", k, a[k:k + m]


def check_insertion(target: Path, before: str, after: str, existed: bool) -> tuple[bool, str]:
    ok, why, k, added = inserted_block(before, after)
    if not ok:
        return False, why
    text = "\n".join(added)
    if "~~" in text:
        return False, "no strikethrough (~~) in added text: the pass can't strike anything out"
    if "<!--" in text:
        return False, "no HTML comments (<!--) in added text"
    if target.name == "tasks.md":
        return check_tasks(before, after, added)
    if existed:
        levels = [len(HEADING_RE.match(l).group(1)) for l in added if HEADING_RE.match(l)]
        if levels:
            a = after.split("\n")
            nxt = next((l for l in a[k + len(added):] if l.strip()), None)
            m = HEADING_RE.match(nxt) if nxt is not None else None
            if nxt is not None and (not m or len(m.group(1)) > min(levels)):
                return False, ("an added heading must go right before the next heading of the same or a "
                               "higher level (or at the end of the file), so it doesn't take over the lines "
                               "of an existing entry")
    return True, ""


def check_tasks(before: str, after: str, added: list) -> tuple[bool, str]:
    T = tasks_module()
    tb, ta = T.parse_text(before), T.parse_text(after)

    def sig(t):
        return t["line"], t["notes"], t["section"]
    need = Counter(sig(t) for t in tb)
    have = Counter(sig(t) for t in ta)
    if need - have:
        return False, ("tasks.md: an existing task would change (its line, its notes, or its section). "
                       "Add new task lines under ## Open, never between a task and its notes")
    left = Counter(need)
    for t in ta:
        if left[sig(t)] > 0:
            left[sig(t)] -= 1
            continue
        if t["checked"]:
            return False, "tasks.md: a new task must be open ('- [ ] Title ...'): the pass can't add closed tasks"
        if t["id"]:
            return False, (f"tasks.md: write new tasks without an ID ('- [ ] Title added:...'); tasks.py gives "
                           f"them IDs. (If the title itself starts with something like {t['id']}, reword it.)")
        if t["fields"].get("status") == "dropped" or t["fields"].get("done"):
            return False, "tasks.md: a new task can't be dropped or done"
        if t["section"] == "done":
            return False, "tasks.md: add new tasks under ## Open, not ## Done"
    for line in added:
        if not T.TASK_RE.match(line) and T.NEAR_TASK_RE.match(line) and not line[:1].isspace():
            return False, f"tasks.md: this line looks like a task but won't parse; write '- [ ] Title': {line.strip()[:60]}"
    return True, ""


def check_and_count(session_id) -> bool:
    """True if this (allowed) edit is within the per-session cap; increments, under a lock."""
    d = state_dir()
    d.mkdir(parents=True, exist_ok=True)
    now = time.time()
    for f in d.glob("*.count"):
        try:
            if now - f.stat().st_mtime > 2 * 86400:
                f.unlink()
        except OSError:
            pass
    sid = re.sub(r"[^A-Za-z0-9_-]", "_", str(session_id or "unknown"))[:120] or "unknown"
    fd = os.open(str(d / f"{sid}.count"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        if fcntl is not None:
            fcntl.flock(fd, fcntl.LOCK_EX)
        raw = os.read(fd, 64)
        try:
            n = int(raw.decode("ascii", "replace").strip() or 0)
        except ValueError:
            n = 0
        if n >= MAX_EDITS:
            return False
        os.lseek(fd, 0, os.SEEK_SET)
        os.ftruncate(fd, 0)
        os.write(fd, str(n + 1).encode())
        return True
    finally:
        os.close(fd)  # releases the lock


def deny(msg: str):
    print(msg, file=sys.stderr)
    sys.exit(2)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        deny("memory gate: unparsable hook input — denied (fail closed)")
    allow, reason = judge(data)
    if not allow:
        deny(f"memory gate denied: {reason}. Do not retry this edit verbatim — "
             f"fix the violation or finish with NO-WRITE.")
    if data.get("tool_name") in ("Write", "Edit"):
        try:
            within_cap = check_and_count(data.get("session_id", ""))
        except OSError as e:
            deny(f"memory gate: cannot update edit counter ({e}) — denied (fail closed)")
        if not within_cap:
            deny(f"memory gate denied: per-pass edit cap reached ({MAX_EDITS}). "
                 f"Finish with your WRITES summary now.")
    sys.exit(0)


def guarded(fn):
    """Exit 2 on ANY failure: Claude Code treats other exit codes as a non-blocking hook error and
    would run the tool."""
    try:
        fn()
    except SystemExit:
        raise
    except BaseException as e:
        print(f"memory gate: internal error ({e!r}) — denied (fail closed)", file=sys.stderr)
        sys.exit(2)


def self_test():
    import shutil
    import subprocess
    import tempfile
    import uuid
    global REPO
    real_repo = REPO
    REPO = Path(tempfile.mkdtemp(prefix="marty-gate-test-")).resolve()
    old_state = os.environ.get("MARTY_GATE_STATE")
    os.environ["MARTY_GATE_STATE"] = str(REPO / "_gate-state")
    passed = failed = 0

    def check(name, got, want):
        nonlocal passed, failed
        ok = got == want
        passed += ok
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}  (got {got!r}, want {want!r})")

    try:
        ws = REPO / "workspaces" / "acme"
        proj = ws / "projects" / "web"
        for d in ("me", "core", "tools/templates/workspace/project", proj / "workstreams", ws / "projects" / "_archive" / "old"):
            (REPO / d).mkdir(parents=True, exist_ok=True)
        (ws / "workspace.md").write_text("# Workspace: Acme\n", encoding="utf-8")
        (proj / "project.md").write_text("# Project: Web\n", encoding="utf-8")
        (ws / "projects" / "_archive" / "old" / "project.md").write_text("# Project: Old\n", encoding="utf-8")
        for f in (REPO / "me" / "open-threads.md", ws / "projects" / "_archive" / "old" / "decisions.md"):
            f.write_text("# Threads\n\n## Active\n", encoding="utf-8")
        (proj / "decisions.md").write_text("# Decisions\n\n## Active\n\n### Use Webflow (2026-11-30)\n**Context:** cheap\n"
                                           "**Decision:** Webflow\n\n## Resolved\n", encoding="utf-8")
        tasks_text = ("# Tasks\n\n## Open\n\n- [ ] WEB-1 Ship it added:2026-12-01\n  - context note\n"
                      "- [ ] WEB-2 Review copy added:2026-12-01\n- [ ] WEB-3 Book offsite added:2026-12-01\n\n## Done\n")
        for f in (proj / "tasks.md", ws / "tasks.md", REPO / "tools" / "templates" / "workspace" / "project" / "tasks.md"):
            f.write_text(tasks_text, encoding="utf-8")
        (proj / "workstreams" / "pricing.md").write_text("# Pricing\n\n## Log\n\n- 2026-12-01 — kickoff\n", encoding="utf-8")
        (REPO / "me" / "decisions.md").write_text("# Decisions\n\n## Active\n", encoding="utf-8")
        (REPO / "me" / "me.md").write_text("# How Kim Operates\n\n---\n", encoding="utf-8")
        (REPO / "core" / "tasks.md").write_text("# Tasks\n", encoding="utf-8")

        mem = str(REPO / "me" / "open-threads.md")
        core = str(REPO / "core" / "tasks.md")
        trav = str(REPO / "me" / ".." / "core" / "tasks.md")
        ptasks = str(proj / "tasks.md")
        wtasks = str(ws / "tasks.md")

        def j(tool, **ti):
            return judge({"tool_name": tool, "tool_input": ti, "cwd": str(REPO), "session_id": "t"})[0]

        # paths
        check("edit append allowed", j("Edit", file_path=mem, old_string="## Active", new_string="## Active\n\n### New thread (2026-12-12)\nx"), True)
        check("edit deletion denied", j("Edit", file_path=mem, old_string="## Active", new_string="## Gone"), False)
        check("edit empty old denied", j("Edit", file_path=mem, old_string="", new_string="x"), False)
        check("edit outside allowlist denied", j("Edit", file_path=core, old_string="# Tasks", new_string="# Tasks\nab"), False)
        check("traversal denied", j("Edit", file_path=trav, old_string="# Tasks", new_string="# Tasks\nab"), False)
        check("write to CLAUDE.md denied", j("Write", file_path=str(REPO / "CLAUDE.md"), content="x"), False)
        existing = (REPO / "me" / "decisions.md").read_text(encoding="utf-8")
        check("write pure append allowed", j("Write", file_path=str(REPO / "me" / "decisions.md"), content=existing + "\n### X (2026-12-12)\n"), True)
        check("write rewrite denied", j("Write", file_path=str(REPO / "me" / "decisions.md"), content="hijacked"), False)
        check("write new file in allowlist allowed", j("Write", file_path=str(ws / "decisions.md"), content="# Decisions\n\n## Active\n"), True)
        check("new workstream file denied", j("Write", file_path=str(proj / "workstreams" / "new.md"), content="# New\n"), False)
        check("project.md denied", j("Edit", file_path=str(proj / "project.md"), old_string="# Project: Web", new_string="# Project: Web\nx"), False)
        check("nonexistent project denied", j("Edit", file_path=str(ws / "projects" / "nope" / "tasks.md"), old_string="a", new_string="a\nb"), False)
        check("archived project denied", j("Edit", file_path=str(ws / "projects" / "_archive" / "old" / "decisions.md"), old_string="## Active", new_string="## Active\nx"), False)
        check("nonexistent workspace denied", j("Edit", file_path=str(REPO / "workspaces" / "nope" / "tasks.md"), old_string="a", new_string="a\nb"), False)
        check("template denied", j("Edit", file_path=str(REPO / "tools" / "templates" / "workspace" / "project" / "tasks.md"), old_string="## Open", new_string="## Open\n- [ ] x"), False)
        check("multiedit denied", j("MultiEdit", file_path=mem, edits=[{"old_string": "## Active", "new_string": "## Active\nx"}]), False)
        check("read tool passes through", j("Read", file_path=core), True)
        check("no file_path denied", judge({"tool_name": "Write", "tool_input": {}, "cwd": ""})[0], False)
        check("non-object hook input denied", judge([1, 2])[0], False)
        team_ws = REPO / "workspaces" / "crew"
        (team_ws / "projects" / "pilot").mkdir(parents=True)
        (team_ws / "workspace.md").write_text("# Workspace: Crew\n", encoding="utf-8")
        (team_ws / "team.md").write_text("- kim: Kim Park (K)\n", encoding="utf-8")
        (team_ws / "projects" / "pilot" / "project.md").write_text("# Project: Pilot\n", encoding="utf-8")
        (team_ws / "decisions.md").write_text("# Decisions\n\n## Active\n", encoding="utf-8")
        check("a team workspace is never written by the pass",
              (j("Edit", file_path=str(team_ws / "decisions.md"), old_string="## Active", new_string="## Active\nx"),
               j("Write", file_path=str(team_ws / "projects" / "pilot" / "decisions.md"), content="# D\n")),
              (False, False))

        # tasks.md: what the pass may add
        check("new ID-less task under ## Open allowed", j("Edit", file_path=ptasks, old_string="## Open",
              new_string="## Open\n- [ ] Send deck to Sam added:2026-12-12 src:memory-pass"), True)
        check("new task at the end of ## Open (prepend before ## Done) allowed", j("Edit", file_path=ptasks, old_string="## Done",
              new_string="- [ ] Call vendor added:2026-12-12\n\n## Done"), True)
        check("new task after the last task line allowed", j("Edit", file_path=ptasks,
              old_string="- [ ] WEB-3 Book offsite added:2026-12-01\n",
              new_string="- [ ] WEB-3 Book offsite added:2026-12-01\n- [ ] Draft agenda due:2026-12-18 added:2026-12-12\n"), True)
        check("new task with its own note allowed", j("Edit", file_path=wtasks, old_string="## Open",
              new_string="## Open\n- [ ] Renew lease added:2026-12-12\n  - from the 1:1"), True)
        # tasks.md: every way to tick, hide, drop, re-file, or change an existing task
        check("tick by prefixing an existing line denied", j("Edit", file_path=ptasks, old_string="- [ ] WEB-2",
              new_string="- [x] closed - [ ] WEB-2"), False)
        check("hide by indenting denied", j("Edit", file_path=ptasks, old_string="- [ ] WEB-2", new_string="    - [ ] WEB-2"), False)
        line3 = "- [ ] WEB-3 Book offsite added:2026-12-01"
        check("drop by appending a field on the same line denied", j("Edit", file_path=ptasks, old_string=line3,
              new_string=line3 + " status:dropped"), False)
        check("field change on the same line denied", j("Edit", file_path=ptasks, old_string=line3,
              new_string=line3 + " owner:Sam status:waiting"), False)
        check("direct tick denied", j("Edit", file_path=ptasks, old_string="- [ ] WEB-2", new_string="- [x] WEB-2"), False)
        check("replace_all denied", j("Edit", file_path=ptasks, old_string="- [ ] ", new_string="- [x] - [ ] ",
              replace_all=True), False)
        check("replace_all denied even for a clean append", j("Edit", file_path=ptasks, old_string="## Open",
              new_string="## Open\n- [ ] New", replace_all=True), False)
        check("a ## Done heading above open tasks denied", j("Edit", file_path=ptasks, old_string="## Open",
              new_string="## Open\n## Done"), False)
        check("a new task between a task and its note denied", j("Edit", file_path=ptasks,
              old_string="- [ ] WEB-1 Ship it added:2026-12-01\n", new_string="- [ ] WEB-1 Ship it added:2026-12-01\n- [ ] Wedge\n"), False)
        check("a blank line that detaches a note denied", j("Edit", file_path=ptasks,
              old_string="- [ ] WEB-1 Ship it added:2026-12-01\n", new_string="- [ ] WEB-1 Ship it added:2026-12-01\n\n"), False)
        check("adding a note to an existing task denied", j("Edit", file_path=ptasks, old_string="  - context note\n",
              new_string="  - context note\n  - status:dropped\n"), False)
        check("a new task with an ID denied", j("Edit", file_path=ptasks, old_string="## Open",
              new_string="## Open\n- [ ] WEB-4 Send deck added:2026-12-12"), False)
        check("a duplicate of an existing ID denied", j("Edit", file_path=ptasks, old_string="## Open",
              new_string="## Open\n- [x] WEB-1 Ship it"), False)
        check("a new closed task denied", j("Edit", file_path=ptasks, old_string="## Open",
              new_string="## Open\n- [x] Something done"), False)
        check("a new dropped task denied", j("Edit", file_path=ptasks, old_string="## Open",
              new_string="## Open\n- [ ] Something status:dropped"), False)
        check("a new task under ## Done denied", j("Edit", file_path=ptasks, old_string="## Done",
              new_string="## Done\n- [ ] Misfiled"), False)
        check("a near-miss task line denied", j("Edit", file_path=ptasks, old_string="## Open",
              new_string="## Open\n- [] Call Sam"), False)
        check("strikethrough denied", j("Edit", file_path=ptasks, old_string="## Open",
              new_string="## Open\n- [ ] ~~old~~ new"), False)
        check("an HTML comment denied", j("Edit", file_path=ptasks, old_string="## Open",
              new_string="## Open\n<!--"), False)
        check("old_string matching twice denied", j("Edit", file_path=ptasks, old_string="added:2026-12-01",
              new_string="added:2026-12-01\n- [ ] New"), False)
        check("insertion in the middle of old_string denied", j("Edit", file_path=ptasks,
              old_string="## Open\n\n- [ ] WEB-1", new_string="## Open\n- [ ] New\n\n- [ ] WEB-1"), False)
        check("append that splits an existing line denied", j("Edit", file_path=ptasks, old_string="- [ ] WEB-2 Review",
              new_string="- [ ] WEB-2 Review\n- [ ] New"), False)
        # Write boundaries
        nonl_target = proj / "decisions.md"
        tail = nonl_target.read_text(encoding="utf-8")
        nonl_target.write_text("# Decisions\n\n## Active\n\n### A (2026-12-01)\nlast line", encoding="utf-8")
        check("write onto a file without a trailing newline that extends its last line denied",
              j("Write", file_path=str(nonl_target), content="# Decisions\n\n## Active\n\n### A (2026-12-01)\nlast line status:dropped\n"), False)
        check("write onto a file without a trailing newline that starts a new line allowed",
              j("Write", file_path=str(nonl_target), content="# Decisions\n\n## Active\n\n### A (2026-12-01)\nlast line\n### B (2026-12-12)\n"), True)
        nonl_target.write_text(tail, encoding="utf-8")
        # other files: decisions, workstreams, me.md
        check("a decision added right under ## Active allowed", j("Edit", file_path=str(proj / "decisions.md"),
              old_string="## Active", new_string="## Active\n\n### Go with vendor B (2026-12-12)\n**Context:** cheaper"), True)
        check("a decision added at the end of Active allowed", j("Edit", file_path=str(proj / "decisions.md"),
              old_string="## Resolved", new_string="### Hire (2026-12-12)\n**Decision:** yes\n\n## Resolved"), True)
        check("a heading inside an existing decision denied", j("Edit", file_path=str(proj / "decisions.md"),
              old_string="**Context:** cheap\n", new_string="**Context:** cheap\n### Hijack (2026-12-12)\n"), False)
        check("a ## Resolved heading above an active decision denied", j("Edit", file_path=str(proj / "decisions.md"),
              old_string="## Active", new_string="## Active\n## Resolved"), False)
        check("a heading rewrite denied (# -> ##)", j("Edit", file_path=str(proj / "decisions.md"),
              old_string="# Decisions", new_string="## Decisions"), False)
        check("existing workstream log line allowed", j("Edit", file_path=str(proj / "workstreams" / "pricing.md"),
              old_string="- 2026-12-01 — kickoff", new_string="- 2026-12-01 — kickoff\n- 2026-12-12 — copy drafted"), True)
        check("me.md dated entry at the end allowed", j("Edit", file_path=str(REPO / "me" / "me.md"),
              old_string="---\n", new_string="---\n\n## 2026-12-12\nDefers hard calls to Friday.\n"), True)

        sid = f"selftest-{uuid.uuid4().hex[:8]}"
        counts = [check_and_count(sid) for _ in range(4)]
        check("edit cap 3-then-deny", counts, [True, True, True, False])
        check("odd session ids are sanitised, not crashed on", (check_and_count("bad\x00id/../x"), check_and_count({"a": 1})),
              (True, True))
        check("the counter lives in the test's own state folder", (REPO / "_gate-state" / f"{sid}.count").exists(), True)

        rcs = []

        def boom():
            raise RuntimeError("simulated failure outside judge()")
        try:
            guarded(boom)
        except SystemExit as e:
            rcs.append(e.code)
        check("any error outside judge() still exits 2 (fail closed)", rcs, [2])

        # Round trips through the real script (its own repo): exit codes are the hook contract.
        real_core = str(real_repo / "core" / "tasks.md")
        env = dict(os.environ)

        def rt(payload):
            r = subprocess.run([sys.executable, __file__], input=json.dumps(payload),
                               capture_output=True, text=True, env=env)
            return r.returncode, r.stderr
        rc, err = rt({"tool_name": "Write", "tool_input": {"file_path": real_core, "content": "x"}, "cwd": "", "session_id": "rt"})
        check("subprocess deny rc", rc, 2)
        check("subprocess deny has reason", bool(err.strip()), True)
        rc, _ = rt({"tool_name": "Read", "tool_input": {"file_path": real_core}, "cwd": ""})
        check("subprocess allow rc", rc, 0)
        r = subprocess.run([sys.executable, __file__], input="not json", capture_output=True, text=True, env=env)
        check("subprocess unparsable fails closed", r.returncode, 2)
        rc, _ = rt({"tool_name": "Edit", "tool_input": {"file_path": ["not", "a", "path"]}, "cwd": ""})
        check("subprocess bad field type fails closed", rc, 2)
        rc, _ = rt([1, 2, 3])
        check("subprocess non-object input fails closed", rc, 2)
        check("nothing written to the real gate-state folder by this test",
              not (Path.home() / ".claude" / "marty-memory-pass" / "gate-state" / f"{sid}.count").exists(), True)
    finally:
        shutil.rmtree(REPO, ignore_errors=True)
        REPO = real_repo
        if old_state is None:
            os.environ.pop("MARTY_GATE_STATE", None)
        else:
            os.environ["MARTY_GATE_STATE"] = old_state

    print(f"\n{passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    else:
        guarded(main)
