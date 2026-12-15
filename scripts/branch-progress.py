#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Write or read the agent's progress estimate for the current git branch.

The status line shows it as `🎯40%`. The estimate covers the whole feature on
the branch (every session that worked on it), not the current session's todo.

    python ~/.claude/scripts/branch-progress.py set 40 "UI экрана и тесты"
    python ~/.claude/scripts/branch-progress.py show
    python ~/.claude/scripts/branch-progress.py clear [--branch <name>]

`--cwd <dir>` points at another checkout; the default is the current directory.
Storage and format: lib/branch_progress.py.
"""

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import branch_progress as bp  # noqa: E402


def git(cwd, *args):
    out = subprocess.run(["git", "-C", cwd] + list(args), capture_output=True,
                         text=True, encoding="utf-8", errors="replace")
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or "git %s failed" % " ".join(args))
    return out.stdout.strip()


def resolve(cwd):
    """Return (branch, absolute common dir) for the checkout at cwd."""
    common = git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    branch = git(cwd, "rev-parse", "--abbrev-ref", "HEAD")
    if branch == "HEAD":
        branch = ""  # detached
    return branch, os.path.normpath(common)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cwd", default=os.getcwd())
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("set", help="store percent done and what is left")
    s.add_argument("pct", type=int)
    s.add_argument("left", nargs="*", help="what is left, a few words")
    sub.add_parser("show", help="print the current estimate")
    c = sub.add_parser("clear", help="drop the estimate (after merge)")
    c.add_argument("--branch", help="branch to drop; default: current")
    args = ap.parse_args(argv)

    try:
        branch, common = resolve(args.cwd)
    except RuntimeError as e:
        print("branch-progress: %s" % e, file=sys.stderr)
        return 2

    if args.cmd == "set":
        try:
            bp.write_estimate(common, branch, args.pct, " ".join(args.left))
        except ValueError as e:
            print("branch-progress: %s" % e, file=sys.stderr)
            return 2
        print("%s: %d%%%s" % (branch, args.pct, (" — " + " ".join(args.left)) if args.left else ""))
        return 0

    if args.cmd == "clear":
        target = args.branch or branch
        print("%s: %s" % (target, "cleared" if bp.clear_estimate(common, target) else "no estimate"))
        return 0

    est = bp.read_estimate(common, branch)
    if not est:
        print("%s: no estimate" % (branch or "detached HEAD"))
        return 0
    print("%s: %d%% — %s%s" % (branch, est["pct"], est["left"] or "-",
                               " (stale)" if bp.is_stale(est) else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
