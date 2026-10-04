#!/usr/bin/env python3
"""Stop hook. Refuses to end a turn whose final message breaks a checkable rule in
CLAUDE.md section 6. Exit 2 feeds the violation back so the reply is rewritten
before it stands. Deterministic checks only: tone and enthusiasm are not testable
here, because Stop accepts command hooks and not the model-judgement kind.

Blocks share a per-turn budget with stop_rule_audit.py (block_budget.py): the
5th block orders a speak-freely request.
"""
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import block_budget  # noqa: E402

STATE = os.path.expanduser("~/.claude/hooks/.stop_state.json")
MAX_WORDS = 450
MAX_FENCE_LINES = 100
MAX_QUESTIONS = 1


def last_assistant_text(path):
    text = ""
    try:
        with open(path, errors="replace") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                msg = rec.get("message") or {}
                if msg.get("role") != "assistant":
                    continue
                content = msg.get("content")
                if not isinstance(content, list):
                    continue
                parts = [b.get("text", "") for b in content
                         if isinstance(b, dict) and b.get("type") == "text"]
                if parts:
                    text = "\n".join(parts)
    except OSError:
        return ""
    return text


def split_fences(text):
    """Return (prose_lines, fence_block_lengths)."""
    prose, blocks, cur, inside = [], [], 0, False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            if inside:
                blocks.append(cur)
                cur = 0
            inside = not inside
            continue
        if inside:
            cur += 1
        else:
            prose.append(line)
    if inside:
        blocks.append(cur)
    return prose, blocks


def violations(text):
    prose, blocks = split_fences(text)
    body = "\n".join(prose)
    out = []
    if "—" in body:
        out.append("contains an em dash; use commas, colons, semicolons or parentheses")
    questions = [ln for ln in prose if ln.strip().endswith("?")]
    if len(questions) > MAX_QUESTIONS:
        out.append("asks %d questions; CLAUDE.md allows one per turn" % len(questions))
    if blocks and max(blocks) > MAX_FENCE_LINES:
        out.append("has a %d-line fenced block; cap is %d, write it to disk instead"
                   % (max(blocks), MAX_FENCE_LINES))
    words = len(body.split())
    if words > MAX_WORDS:
        out.append("runs %d words of prose; cap is %d, cut the narration" % (words, MAX_WORDS))
    return out


def load_state():
    try:
        with open(STATE) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_state(state):
    try:
        with open(STATE, "w") as fh:
            json.dump(state, fh)
    except OSError:
        pass


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    path = payload.get("transcript_path") or ""
    session = payload.get("session_id") or "default"
    text = last_assistant_text(path) if path else ""
    if not text.strip():
        sys.exit(0)

    found = violations(text)
    if not found:
        sys.exit(0)

    digest = hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()
    state = load_state()
    record = state.get(session) or {}
    if record.get("hash") == digest:
        sys.exit(0)
    verdict = block_budget.decide(session, digest, text)
    if verdict == "pass":
        sys.exit(0)

    state[session] = {"hash": digest}
    save_state(state)
    lines = "\n".join("- " + f for f in found) + "\n"
    if verdict == "order":
        sys.stderr.write(block_budget.ORDER + "\n" + lines)
    else:
        sys.stderr.write(
            "CLAUDE.md section 6 violation in the reply just written. Rewrite it "
            "in full, including the complete answer to the user's question, "
            "then finish:\n" + lines
        )
    sys.exit(2)


if __name__ == "__main__":
    main()
