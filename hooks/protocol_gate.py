#!/usr/bin/env python3
"""UserPromptSubmit hook. Resets the per-turn block budget and reports the
session's current token exposure so the budget rules are actionable."""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import block_budget  # noqa: E402
from stop_style_check import last_assistant_text  # noqa: E402

BUDGET = {
    4: "BUDGET NOTICE: session is large. Batch aggressively and propose /compact.",
    8: "BUDGET WARNING: session is very large and every call is now expensive. "
       "Update PROGRESS.md and recommend /clear before continuing.",
}


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        payload = {}
    extra = ""
    path = payload.get("transcript_path") or ""
    session = payload.get("session_id") or "default"
    granted = False
    try:
        prompt = payload.get("prompt") or ""
        if re.match(r"\s*y(es)?\b", prompt, re.I) and path:
            last = last_assistant_text(path)
            granted = last.rfind(block_budget.TAG) >= 0 and \
                last.rfind(block_budget.TAG) == last.rfind("[REQUEST:")
        block_budget.reset(session, exempt=granted)
    except Exception:
        pass
    if granted:
        extra += "\n\nSpeak-freely granted for this reply: the Stop hooks will not block it."
    try:
        if path and os.path.exists(path):
            mb = os.path.getsize(path) / 1_000_000
            level = max((k for k in BUDGET if mb >= k), default=None)
            if level:
                extra += "\n\n%s (transcript %.0f MB)" % (BUDGET[level], mb)
    except OSError:
        pass
    out = {"suppressOutput": True}
    if extra:
        out["hookSpecificOutput"] = {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": extra.strip(),
        }
        out["systemMessage"] = extra.strip()
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main()
