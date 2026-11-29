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


REPORT = ("**Status Code:** SUCCESS\n**Action Taken:** Edited the hook.\n"
          "**Output Block:** `foo.py`\n\nReady")
SINGLE = [
    ("missing Ready blocks", "r1", "Answer.", 2),
    ("text after Ready blocks", "r2", "Answer.\n\nReady\nMore.", 2),
    ("two-sentence Action Taken blocks", "r3",
     REPORT.replace("Edited the hook.", "Edited it. Then I checked it."), 2),
    ("unknown Status Code blocks", "r4", REPORT.replace("SUCCESS", "DONE"), 2),
    ("missing Output Block blocks", "r5", REPORT.replace("**Output Block:**", "Out:"), 2),
    ("valid three-part report passes", "r6", REPORT, 0),
    ("narration opener blocks", "r11", "Now the pre-audit of the reply.\n\nReady", 2),
    ("narration opener under bold blocks", "r12", "**Let me check the log.**\n\nReady", 2),
    ("ordinary opener passes", "r13", "The log has 57 entries.\n\nReady", 0),
    ("Status Code named inside prose passes", "r9",
     "A report needs `**Status Code:**`, `**Action Taken:**` and `**Output Block:**`.\n\nReady", 0),
    ("text after the Output Block blocks", "o1",
     REPORT.replace("\n\nReady", "\n\nAlso, a note.\n\nReady"), 2),
    ("fenced Output Block passes", "o2",
     REPORT.replace("`foo.py`", "\n```\na\nb\n```"), 0),
    ("prose after a fenced Output Block blocks", "o3",
     REPORT.replace("`foo.py`\n", "\n```\na\n```\nMore prose.\n"), 2),
    ("Output Block fence over the cap blocks", "o4",
     REPORT.replace("`foo.py`", "\n```\n" + "x\n" * 30 + "```"), 2),
    ("long diff in the Output Block passes", "o5",
     REPORT.replace("`foo.py`", "\n```diff\n" + "+x\n" * 30 + "```"), 0),
    ("PENDING_INPUT asking nothing blocks", "o6",
     REPORT.replace("SUCCESS", "PENDING_INPUT"), 2),
    ("PENDING_INPUT with a request passes", "o7",
     REPORT.replace("SUCCESS", "PENDING_INPUT").replace(
         "\n\nReady", "\n\n[REQUEST: Execute x on hpc? (Y/N)]\n\nReady"), 0),
    ("question then prose after the Output Block blocks", "o8",
     REPORT.replace("\n\nReady", "\n\nWhich one?\nAlso this.\n\nReady"), 2),
    ("two questions on one line block", "q1", "Is it A? Or is it B?\n\nReady", 2),
    ("one question plus a request passes", "q2",
     "Which one?\n\n[REQUEST: Execute x on hpc? (Y/N)]\n\nReady", 0),
    ("question mark in inline code is not a question", "q3",
     "Is `a?b` valid?\n\nReady", 0),
    ("em dash inside a fence blocks", "e1", "Text.\n```\na " + EM + " b\n```\n\nReady", 2),
]

PRIOR = [
    ("report answering a question blocks", "p1", REPORT, [("user", "Is it done?")], 2),
    ("report answering an instruction passes", "p2", REPORT, [("user", "Do it.")], 0),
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
        for name, session, text, before, expected in PRIOR:
            got = run(home, session, text, before)
            ok = got == expected
            failures += not ok
            print("%s  %s  expected=%s got=%s" % ("PASS" if ok else "FAIL", name, expected, got))
        log = os.path.join(home, ".claude", "hooks", "style_candidates.log")
        cand = (run(home, "c1", "I wrote the file.\n\nReady"),
                run(home, "c2", "The data are fine.\n\nReady",
                    [("user", "¿Qué pasa con los datos ahora?")]))
        try:
            with open(log) as fh:
                tags = [ln.split("\t")[2] for ln in fh]
        except OSError:
            tags = []
        ok = cand == (0, 0) and tags == ["NOREPORT", "LANGUAGE"]
        failures += not ok
        print("%s  candidate checks log without blocking  got=%s %s"
              % ("PASS" if ok else "FAIL", cand, tags))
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
