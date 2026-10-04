#!/usr/bin/env python3
"""Exercise the once-per-state rule of stop_style_check.py.

HOME points at a temporary directory so the real ~/.claude/hooks/.stop_state.json
is never read or written.
"""
import json
import os
import subprocess
import sys
import tempfile

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "stop_style_check.py")
EM = "—"
BAD_A = "Reply A " + EM + " with an em dash."
BAD_B = "Reply B " + EM + " rewritten, still with an em dash."
BAD_C = "Reply C " + EM + " third attempt."
CLEAN = "Reply without violations."


def run(home, session, text):
    transcript = os.path.join(home, session + ".jsonl")
    with open(transcript, "w") as fh:
        fh.write(json.dumps({"message": {"role": "assistant",
                                         "content": [{"type": "text", "text": text}]}}) + "\n")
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
     [BAD_A, BAD_A], [2, 0]),
    ("two rewrites blocked, third passes", "s2",
     [BAD_A, BAD_B, BAD_C], [2, 2, 0]),
    ("clean reply after a block passes", "s3",
     [BAD_A, CLEAN], [2, 0]),
    ("clean reply never blocks", "s4",
     [CLEAN, CLEAN], [0, 0]),
    ("after the cap, no further blocks in the session", "s5",
     [BAD_A, BAD_B, BAD_C, CLEAN, BAD_A], [2, 2, 0, 0, 0]),
    ("a clean reply does not reset the count", "s8",
     [BAD_A, CLEAN, BAD_B, CLEAN, BAD_C], [2, 0, 2, 0, 0]),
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
        other = run(home, "s6", BAD_A)
        s7 = run(home, "s7", BAD_A)
        ok = (other, s7) == (2, 2) and set(state(home)) >= {"s6", "s7"}
        failures += not ok
        print("%s  sessions are counted separately  got=%s" % ("PASS" if ok else "FAIL", (other, s7)))
    print("%d failure(s)" % failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
