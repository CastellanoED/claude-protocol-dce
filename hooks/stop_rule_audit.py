#!/usr/bin/env python3
"""Stop hook. Sends the final reply, the judgment rules (sections 1, 3, 4, 6 of
CLAUDE.md and of any ~/.claude/rules/*.md) and the active output style to
Haiku via `claude -p`.
A violation blocks the turn end with exit 2 and is appended to
rule_violations.log. Fails open on any error or timeout.

Blocks share a per-turn budget with stop_style_check.py (block_budget.py): the
5th block orders a speak-freely request.
"""
import datetime
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stop_style_check import last_assistant_text  # noqa: E402
import block_budget  # noqa: E402

HOME = os.path.expanduser("~/.claude")
CLAUDE_MD = os.path.join(HOME, "CLAUDE.md")
RULES_DIR = os.path.join(HOME, "rules")
STYLE_MD = os.path.join(HOME, "output-styles", "amsdos-protocol.md")
STATE = os.path.join(HOME, "hooks", ".rule_audit_state.json")
LOG = os.path.join(HOME, "hooks", "rule_violations.log")
TIMING = os.path.join(HOME, "hooks", "rule_audit_timing.log")
PASSED = os.path.join(HOME, "hooks", ".pre_audited.json")
SECTIONS = ("1", "3", "4", "6")
TIMEOUT = 45
MAX_REPLY_CHARS = 12000
MAX_USER_CHARS = 3000
MAX_PREV_CHARS = 1500
TAGS = ("READY", "REPORT", "REPEAT", "ADVICE", "FILLER", "METAPHOR",
        "UNANSWERED", "EXEC", "OTHER")


def rule_text():
    out = []
    for path in [CLAUDE_MD] + sorted(glob.glob(os.path.join(RULES_DIR, "*.md"))):
        try:
            with open(path) as fh:
                md = fh.read()
        except OSError:
            continue
        for block in re.split(r"(?m)^(?=## )", md):
            m = re.match(r"## (\d+)\.", block)
            if m and m.group(1) in SECTIONS:
                out.append(block.strip())
    try:
        with open(STYLE_MD) as fh:
            style = fh.read()
        style = re.sub(r"(?s)\A---.*?---\s*", "", style)
        out.append("## Output style\n" + style.strip())
    except OSError:
        pass
    return "\n\n".join(out)


def _text_of(msg):
    content = msg.get("content")
    if isinstance(content, str):
        parts = [content]
    elif isinstance(content, list):
        parts = [b.get("text", "") for b in content
                 if isinstance(b, dict) and b.get("type") == "text"]
    else:
        parts = []
    return "\n".join(p for p in parts if p.strip())


def last_exchange(path):
    """Return (previous assistant reply, last user message) from a transcript.

    The previous reply is the last assistant text before the last real user
    message, so a bare answer such as `Y` can be read against its question.
    """
    prev, user, seen = "", "", ""
    try:
        with open(path, errors="replace") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if rec.get("isMeta"):
                    continue
                msg = rec.get("message") or {}
                joined = _text_of(msg)
                if not joined:
                    continue
                if msg.get("role") == "assistant":
                    seen = joined
                elif msg.get("role") == "user" and "<system-reminder>" not in joined[:40]:
                    prev, user = seen, joined
    except OSError:
        return "", ""
    return prev, user


PROMPT = """You audit one assistant reply against a rule set. Flag only clear,
specific violations that are visible in the reply text itself. Do not flag
style preferences the rules do not state. Do not flag the absence of a tool
call you cannot see. Mechanical checks (em dashes, question count, word count,
fence length, the final `Ready` line, verbatim repeats) are handled elsewhere;
skip them.

Start each violation with exactly one category tag:
READY (final line), REPORT (three-part report form), REPEAT (restates an
earlier reply), ADVICE (unrequested advice or steering), FILLER (filler or
narration), METAPHOR (figurative language), UNANSWERED (does not answer the
user's message), EXEC (execution gate), OTHER (anything else).

Answer with one JSON object and nothing else:
{{"ok": true}} or {{"ok": false, "violations": ["<TAG> <rule>: <what in the reply breaks it>", ...]}}

<rules>
{rules}
</rules>

<previous_assistant_reply>
{prev}
</previous_assistant_reply>

<user_message>
{user}
</user_message>

<assistant_reply>
{reply}
</assistant_reply>
"""


def build_prompt(rules, prev, user, reply):
    return PROMPT.format(rules=rules, prev=prev[-MAX_PREV_CHARS:],
                         user=user[-MAX_USER_CHARS:],
                         reply=reply[-MAX_REPLY_CHARS:])


def audit(rules, prev, user, reply):
    env = dict(os.environ, CLAUDE_RULE_AUDIT="1")
    cmd = ["claude", "-p", "--model", "haiku", "--output-format", "text",
           "--no-session-persistence",
           "--settings", '{"disableAllHooks":true}']
    prompt = build_prompt(rules, prev, user, reply)
    res = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                         timeout=TIMEOUT, env=env, cwd="/tmp")
    if res.returncode != 0:
        return None
    m = re.search(r"\{.*\}", res.stdout, re.S)
    if not m:
        return None
    data = json.loads(m.group(0))
    if data.get("ok", True):
        return []
    return [str(v) for v in data.get("violations") or []]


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


def split_tag(violation):
    """Return (tag, text); the tag is OTHER when the model gave none."""
    head, _, rest = violation.strip().partition(" ")
    tag = head.strip("[]:").upper()
    if tag in TAGS and rest.strip():
        return tag, rest.strip()
    return "OTHER", violation.strip()


def log(session, found):
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    try:
        with open(LOG, "a") as fh:
            for v in found:
                tag, text = split_tag(v)
                fh.write("%s\t%s\t%s\t%s\n"
                         % (stamp, session[:8], tag, text.replace("\n", " ")))
    except OSError:
        pass


def log_timing(session, start, outcome):
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    try:
        with open(TIMING, "a") as fh:
            fh.write("%s\t%s\t%.2f\t%s\n"
                     % (stamp, session[:8], time.monotonic() - start, outcome))
    except OSError:
        pass


def main():
    if os.environ.get("CLAUDE_RULE_AUDIT"):
        sys.exit(0)
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    if payload.get("stop_hook_active"):
        sys.exit(0)
    path = payload.get("transcript_path") or ""
    session = payload.get("session_id") or "default"
    if not path:
        sys.exit(0)
    waited = time.monotonic()
    reply = last_assistant_text(path)
    if not reply.strip():
        log_timing(session, waited, "no_reply")
        sys.exit(0)

    pre = hashlib.sha1(reply.strip().encode("utf-8", "replace")).hexdigest()
    try:
        with open(PASSED) as fh:
            if pre in json.load(fh):
                sys.exit(0)
    except (OSError, ValueError):
        pass

    digest = hashlib.sha1(reply.encode("utf-8", "replace")).hexdigest()
    state = load_state()
    record = state.get(session) or {}
    if record.get("hash") == digest:
        sys.exit(0)

    start = time.monotonic()
    try:
        found = audit(rule_text(), *last_exchange(path), reply)
    except Exception as exc:
        log_timing(session, start, type(exc).__name__)
        sys.exit(0)
    log_timing(session, start,
               "error" if found is None else "violations=%d" % len(found))
    if not found:
        sys.exit(0)

    log(session, found)
    verdict = block_budget.decide(session, digest, reply)
    if verdict == "pass":
        sys.exit(0)
    state[session] = {"hash": digest}
    save_state(state)
    lines = "\n".join("- " + f for f in found) + "\n"
    if verdict == "order":
        sys.stderr.write(block_budget.ORDER + "\n" + lines)
    else:
        sys.stderr.write(
            "Rule audit (Haiku) flagged the reply just written. Rewrite it in "
            "full, including the complete answer to the user's question, then "
            "finish:\n" + lines
        )
    sys.exit(2)


if __name__ == "__main__":
    main()
