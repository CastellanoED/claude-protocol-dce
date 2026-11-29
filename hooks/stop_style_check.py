#!/usr/bin/env python3
"""Stop hook. Refuses to end a turn whose final message breaks a checkable rule in
CLAUDE.md section 6 or the output style: em dash, more than one question, long
fenced block, long prose, no final `Ready` line, a malformed three-part report,
a verbatim repeat of the previous reply, or a progress-narration first line.
A three-part report is malformed when a field is missing, Action Taken has more
than one sentence, the Status Code is unknown, it answers a user message that
ends in `?`, anything follows the Output Block except one question or
`[REQUEST:` line and `Ready`, the Output Block
holds a fenced block over 25 lines (diffs excepted), or PENDING_INPUT asks for
nothing. Exit 2 feeds the violation back so the reply is rewritten before it
stands. Deterministic checks only: tone and enthusiasm are not testable here,
because Stop accepts command hooks and not the model-judgement kind.

Two candidate checks log to hooks/style_candidates.log without blocking: a
completed task reported in prose with no three-part form, and an English reply
to a Spanish message.

Blocks share a per-turn budget with stop_rule_audit.py (block_budget.py): the
5th block orders a speak-freely request.
"""
import datetime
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
CANDIDATES = os.path.expanduser("~/.claude/hooks/style_candidates.log")
MAX_OUTPUT_FENCE = 25
OUTPUT_RE = re.compile(r"^\*\*Output Block:\*\*(.*)$", re.M)
REQUEST_TAG = "[REQUEST:"
QUESTION_RE = re.compile(r"\?(?=[\s)\"'*_\]]|$)")
CODE_SPAN_RE = re.compile(r"`[^`\n]*`")
URL_RE = re.compile(r"https?://\S+")
COMPLETION = ("i wrote", "i applied", "i submitted", "i edited", "i committed",
              "i pushed", "i ran ", "i rebuilt", "i updated", "wrote ", "applied ",
              "submitted ", "edited ", "committed ", "pushed ", "rebuilt ")
SPANISH_WORDS = {"que", "por", "para", "los", "las", "una", "pero", "como", "está",
                 "esto", "esta", "hay", "más", "también", "qué", "cómo", "porque",
                 "del", "muy", "sí", "puedes", "hacer", "ahora", "todo", "cuando"}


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


def output_block_violations(text):
    """Only the Output Block's own content and a final `Ready` may follow it."""
    match = OUTPUT_RE.search(text)
    after = [ln for ln in text[match.end():].split("\n") if ln.strip()]
    if not match.group(1).strip() and after and after[0].lstrip().startswith("```"):
        fence_lang = after[0].strip()[3:].strip().lower()
        close = next((i for i in range(1, len(after))
                      if after[i].lstrip().startswith("```")), len(after))
        size = close - 1
        rest = after[close + 1:]
        if size > MAX_OUTPUT_FENCE and fence_lang != "diff":
            return ["Output Block fenced block has %d lines; cap is %d, summarise it "
                    "or give the file path" % (size, MAX_OUTPUT_FENCE)]
    elif not match.group(1).strip() and after:
        rest = after[1:]
    else:
        rest = after
    rest = [ln.strip() for ln in rest]
    if len(rest) == 2 and (REQUEST_TAG in rest[0] or rest[0].endswith("?")):
        rest = rest[1:]
    if rest not in ([], ["Ready"]):
        return ["text after the Output Block; only one question or `[REQUEST:` "
                "line and `Ready` may follow it"]
    return []


def report_violations(text, user="", prose=()):
    out = []
    status = STATUS_RE.search(text)
    if not status:
        return out
    if user.strip().endswith("?"):
        out.append("the user asked a question; answer it directly, not with the "
                   "three-part report")
    if status.group(1) not in STATUS_CODES:
        out.append("Status Code must be SUCCESS, FAILURE or PENDING_INPUT")
    elif status.group(1) == "PENDING_INPUT" and not any(
            "?" in ln or REQUEST_TAG in ln for ln in prose):
        out.append("Status Code is PENDING_INPUT but the reply asks for nothing")
    action = ACTION_RE.search(text)
    if not action or not OUTPUT_RE.search(text):
        out.append("three-part report needs **Status Code:**, **Action Taken:** "
                   "and **Output Block:**")
        return out
    if SENTENCE_BREAK_RE.search(action.group(1).strip()):
        out.append("Action Taken has more than one sentence; use one")
    out += output_block_violations(text)
    return out


def count_questions(prose):
    n = 0
    for ln in prose:
        if REQUEST_TAG in ln:
            continue
        n += len(QUESTION_RE.findall(URL_RE.sub("", CODE_SPAN_RE.sub("", ln))))
    return n


def spanish_score(text):
    words = set(re.findall(r"[a-záéíóúüñ]+", text.lower()))
    return len(words & SPANISH_WORDS) + (3 if re.search(r"[¿¡ñ]", text.lower()) else 0)


def candidates(text, user=""):
    """Checks that log instead of blocking. Returns (tag, detail) pairs."""
    out = []
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    opener = lines[0].lstrip("*#> ").lower() if lines else ""
    if not STATUS_RE.search(text) and opener.startswith(COMPLETION):
        out.append(("NOREPORT", lines[0][:120]))
    prose, _ = split_fences(text)
    reply = CODE_SPAN_RE.sub("", "\n".join(prose))
    if spanish_score(user) >= 3 and spanish_score(reply) == 0:
        out.append(("LANGUAGE", user.strip()[:120]))
    return out


def log_candidates(found, session):
    if not found:
        return
    stamp = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    try:
        with open(CANDIDATES, "a") as fh:
            for tag, detail in found:
                fh.write("%s\t%s\t%s\t%s\n" % (stamp, session[:8], tag,
                                               " ".join(detail.split())))
    except OSError:
        pass


def normalise(text):
    return " ".join(text.split())


def violations(text, prev="", user=""):
    prose, blocks = split_fences(text)
    body = "\n".join(prose)
    out = []
    if "—" in text:
        out.append("contains an em dash; use commas, colons, semicolons or parentheses")
    asked = count_questions(prose)
    if asked > MAX_QUESTIONS:
        out.append("asks %d questions; CLAUDE.md allows one per turn" % asked)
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
    out += report_violations(text, user, prose)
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
    prev, user = last_exchange(path)
    found = violations(text, prev, user)
    digest = hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()
    state = load_state()
    record = state.get(session) or {}
    if record.get("logged") != digest:
        log_candidates(candidates(text, user), session)
        record["logged"] = digest
        state[session] = record
        save_state(state)
    if not found:
        sys.exit(0)
    if record.get("hash") == digest:
        sys.exit(0)
    verdict = block_budget.decide(session, digest, text)
    if verdict == "pass":
        sys.exit(0)

    record["hash"] = digest
    state[session] = record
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
