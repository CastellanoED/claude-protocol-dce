#!/usr/bin/env python3
"""Stop hook. Refuses to end a turn whose final message breaks a checkable rule in
CLAUDE.md section 6 or the output style: em dash, more than one question, long
fenced block, long prose, no final `Ready` line, a malformed three-part report,
a verbatim repeat of the previous reply, or a progress-narration first line. Exit 2 feeds the violation back so
the reply is rewritten before it stands. Deterministic checks only: tone and
enthusiasm are not testable here, because Stop accepts command hooks and not the
model-judgement kind.

Blocks share a per-turn budget with stop_rule_audit.py (block_budget.py): the
5th block orders a speak-freely request.
"""
import hashlib
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import block_budget  # noqa: E402

STATE = os.path.expanduser("~/.claude/hooks/.stop_state.json")
MAX_WORDS = 450
MAX_FENCE_LINES = 100
MAX_QUESTIONS = 1
STATUS_CODES = ("SUCCESS", "FAILURE", "PENDING_INPUT")
REPLY_WAIT = 3.0
REPLY_POLL = 0.25
STATUS_RE = re.compile(r"^\*\*Status Code:\*\*[ \t]*`?([A-Z_]*)", re.M)
ACTION_RE = re.compile(r"^\*\*Action Taken:\*\*(.*)", re.M)
SENTENCE_BREAK_RE = re.compile(r"[.!?]\s+[A-Z]")
NARRATION = ("now the ", "now i'll", "now i will", "now let", "let me ",
             "next, i", "i'll now", "i will now")


def _scan_reply(path):
    """Return the last assistant text that follows both the last real user
    message and the last tool call, or "" when no such text has been written
    yet. Text followed by a tool call is mid-turn text, not the final reply."""
    text = ""
    try:
        with open(path, errors="replace") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                msg = rec.get("message") or {}
                content = msg.get("content")
                if msg.get("role") == "user" and not rec.get("isMeta"):
                    if isinstance(content, str):
                        said = content
                    elif isinstance(content, list):
                        said = "\n".join(b.get("text", "") for b in content
                                         if isinstance(b, dict) and b.get("type") == "text")
                    else:
                        said = ""
                    if said.strip() and "<system-reminder>" not in said[:40]:
                        text = ""
                    continue
                if msg.get("role") != "assistant" or not isinstance(content, list):
                    continue
                if any(isinstance(b, dict) and b.get("type") == "tool_use" for b in content):
                    text = ""
                    continue
                parts = [b.get("text", "") for b in content
                         if isinstance(b, dict) and b.get("type") == "text"]
                if parts:
                    text = "\n".join(parts)
    except OSError:
        return ""
    return text


def last_assistant_text(path, wait=REPLY_WAIT):
    """The final reply of the current turn. The transcript can lag the Stop
    event, so poll until a reply newer than the last user message appears;
    return "" if none does within `wait` seconds."""
    deadline = time.monotonic() + wait
    while True:
        text = _scan_reply(path)
        if text.strip() or time.monotonic() >= deadline:
            return text
        time.sleep(REPLY_POLL)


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


def report_violations(text):
    out = []
    status = STATUS_RE.search(text)
    if not status:
        return out
    if status.group(1) not in STATUS_CODES:
        out.append("Status Code must be SUCCESS, FAILURE or PENDING_INPUT")
    action = ACTION_RE.search(text)
    if not action or not re.search(r"^\*\*Output Block:\*\*", text, re.M):
        out.append("three-part report needs **Status Code:**, **Action Taken:** "
                   "and **Output Block:**")
    elif SENTENCE_BREAK_RE.search(action.group(1).strip()):
        out.append("Action Taken has more than one sentence; use one")
    return out


def normalise(text):
    return " ".join(text.split())


def violations(text, prev=""):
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
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    opener = lines[0].lstrip("*#> ").lower() if lines else ""
    if opener.startswith(NARRATION):
        out.append("first line narrates progress (%r); state the result instead"
                   % lines[0][:40])
    if not lines or lines[-1] != "Ready":
        out.append("does not end with a final line containing only `Ready`")
    out += report_violations(text)
    if prev.strip() and normalise(text) == normalise(prev):
        out.append("repeats the previous reply word for word; answer the new message")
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

    from stop_rule_audit import last_exchange  # stop_rule_audit imports this module
    found = violations(text, last_exchange(path)[0])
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
            "Protocol violation in the reply just written. Rewrite it "
            "in full, including the complete answer to the user's question, "
            "then finish:\n" + lines
        )
    sys.exit(2)


if __name__ == "__main__":
    main()
