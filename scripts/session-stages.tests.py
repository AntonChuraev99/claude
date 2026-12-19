"""Tests for review classification in scripts/session-stages.py.
Run: python scripts/session-stages.tests.py
"""
import importlib.util, os, sys

sys.argv = [sys.argv[0], "0"]  # the module reads DAYS from argv on import
spec = importlib.util.spec_from_file_location(
    "session_stages", os.path.join(os.path.dirname(os.path.abspath(__file__)), "session-stages.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

CASES = [
    # Since 2026-09-15 there is no separate fresh review: "Diff review ..." is the gate 2.3b reviewer.
    ("Diff review: rewards VM", "gate 2.3b Standards+Spec"),
    ("Gate 2.3b diff review", "gate 2.3b Standards+Spec"),
    ("Gate review: Spec axis", "gate 2.3b Standards+Spec"),
    ("Ревью диффа хотфикса", "gate 2.3b Standards+Spec"),
    ("L2 bug-pattern review", "L2 bug-pattern"),
    ("Fresh independent look at the plan", "fresh/independent diff review"),
    ("Verify release notes", "PR/release review"),
    ("Sanity check build", "verify/sanity"),
]

fails = 0
for desc, want in CASES:
    got = mod.kind_of(desc, mod.REVIEW_KINDS)
    if got != want:
        fails += 1
        print(f"FAIL: {desc!r} -> {got!r}, want {want!r}")


def test_cp1251_stdout():
    """Regression for #96: a cp1251 stdout pipe on Windows must not crash the report."""
    import json, subprocess, tempfile
    with tempfile.TemporaryDirectory() as tmp:
        proj = os.path.join(tmp, "projects", "demo-proj")
        os.makedirs(proj)
        session = os.path.join(proj, "abcdef123456.jsonl")
        lines = [
            {"type": "user", "timestamp": "2026-12-18T10:00:00Z", "message": {"role": "user", "content": "hello"}},
            {"type": "assistant", "timestamp": "2026-12-18T10:00:05Z", "message": {"role": "assistant", "content": [{"type": "text", "text": "hi"}]}},
            {"type": "summary", "padding": "x" * 310000},
        ]
        with open(session, "w", encoding="utf-8") as f:
            for line in lines:
                f.write(json.dumps(line) + "\n")
        env = dict(os.environ, CLAUDE_CONFIG_DIR=tmp, PYTHONIOENCODING="cp1251")
        proc = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "session-stages.py"), "7"],
                              capture_output=True, env=env)
        ok = proc.returncode == 0 and "\u2192" in proc.stdout.decode("utf-8", "replace")
        if not ok:
            print(f"FAIL: cp1251 stdout exit={proc.returncode} stderr={proc.stderr.decode('utf-8','replace')[-300:]}")
        return ok


if not test_cp1251_stdout():
    fails += 1
print(f"{len(CASES) + 1 - fails} passed, {fails} failed")
sys.exit(1 if fails else 0)
