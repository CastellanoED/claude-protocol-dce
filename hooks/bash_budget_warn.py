#!/usr/bin/env python3
"""PreToolUse hook on Bash. Warn-only: never denies a command. Flags shell
commands whose output is unbounded, which is what inflates context and therefore
the per-round-trip cost of every later call."""
import json
import re
import sys

# (pattern, advice). Each pattern fires only if the command carries no output bound.
RULES = [
    (r"\bgit\s+(log|diff|show|blame)\b", "add -n / --stat / --name-only"),
    (r"\b(cat|less|more)\s+\S", "pipe through head -50 or grep the field you need"),
    (r"\bfind\b", "append | head -50"),
    (r"\bls\s+-[a-zA-Z]*R", "recursive ls: append | head -50"),
    (r"\b(grep|rg|ugrep)\b", "add -c, -m N, or -l"),
    (r"\b(sacct|squeue)\b", "add --format and -n"),
    (r"\bRscript\b|\bpython3?\s+\S+\.py\b", "route stdout to a file and report the shape"),
    (r"\bjq\b", "bound with 'first', '.[0:5]', or 'length'"),
]

BOUNDED = re.compile(
    r"\|\s*(head|tail|wc|sort\s+-\S*\s*\|\s*head)\b"
    r"|\bhead\s+-\d|\btail\s+-\d|\bwc\b|\s-n\s*\d|\s-m\s*\d|\s-c\b|\s-l\b"
    r"|>\s*\S|--stat\b|--name-only\b|--format"
)


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    cmd = (payload.get("tool_input") or {}).get("command") or ""
    if not cmd or BOUNDED.search(cmd):
        sys.exit(0)
    hits = [advice for pat, advice in RULES if re.search(pat, cmd)]
    if not hits:
        sys.exit(0)
    msg = (
        "BUDGET WARNING (advisory, not a block): this command has no output bound. "
        + "; ".join(dict.fromkeys(hits))
        + ". Unbounded output inflates context, and every later tool call re-sends "
        "that context. If you already know the output is small, proceed."
    )
    json.dump(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "additionalContext": msg,
            },
            "suppressOutput": True,
        },
        sys.stdout,
    )


if __name__ == "__main__":
    main()
