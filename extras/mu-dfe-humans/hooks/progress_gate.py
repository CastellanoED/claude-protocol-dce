#!/usr/bin/env python3
"""PreToolUse hook on Edit|Write|NotebookEdit. Enforces CLAUDE.md section 0: no
file under the project is edited in a session until PROGRESS.md has been written
in that same session. Returns permissionDecision "deny" with the reason, so the
edit does not happen and Claude is told what to do first.

A write to PROGRESS.md itself is always allowed and records the session in
STATE_DIR. Files outside PROJECT (memory, ~/.claude) are never gated.
"""
import json
import os
import sys

ROOT_FILE = os.path.expanduser("~/.claude/hooks/project_root")
PROJECT = open(ROOT_FILE).read().strip() if os.path.exists(ROOT_FILE) else "/path/to/project"
PROGRESS = os.path.join(PROJECT, "PROGRESS.md")
STATE_DIR = os.path.expanduser("~/.claude/hooks/state/progress_gate")


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    session = payload.get("session_id") or ""
    tool_input = payload.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    if not session or not path:
        sys.exit(0)
    path = os.path.realpath(path)
    if not (path == PROJECT or path.startswith(PROJECT + os.sep)):
        sys.exit(0)

    marker = os.path.join(STATE_DIR, session)
    if path == os.path.realpath(PROGRESS):
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(marker, "w") as fh:
            fh.write(path + "\n")
        sys.exit(0)
    if os.path.exists(marker):
        sys.exit(0)

    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                "CLAUDE.md section 0: PROGRESS.md has not been written in this "
                "session. Propose the plan to the user, wait for approval, then "
                "write PROGRESS.md before editing %s." % os.path.relpath(path, PROJECT)
            ),
        }
    }))
    sys.exit(0)


if __name__ == "__main__":
    main()
