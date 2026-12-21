#!/usr/bin/env python3
"""Marty privacy check: nothing personal or employer-related goes into the public template.

Run it from the repository root before every push:

    python3 dev/privacy_check.py                       # the files you'd commit (tracked + new, not ignored)
    python3 dev/privacy_check.py --history origin/main..HEAD
                                                       # also every line those commits add, and their
                                                       # authors, committers and messages

Two kinds of check:
- Built in, generic: email addresses (example.com, example.org and GitHub noreply addresses are fine),
  home-folder paths (/Users/<name>/, /home/<name>/), Slack-style user IDs, and he/him/his (Marty's
  rule: they/them unless someone's pronouns are recorded).
- Your private terms: one per line in a file that never enters this repository, by default
  ~/.config/marty/private-terms.txt (or the path in MARTY_PRIVATE_TERMS, or --terms). A line is a
  word or phrase, matched case-insensitively on word boundaries; `re:` starts a regular expression;
  `#` starts a comment. Put in your own and your employer's names, colleagues' and clients' names,
  internal project names, and your work email domain.

A hit can still be fine (a fixture's made-up name, a generic product name). Read each one; when one
is acceptable everywhere, add it to ALLOWED below, never to the terms file. Exit 1 when anything
is found, 0 when clean. Python 3.8+, no dependencies. Self-test: python3 dev/privacy_check.py --self-test
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

BUILT_IN = [
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("home path", re.compile(r"/(?:Users|home)/(?!<|\{|you\b|name\b)[\w.-]+")),
    ("Slack-style ID", re.compile(r"\b[UW]0[A-Z0-9]{8,}\b")),
    ("he/him/his", re.compile(r"\b(?:[Hh]e|[Hh]im|[Hh]is)\b")),
]
ALLOWED = re.compile(r"@(?:example\.(?:com|org)|users\.noreply\.github\.com|anthropic\.com)\b|^git@github\.com$")
SELF = "dev/privacy_check.py"


def git(*args, cwd=None) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True)
    return r.stdout.decode("utf-8", "replace")


def terms_file(arg: str | None) -> Path:
    return Path(arg or os.environ.get("MARTY_PRIVATE_TERMS") or Path.home() / ".config" / "marty" / "private-terms.txt").expanduser()


def load_terms(path: Path) -> list:
    out = []
    for raw in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        line = raw.split("#", 1)[0].strip() if not raw.strip().startswith("re:") else raw.strip()
        if not line:
            continue
        pat = line[3:].strip() if line.startswith("re:") else r"(?<!\w)" + re.escape(line) + r"(?!\w)"
        out.append(("private term", re.compile(pat, re.I)))
    return out


def scan_text(label: str, text: str, checks: list) -> list:
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        for kind, pat in checks:
            for m in pat.finditer(line):
                if kind == "email" and ALLOWED.search(m.group(0)):
                    continue
                if m.group(0) == "git@github.com":
                    continue
                hits.append((label, n, kind, m.group(0), line.strip()[:120]))
    return hits


def work_files(root: Path) -> list:
    return [f for f in git("ls-files", "-z", "-co", "--exclude-standard", cwd=root).split("\0")
            if f and f != SELF and (root / f).is_file()]


def run_check(root: Path, checks: list, history: str | None) -> list:
    hits = []
    for f in work_files(root):
        hits += scan_text(f, (root / f).read_bytes().decode("utf-8", "replace"), checks)
    if history:
        for line in git("log", "--format=%H%x09%an <%ae>%x09%cn <%ce>%x09%s", history, cwd=root).splitlines():
            sha, author, committer, subject = (line.split("\t") + ["", "", ""])[:4]
            hits += scan_text(f"commit {sha[:7]}", "\n".join((author, committer, subject)), checks)
            body = git("log", "-1", "--format=%b", sha, cwd=root)
            hits += scan_text(f"commit {sha[:7]} message", body, checks)
        diff = git("log", "-p", "--format=COMMIT %h", history, "--", ".", f":(exclude){SELF}", cwd=root)
        cur = "?"
        for line in diff.splitlines():
            if line.startswith("COMMIT "):
                cur = line[7:]
            elif line.startswith("+") and not line.startswith("+++"):
                hits += [(f"commit {cur} (added line)", 0, k, m, l) for _, _, k, m, l in scan_text("", line[1:], checks)]
    return hits


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="privacy_check.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--terms", help="your private terms file (default: ~/.config/marty/private-terms.txt)")
    ap.add_argument("--history", help="a commit range to check too, e.g. origin/main..HEAD")
    ap.add_argument("--root", default=".", help="the repository (default: here)")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    tf = terms_file(a.terms)
    terms = load_terms(tf)
    if not terms:
        print(f"note: no private terms at {tf}, so only the built-in checks ran. Make that file (it never goes "
              "in the repository): see dev/privacy_check.py's docstring.")
    hits = run_check(root, BUILT_IN + terms, a.history)
    for label, n, kind, found, line in hits:
        print(f"{label}{':' + str(n) if n else ''}  [{kind}] {found!r}  {line}")
    print(f"{len(hits)} finding(s)" + ("" if hits else ": clean") + f" ({len(terms)} private term(s) checked)")
    return 1 if hits else 0


def self_test() -> int:
    passed = failed = 0

    def check(name, got, want):
        nonlocal passed, failed
        ok = got == want
        passed += ok
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"\n      got  {got!r}\n      want {want!r}"))

    with tempfile.TemporaryDirectory(prefix="marty-privacy-test-") as d:
        root = Path(d) / "repo"
        root.mkdir()
        env = dict(os.environ, GIT_CONFIG_GLOBAL=str(Path(d) / "gc"), GIT_CONFIG_NOSYSTEM="1")
        (Path(d) / "gc").write_text("[user]\n\tname = T\n\temail = t@example.com\n[commit]\n\tgpgsign = false\n")
        sh = lambda *a: subprocess.run(["git", *a], cwd=root, capture_output=True, env=env)  # noqa: E731
        sh("init", "-q")
        (root / "a.md").write_text("Write to dana@example.com. Ask them.\n")
        sh("add", "-A")
        sh("commit", "-qm", "clean")
        base = git("rev-parse", "HEAD", cwd=root).strip()
        (root / "b.md").write_text("Acme Widgets made it; see /Users/somebody/notes and mail kim@acmewidgets.io.\n"
                                   "He said so.\n")
        terms = Path(d) / "terms.txt"
        terms.write_text("# mine\nAcme Widgets\nre:\\bProject\\s+Falcon\\b\n")
        hits = run_check(root, BUILT_IN + load_terms(terms), None)
        kinds = sorted({k for _, _, k, _, _ in hits})
        check("finds private terms, home paths, outside emails and he/him/his; passes example.com",
              (kinds, any("example.com" in f for _, _, _, f, _ in hits)),
              (["email", "he/him/his", "home path", "private term"], False))
        (root / "b.md").write_text("Project  Falcon ships.\n")
        os.environ.update(GIT_CONFIG_GLOBAL=env["GIT_CONFIG_GLOBAL"], GIT_CONFIG_NOSYSTEM="1")
        try:
            sh("add", "-A")
            sh("commit", "-qm", "Acme Widgets launch")
            (root / "b.md").write_text("Fine now.\n")
            hits = run_check(root, BUILT_IN + load_terms(terms), f"{base}..HEAD")
        finally:
            os.environ.pop("GIT_CONFIG_GLOBAL", None)
            os.environ.pop("GIT_CONFIG_NOSYSTEM", None)
        where = sorted({l.split(" (")[0].split(" message")[0][:6] for l, _, _, _, _ in hits})
        check("--history checks added lines and commit messages, not just today's files",
              (any("added line" in l for l, _, _, _, _ in hits), any(f == "Acme Widgets" for _, _, _, f, _ in hits),
               where), (True, True, ["commit"]))
        check("a terms file that isn't there means only the built-in checks", load_terms(Path(d) / "missing.txt"), [])
    print(f"\n{passed} passed, {failed} failed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    sys.exit(main())
