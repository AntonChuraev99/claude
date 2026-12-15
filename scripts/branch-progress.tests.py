#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for scripts/branch-progress.py, lib/branch_progress.py and the 🎯 segment.

Run: python scripts/branch-progress.tests.py

A throwaway git repo with a linked worktree. The point of the feature is that
the estimate belongs to the branch, not the session or the checkout: a value
written from the worktree must show up from the primary checkout, and the
status line must render it from its own .git parsing (no subprocess).
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "lib"))
import branch_progress as bp  # noqa: E402

spec = importlib.util.spec_from_file_location("cli", os.path.join(HERE, "branch-progress.py"))
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)

FAILURES = []
PASSED = 0


def check(name, cond, detail=""):
    global PASSED
    if cond:
        PASSED += 1
    else:
        FAILURES.append("%s%s" % (name, (" — " + detail) if detail else ""))


def git(cwd, *args):
    subprocess.run(["git", "-C", cwd] + list(args), check=True, capture_output=True)


def render(cwd):
    payload = json.dumps({"session_id": "t", "transcript_path": "", "cwd": cwd,
                          "workspace": {"current_dir": cwd}})
    env = dict(os.environ, CLAUDE_STATUSLINE_COLS="200")
    out = subprocess.run([sys.executable, os.path.join(ROOT, "statusline.py")], input=payload,
                         capture_output=True, text=True, encoding="utf-8", env=env)
    return out.stdout


def main():
    tmp = tempfile.mkdtemp(prefix="bp-test-")
    try:
        repo = os.path.join(tmp, "repo")
        wt = os.path.join(tmp, "wt")
        os.makedirs(repo)
        git(repo, "init", "-q", "-b", "main")
        git(repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")
        git(repo, "worktree", "add", "-q", "-b", "feat-x", wt)

        # set from the worktree, read through the primary checkout's common dir
        check("set exit 0", cli.main(["--cwd", wt, "set", "40", "UI", "и", "тесты"]) == 0)
        common = os.path.join(repo, ".git")
        est = bp.read_estimate(common, "feat-x")
        check("estimate shared via common dir", est and est["pct"] == 40 and est["left"] == "UI и тесты",
              repr(est))
        check("other branch untouched", bp.read_estimate(common, "main") is None)

        # validation: no silent garbage
        check("pct > 100 rejected", cli.main(["--cwd", wt, "set", "140", "x"]) == 2)
        check("empty 'left' rejected below 100", cli.main(["--cwd", wt, "set", "50"]) == 2)
        check("100 without 'left' allowed", cli.main(["--cwd", wt, "set", "100"]) == 0)
        check("rejected writes kept the last good value", bp.read_estimate(common, "feat-x")["pct"] == 100)

        # staleness
        bp.write_estimate(common, "feat-x", 60, "API", now=1000)
        check("old estimate is stale", bp.is_stale(bp.read_estimate(common, "feat-x"), now=1000 + bp.STALE_SECONDS + 1))
        check("fresh estimate is not stale", not bp.is_stale(bp.read_estimate(common, "feat-x"), now=1001))

        # status line: shown on the branch it belongs to, absent elsewhere
        bp.write_estimate(common, "feat-x", 60, "API")
        line_wt = render(wt)
        check("status line shows 🎯60% in worktree", "\U0001f3af60%" in line_wt, repr(line_wt))
        check("status line hides it on main", "\U0001f3af" not in render(repo))

        # corrupt store must not break the status line
        with open(bp.store_path(common), "w", encoding="utf-8") as f:
            f.write("{not json")
        check("corrupt store → no estimate", bp.read_estimate(common, "feat-x") is None)
        check("corrupt store → status line still renders", render(wt).strip() != "")

        # clear
        bp.write_estimate(common, "feat-x", 70, "docs")
        check("clear existing", cli.main(["--cwd", repo, "clear", "--branch", "feat-x"]) == 0
              and bp.read_estimate(common, "feat-x") is None)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("passed: %d, failed: %d" % (PASSED, len(FAILURES)))
    for f in FAILURES:
        print("FAIL: " + f)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
