#!/usr/bin/env python3
"""Audit a drafted reply before it is shown. Runs the mechanical checks of
stop_style_check.py and the Haiku judgment audit of stop_rule_audit.py on the
draft in .draft.md, and prints PASS or the violations. A passing draft's hash
is recorded so stop_rule_audit.py does not audit the same text again.

Usage: python3 ~/.claude/hooks/pre_audit.py
"""
import glob
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stop_style_check import violations  # noqa: E402
from stop_rule_audit import audit, last_exchange, rule_text  # noqa: E402

HOME = os.path.expanduser("~/.claude")
DRAFT = os.path.join(HOME, "hooks", ".draft.md")
PASSED = os.path.join(HOME, "hooks", ".pre_audited.json")
KEEP = 50


def digest(text):
    return hashlib.sha1(text.strip().encode("utf-8", "replace")).hexdigest()


def newest_transcript():
    paths = glob.glob(os.path.join(HOME, "projects", "*", "*.jsonl"))
    return max(paths, key=os.path.getmtime) if paths else ""


def record_pass(text):
    try:
        with open(PASSED) as fh:
            seen = json.load(fh)
    except (OSError, ValueError):
        seen = []
    seen = (seen + [digest(text)])[-KEEP:]
    with open(PASSED, "w") as fh:
        json.dump(seen, fh)


def main():
    try:
        with open(DRAFT) as fh:
            text = fh.read()
    except OSError:
        print("NO DRAFT: write the reply to %s first" % DRAFT)
        return 1
    if not text.strip():
        print("NO DRAFT: %s is empty" % DRAFT)
        return 1

    exchange = last_exchange(newest_transcript())
    found = list(violations(text, exchange[0]))
    try:
        judged = audit(rule_text(), *exchange, text)
    except Exception as exc:
        judged = None
        print("AUDIT UNAVAILABLE: %s" % type(exc).__name__)
    if judged is None:
        print("AUDIT UNAVAILABLE: judgment audit returned nothing")
    else:
        found += judged

    if found:
        print("\n".join("- " + f for f in found))
        return 1
    record_pass(text)
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
