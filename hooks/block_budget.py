#!/usr/bin/env python3
"""Shared per-turn block budget for the Stop hooks.

Blocks are counted jointly across stop_style_check.py and stop_rule_audit.py,
once per distinct reply. The 5th block orders a speak-freely request; a reply
carrying that request then passes. protocol_gate.py resets the count on every
user prompt and grants a one-reply exemption when the user answers Y.
"""
import fcntl
import json
import os

STATE = os.path.expanduser("~/.claude/hooks/.block_state.json")
LOCK = STATE + ".lock"
LIMIT = 5
HARD_STOP = 7
TAG = "[REQUEST: Speak freely"
ORDER = (
    "Blocked %d times this turn. Reply only with `[REQUEST: Speak freely? (Y/N)]`, "
    "one line naming the rules that keep blocking, and the answer so far." % LIMIT
)


class _Locked:
    def __enter__(self):
        self.fh = open(LOCK, "a")
        fcntl.flock(self.fh, fcntl.LOCK_EX)
        try:
            with open(STATE) as fh:
                self.state = json.load(fh)
        except (OSError, ValueError):
            self.state = {}
        return self.state

    def __exit__(self, *exc):
        try:
            with open(STATE, "w") as fh:
                json.dump(self.state, fh)
        finally:
            fcntl.flock(self.fh, fcntl.LOCK_UN)
            self.fh.close()


def reset(session, exempt=False):
    with _Locked() as state:
        state[session] = {"count": 0, "digest": None, "exempt": bool(exempt)}


def decide(session, digest, reply):
    """Return 'pass', 'block' or 'order' for a reply that broke a rule."""
    with _Locked() as state:
        rec = state.get(session) or {"count": 0, "digest": None, "exempt": False}
        if rec.get("exempt"):
            return "pass"
        n = rec.get("count", 0)
        if n >= HARD_STOP or (n >= LIMIT and TAG in reply):
            return "pass"
        if rec.get("digest") != digest:
            rec["count"] = n + 1
            rec["digest"] = digest
        state[session] = rec
        return "order" if rec["count"] >= LIMIT else "block"
