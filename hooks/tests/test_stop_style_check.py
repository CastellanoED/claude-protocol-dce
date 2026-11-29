#!/usr/bin/env python3
"""Exercise the once-per-state rule of stop_style_check.py and the shared
per-turn block budget in block_budget.py.

HOME points at a temporary directory so the real state files under
~/.claude/hooks/ are never read or written.
"""
import json
import os
import subprocess
import sys
import tempfile

HOOKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, HOOKS)
from block_budget import HARD_STOP, LIMIT, TAG  # noqa: E402

HOOK = os.path.join(HOOKS, "stop_style_check.py")
EM = "—"
CLEAN = "Reply without violations.\n\nReady"


def bad(i):
    return "Reply %d %s with an em dash.\n\nReady" % (i, EM)


SPEAK = TAG + "? (Y/N)] " + EM + " rules that keep blocking."


def record(role, text):
    if role == "tool_use":
        block = {"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}
        return json.dumps({"message": {"role": "assistant", "content": [block]}}) + "\n"
    return json.dumps({"message": {"role": role,
                                   "content": [{"type": "text", "text": text}]}}) + "\n"


def run(home, session, text, prior=()):
    transcript = os.path.join(home, session + ".jsonl")
    with open(transcript, "w") as fh:
        for role, earlier in prior:
            fh.write(record(role, earlier))
        if text is not None:
            fh.write(record("assistant", text))
    env = dict(os.environ, HOME=home)
    payload = json.dumps({"transcript_path": transcript, "session_id": session})
    proc = subprocess.run([sys.executable, HOOK], input=payload, env=env,
                          capture_output=True, text=True)
    return proc.returncode


def state(home):
    path = os.path.join(home, ".claude", "hooks", ".stop_state.json")
    try:
        with open(path) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


CASES = [
    ("unchanged bad reply passes on the second stop", "s1",
     [bad(1), bad(1)], [2, 0]),
    ("distinct rewrites block until the hard stop", "s2",
     [bad(i) for i in range(HARD_STOP + 1)], [2] * HARD_STOP + [0]),
    ("clean reply after a block passes", "s3",
     [bad(1), CLEAN], [2, 0]),
    ("clean reply never blocks", "s4",
     [CLEAN, CLEAN], [0, 0]),
    ("speak-freely request passes once the limit is reached", "s5",
     [bad(i) for i in range(LIMIT)] + [SPEAK], [2] * LIMIT + [0]),
    ("speak-freely request before the limit is blocked", "s9",
     [bad(1), SPEAK], [2, 2]),
    ("a clean reply does not reset the count", "s8",
     [bad(1), CLEAN, bad(2), CLEAN] + [bad(i) for i in range(3, LIMIT + 1)] + [SPEAK],
     [2, 0, 2, 0] + [2] * (LIMIT - 2) + [0]),
]


REPORT = ("**Status Code:** SUCCESS\n**Action Taken:** Edited `foo.py`.\n"
          "**Output Block:** `foo.py`\n\nReady")
SINGLE = [
    ("missing Ready blocks", "r1", "Answer.", 2),
    ("text after Ready blocks", "r2", "Answer.\n\nReady\nMore.", 2),
    ("two-sentence Action Taken blocks", "r3",
     REPORT.replace("Edited `foo.py`.", "Edited it. Then I checked it."), 2),
    ("unknown Status Code blocks", "r4", REPORT.replace("SUCCESS", "DONE"), 2),
    ("missing Output Block blocks", "r5", REPORT.replace("**Output Block:**", "Out:"), 2),
    ("valid three-part report passes", "r6", REPORT, 0),
    ("narration opener blocks", "r11", "Now the pre-audit of the reply.\n\nReady", 2),
    ("narration opener under bold blocks", "r12", "**Let me check the log.**\n\nReady", 2),
    ("ordinary opener passes", "r13", "The log has 57 entries.\n\nReady", 0),
    ("Status Code named inside prose passes", "r9",
     "A report needs `**Status Code:**`, `**Action Taken:**` and `**Output Block:**`.\n\nReady", 0),
]


def main():
    failures = 0
    with tempfile.TemporaryDirectory() as home:
        os.makedirs(os.path.join(home, ".claude", "hooks"))
        for name, session, texts, expected in CASES:
            got = [run(home, session, t) for t in texts]
            ok = got == expected
            failures += not ok
            print("%s  %s  expected=%s got=%s" % ("PASS" if ok else "FAIL", name, expected, got))
        for name, session, text, expected in SINGLE:
            got = run(home, session, text)
            ok = got == expected
            failures += not ok
            print("%s  %s  expected=%s got=%s" % ("PASS" if ok else "FAIL", name, expected, got))
        prior = [("assistant", CLEAN), ("user", "Do the next step.")]
        rep = (run(home, "r7", CLEAN, prior), run(home, "r8", "New answer.\n\nReady", prior))
        ok = rep == (2, 0)
        failures += not ok
        print("%s  verbatim repeat blocks, new reply passes  got=%s" % ("PASS" if ok else "FAIL", rep))
        lag = run(home, "r10", None, [("assistant", "Old reply " + EM + " no Ready."),
                                      ("user", "New message.")])
        ok = lag == 0
        failures += not ok
        print("%s  reply not yet in the transcript is not judged on the old one  got=%s"
              % ("PASS" if ok else "FAIL", lag))
        mid = run(home, "r14", None, [("user", "Do it."), ("assistant", "Edits now."),
                                      ("tool_use", "")])
        ok = mid == 0
        failures += not ok
        print("%s  mid-turn text followed by a tool call is not judged  got=%s"
              % ("PASS" if ok else "FAIL", mid))
        other = run(home, "s6", bad(1))
        s7 = run(home, "s7", bad(1))
        ok = (other, s7) == (2, 2) and set(state(home)) >= {"s6", "s7"}
        failures += not ok
        print("%s  sessions are counted separately  got=%s" % ("PASS" if ok else "FAIL", (other, s7)))
    print("%d failure(s)" % failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
