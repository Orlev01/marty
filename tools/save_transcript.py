#!/usr/bin/env python3
"""Deterministic transcript saver for /marty-process-transcript.

No model tokens are spent copying transcript text. Two modes:

  --from-file SRC DEST
      Verbatim copy of SRC to DEST.

  --from-session DEST [--anchor-start TEXT] [--anchor-end TEXT] [--session PATH]
      Extract a transcript from the current Claude Code conversation, straight
      from the session .jsonl on disk, and write it verbatim to DEST.
      With anchors (short verbatim snippets from the transcript's start and
      end — pass both or neither): the most recent PASTED user message
      containing both is used; if none matches, the most recent connector
      (MCP tool) result containing both — e.g. a transcript fetched from a
      meeting-notes connector, including results Claude Code saved to a file
      because they were too large, and transcripts nested inside a JSON
      payload. The slice between the anchors (inclusive) is saved, so framing
      words around the transcript are trimmed. With no anchors, the longest
      pasted user message in the session is saved whole.

DEST is never overwritten: an existing DEST is an error (save as name-2.md, or
pass --force to replace it). The write is atomic. A connector result that says
"Full output saved to: <path>" is only followed when <path> is inside Claude
Code's own session folders, so connector text can't pull in any other file.

Session files are found under $CLAUDE_CONFIG_DIR/projects (default
~/.claude/projects), in the folder Claude Code derives from the repo path.

Both modes print a verification block: byte count (of the file on disk), line
count, and the first/last 80 characters. The caller (Marty) checks it against
the real transcript; on any mismatch, fall back to a manual save.

Self-test: python3 tools/save_transcript.py --self-test (temp files only).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

META_PREFIXES = (
    "Caveat:", "<command-name>", "<local-command", "<system-reminder>",
    "[SYSTEM NOTIFICATION", "<task-notification>",
)
REPO = Path(__file__).resolve().parent.parent
PERSISTED_RE = re.compile(r"Full output saved to: (.+?)\s*$", re.MULTILINE)


def projects_root() -> Path:
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(base).expanduser() if base else Path.home() / ".claude") / "projects"


def project_dir_for(paths) -> Path:
    """The session folder for this repo. Claude Code names it after the launch
    directory with every non-alphanumeric character replaced by '-'; if no such
    folder exists (very long paths are named differently), find one whose
    sessions record a matching cwd."""
    root = projects_root()
    wanted = []
    for p in paths:
        for s in (str(p), str(Path(p).resolve())):
            if s not in wanted:
                wanted.append(s)
    for s in wanted:
        d = root / re.sub(r"[^A-Za-z0-9]", "-", s)
        if d.is_dir():
            return d
    for d in (root.iterdir() if root.is_dir() else []):
        for f in sorted(d.glob("*.jsonl"), key=lambda x: x.stat().st_mtime, reverse=True)[:1]:
            with open(f, encoding="utf-8", errors="replace") as fh:
                for _, line in zip(range(50), fh):
                    m = re.search(r'"cwd":\s*"((?:[^"\\]|\\.)*)"', line)
                    try:
                        if m and json.loads(f'"{m.group(1)}"') in wanted:
                            return d
                    except ValueError:
                        continue
    sys.exit(f"error: no Claude Code session folder for {wanted[0]} under {root} "
             "(pass --session PATH)")


def recent_session_jsonls():
    """Newest-first recent session files. With parallel sessions, mtime alone
    can't identify "this" conversation — callers with anchors search all of
    these; callers without anchors get only the newest."""
    proj = project_dir_for([REPO, Path.cwd()])
    files = sorted(proj.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        sys.exit(f"error: no session .jsonl found under {proj}")
    return files[:10]


def entries(session_file: Path):
    with open(session_file, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(e, dict):
                yield e


def user_texts(session_file: Path):
    """Yield text of real user-typed (pasted) messages, in order."""
    for entry in entries(session_file):
        if entry.get("type") != "user" or entry.get("isMeta"):
            continue
        msg = entry.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
                continue
            text = "\n".join(
                b.get("text", "") for b in content
                if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)
            )
        else:
            continue
        stripped = text.lstrip()
        if not stripped or stripped.startswith(META_PREFIXES):
            continue
        yield text


def string_leaves(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from string_leaves(v)
    elif isinstance(value, list):
        for v in value:
            yield from string_leaves(v)


def inside(p: Path, root: Path) -> bool:
    try:
        Path(os.path.realpath(str(p))).relative_to(Path(os.path.realpath(str(root))))
        return True
    except (ValueError, OSError):
        return False


def expand(text: str, session_file: Path | None = None):
    """A tool-result text, plus any file Claude Code persisted it to (only inside its own session
    folders), plus the string fields of either when they are JSON."""
    texts = [text]
    roots = [projects_root()] + ([session_file.parent] if session_file is not None else [])
    for m in PERSISTED_RE.finditer(text):
        p = Path(m.group(1)).expanduser()
        if not any(inside(p, r) for r in roots):
            continue  # connector text can name any path: only Claude Code's own tool-results count
        if p.is_file():
            texts.append(p.read_text(encoding="utf-8", errors="replace"))
    for t in list(texts):
        if t.lstrip()[:1] in ("{", "["):
            try:
                texts.extend(string_leaves(json.loads(t)))
            except ValueError:
                pass
    return texts


def connector_texts(session_file: Path):
    """Yield (tool name, text) for connector (MCP tool) results, in order.
    Built-in tool output (Read, Bash, ...) is skipped — it carries line
    numbers and other decoration that must never end up in a transcript."""
    names = {}
    for entry in entries(session_file):
        msg = entry.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        if not isinstance(content, list):
            continue
        for b in content:
            if not isinstance(b, dict):
                continue
            if entry.get("type") == "assistant" and b.get("type") == "tool_use":
                names[b.get("id")] = b.get("name") or ""
            elif entry.get("type") == "user" and b.get("type") == "tool_result":
                name = names.get(b.get("tool_use_id"), "")
                if not isinstance(name, str) or not name.startswith("mcp__"):
                    continue
                inner = b.get("content")
                if isinstance(inner, list):
                    inner = "\n".join(x.get("text", "") for x in inner
                                      if isinstance(x, dict) and x.get("type") == "text" and isinstance(x.get("text"), str))
                if isinstance(inner, str) and inner:
                    for t in expand(inner, session_file):
                        yield name, t


def verify_print(dest: Path):
    raw = dest.read_bytes()
    data = raw.decode("utf-8", errors="replace")
    head = data[:80].replace("\r", "\\r").replace("\n", "\\n")
    tail = data[-80:].replace("\r", "\\r").replace("\n", "\\n")
    print(f"saved: {dest}")
    print(f"bytes: {len(raw)}  lines: {len(data.splitlines())}")
    print(f"first80: {head}")
    print(f"last80:  {tail}")


def refuse_existing(dest: Path, force: bool):
    if dest.exists() and not force:
        sys.exit(f"error: {dest} already exists (another meeting with the same name? save it as "
                 f"{dest.stem}-2{dest.suffix}, or pass --force to replace it)")


def write_atomic(dest: Path, data: bytes):
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(dest.parent), prefix=".transcript-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, str(dest))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from-file", nargs=2, metavar=("SRC", "DEST"))
    ap.add_argument("--from-session", metavar="DEST")
    ap.add_argument("--anchor-start")
    ap.add_argument("--anchor-end")
    ap.add_argument("--session", help="explicit session .jsonl path (default: newest for this repo)")
    ap.add_argument("--force", action="store_true", help="replace DEST if it already exists")
    args = ap.parse_args(argv)

    if args.from_file:
        src, dest = Path(args.from_file[0]), Path(args.from_file[1])
        if not src.is_file():
            sys.exit(f"error: source not found: {src}")
        if dest.exists() and os.path.samefile(str(src), str(dest)):
            sys.exit("error: source and destination are the same file")
        refuse_existing(dest, args.force)
        write_atomic(dest, src.read_bytes())
        verify_print(dest)
        return

    if not args.from_session:
        ap.error("one of --from-file / --from-session is required")
    a_start, a_end = args.anchor_start, args.anchor_end
    if bool(a_start) != bool(a_end):
        ap.error("pass both --anchor-start and --anchor-end, or neither")
    dest = Path(args.from_session)
    refuse_existing(dest, args.force)

    candidates = [Path(args.session)] if args.session else recent_session_jsonls()

    if a_start:
        text = session = source = None
        for cand in candidates:
            hits = [t for t in user_texts(cand) if a_start in t and a_end in t]
            if hits:
                text, session, source = hits[-1], cand, "pasted message"
                break
            hits = [(n, t) for n, t in connector_texts(cand) if a_start in t and a_end in t]
            if hits:
                (source, text), session = hits[-1], cand
                source = f"{source} result"
                break
        if text is None:
            sys.exit(f"error: no pasted message or connector result in {len(candidates)} recent "
                     "session file(s) contains both anchors — check them (verbatim, incl. punctuation)")
        i = text.index(a_start)
        j = text.rindex(a_end) + len(a_end)
        if j <= i:
            sys.exit("error: anchor-end occurs before anchor-start in the matched text")
        payload = text[i:j]
    else:
        session, source = candidates[0], "pasted message"
        messages = list(user_texts(session))
        if not messages:
            sys.exit(f"error: no user messages found in {session}")
        payload = max(messages, key=len)

    write_atomic(dest, (payload + ("\n" if not payload.endswith("\n") else "")).encode("utf-8", "surrogateescape"))
    print(f"session: {session}")
    print(f"source: {source}")
    verify_print(dest)


def self_test() -> int:
    import contextlib
    import io
    tmp = Path(tempfile.mkdtemp(prefix="marty-transcript-test-")).resolve()
    old_cfg = os.environ.get("CLAUDE_CONFIG_DIR")
    os.environ["CLAUDE_CONFIG_DIR"] = str(tmp / "config")
    passed = failed = 0

    def check(name, got, want):
        nonlocal passed, failed
        ok = got == want
        passed += ok
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n      got  {got!r}\n      want {want!r}"))

    def run(*argv):
        buf = io.StringIO()
        code = 0
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                main(list(argv))
            except SystemExit as e:
                code = e.code
                if isinstance(code, str):
                    buf.write(code)
                    code = 1
        return code or 0, buf.getvalue()

    try:
        out_dir = tmp / "out"
        mon, tue = tmp / "mon.txt", tmp / "tue.txt"
        mon.write_text("Monday standup\n", encoding="utf-8")
        tue.write_text("Second meeting same slug\n", encoding="utf-8")
        dest = out_dir / "standup-team-2026-12-14.md"
        rc, out = run("--from-file", str(mon), str(dest))
        check("from-file saves", (rc, dest.read_text(encoding="utf-8")), (0, "Monday standup\n"))
        rc, out = run("--from-file", str(tue), str(dest))
        check("an existing transcript is never overwritten",
              (rc, dest.read_text(encoding="utf-8"), "standup-team-2026-12-14-2.md" in out), (1, "Monday standup\n", True))
        rc, out = run("--from-file", str(tue), str(dest), "--force")
        check("--force replaces it", (rc, dest.read_text(encoding="utf-8")), (0, "Second meeting same slug\n"))
        rc, out = run("--from-file", str(dest), str(dest))
        check("source == destination is a clean error", (rc, "same file" in out, "Traceback" in out), (1, True, False))
        crlf = tmp / "crlf.vtt"
        crlf.write_bytes(b"line one\r\nline two\r\n")
        rc, out = run("--from-file", str(crlf), str(out_dir / "c.md"))
        check("CRLF: bytes on disk and real line count", "bytes: 20  lines: 2" in out, True)
        bad = tmp / "notes.bin"
        bad.write_bytes(b"Caf\xe9 meeting\n")
        rc, out = run("--from-file", str(bad), str(out_dir / "b.md"))
        check("a non-UTF-8 source is copied and verified without crashing",
              (rc, (out_dir / "b.md").read_bytes(), "bytes: 13" in out), (0, b"Caf\xe9 meeting\n", True))

        proj = tmp / "config" / "projects" / "-repo"
        (proj / "sess-1" / "tool-results").mkdir(parents=True)
        secret = tmp / "fake_secret.pem"
        secret.write_text("BEGIN-KEY\nsecret material that is not a transcript\nEND-KEY\n", encoding="utf-8")
        legit = proj / "sess-1" / "tool-results" / "big.txt"
        legit.write_text("framing BEGIN-T the real meeting transcript END-T trailing\n", encoding="utf-8")
        rows = [
            {"type": "user", "message": {"content": "Here it is: START-P we agreed to ship END-P thanks"}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "mcp__notes__get_meeting"}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content":
                f"Meeting notes: BEGIN-KEY x END-KEY\nOutput too large. Full output saved to: {secret}"}]}},
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t2", "name": "mcp__notes__get_meeting"}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t2", "content":
                f"Output too large. Full output saved to: {legit}"}]}},
        ]
        sess = proj / "sess-1.jsonl"
        sess.write_text("\n".join(json.dumps(r) for r in rows) + "\n7\n", encoding="utf-8")
        rc, out = run("--from-session", str(out_dir / "p.md"), "--session", str(sess),
                      "--anchor-start", "START-P", "--anchor-end", "END-P")
        check("a pasted transcript is sliced between the anchors",
              (rc, (out_dir / "p.md").read_text(encoding="utf-8")), (0, "START-P we agreed to ship END-P\n"))
        rc, out = run("--from-session", str(out_dir / "k.md"), "--session", str(sess),
                      "--anchor-start", "BEGIN-KEY", "--anchor-end", "END-KEY")
        check("a connector can't make it read a file outside Claude Code's folders",
              "secret material" in ((out_dir / "k.md").read_text(encoding="utf-8") if (out_dir / "k.md").exists() else ""), False)
        rc, out = run("--from-session", str(out_dir / "t.md"), "--session", str(sess),
                      "--anchor-start", "BEGIN-T", "--anchor-end", "END-T")
        check("a result Claude Code saved to its tool-results folder is still followed",
              (rc, (out_dir / "t.md").read_text(encoding="utf-8")), (0, "BEGIN-T the real meeting transcript END-T\n"))
        rc, out = run("--from-session", str(out_dir / "p.md"), "--session", str(sess),
                      "--anchor-start", "START-P", "--anchor-end", "END-P")
        check("from-session never overwrites either", rc, 1)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if old_cfg is None:
            os.environ.pop("CLAUDE_CONFIG_DIR", None)
        else:
            os.environ["CLAUDE_CONFIG_DIR"] = old_cfg
    print(f"\n{passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    main()
