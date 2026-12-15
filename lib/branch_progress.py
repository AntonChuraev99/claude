# -*- coding: utf-8 -*-
"""Per-branch progress estimate shared by statusline.py and scripts/branch-progress.py.

The main agent writes its own estimate of how much of the whole feature on the
current branch is done (percent plus a short "what is left"), after every
finished step. The status line shows it. Nothing is derived from todo lists:
the number is the agent's own estimate, so it carries a timestamp and the
status line dims it once it goes stale.

Storage: `<git common dir>/claude-branch-progress.json`. The common dir is the
primary `.git` of the repo, so every linked worktree of the branch sees the same
estimate, it survives sessions, and git never tracks it.

    {"branches": {"<branch>": {"pct": 40, "left": "UI and tests", "ts": 1765800000}}}
"""

import json
import os
import time

FILE_NAME = "claude-branch-progress.json"
STALE_SECONDS = 3 * 24 * 3600


def store_path(common_dir):
    return os.path.join(common_dir, FILE_NAME)


def _load(common_dir):
    try:
        with open(store_path(common_dir), "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {"branches": {}}
    if not isinstance(data, dict) or not isinstance(data.get("branches"), dict):
        return {"branches": {}}
    return data


def _save(common_dir, data):
    path = store_path(common_dir)
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def read_estimate(common_dir, branch):
    """Return {"pct", "left", "ts"} for the branch, or None."""
    if not common_dir or not branch:
        return None
    entry = _load(common_dir)["branches"].get(branch)
    if not isinstance(entry, dict):
        return None
    try:
        pct = int(entry.get("pct"))
    except (TypeError, ValueError):
        return None
    if not 0 <= pct <= 100:
        return None
    try:
        ts = float(entry.get("ts") or 0)
    except (TypeError, ValueError):
        ts = 0.0
    return {"pct": pct, "left": str(entry.get("left") or ""), "ts": ts}


def write_estimate(common_dir, branch, pct, left, now=None):
    """Store the estimate. Raises ValueError on a bad percent or empty `left`."""
    if not branch:
        raise ValueError("no branch (detached HEAD?)")
    pct = int(pct)
    if not 0 <= pct <= 100:
        raise ValueError("percent must be 0..100, got %d" % pct)
    left = " ".join((left or "").split())
    if pct < 100 and not left:
        raise ValueError("say what is left: an estimate without it cannot be checked")
    data = _load(common_dir)
    data["branches"][branch] = {"pct": pct, "left": left,
                                "ts": int(now if now is not None else time.time())}
    _save(common_dir, data)


def clear_estimate(common_dir, branch):
    """Drop the branch entry. Returns True when there was one."""
    data = _load(common_dir)
    if data["branches"].pop(branch, None) is None:
        return False
    _save(common_dir, data)
    return True


def is_stale(estimate, now=None):
    now = now if now is not None else time.time()
    return (now - estimate.get("ts", 0)) > STALE_SECONDS
