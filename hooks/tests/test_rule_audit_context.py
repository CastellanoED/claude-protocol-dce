#!/usr/bin/env python3
"""Check that the rule-audit prompt carries the reply a bare user answer refers to.

Builds a synthetic transcript and inspects the prompt; no model is called.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from stop_rule_audit import build_prompt, last_exchange, split_tag  # noqa: E402

REQUEST = "[REQUEST: Execute the tests on hpc? (Y/N)]"


def rec(role, content, meta=False):
    r = {"message": {"role": role, "content": content}}
    if meta:
        r["isMeta"] = True
    return json.dumps(r) + "\n"


def text(t):
    return [{"type": "text", "text": t}]


TRANSCRIPT = [
    rec("user", "run the tests"),
    rec("assistant", text("Static checks passed.\n\n" + REQUEST)),
    rec("user", "Y"),
    rec("assistant", [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}]),
    rec("user", [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]),
    rec("user", "<system-reminder>\nnoise\n</system-reminder>"),
    rec("assistant", text("Blocked reply.")),
    rec("user", "Stop hook feedback:\n[stop_rule_audit.py]: Rule violation", meta=True),
    rec("assistant", text("Current reply.")),
]


def main():
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "t.jsonl")
        with open(path, "w") as fh:
            fh.writelines(TRANSCRIPT)
        prev, user = last_exchange(path)
        prompt = build_prompt("rules", prev, user, "Current reply.")
        checks = [
            ("user message is the bare answer", user == "Y"),
            ("previous reply holds the request", REQUEST in prev),
            ("current reply is not taken as previous", "Current reply." not in prev),
            ("Stop-hook feedback is not taken as the user message", "Stop hook" not in user),
            ("prompt carries the request", REQUEST in prompt),
            ("tag is split from the violation text",
             split_tag("ADVICE Output style: unrequested advice.")
             == ("ADVICE", "Output style: unrequested advice.")),
            ("bracketed tag is accepted", split_tag("[READY] no line")[0] == "READY"),
            ("untagged violation is OTHER with full text",
             split_tag("Output style: filler.") == ("OTHER", "Output style: filler.")),
            ("prompt lists the tags", "UNANSWERED" in prompt),
            ("missing transcript returns empty strings",
             last_exchange(os.path.join(tmp, "absent.jsonl")) == ("", "")),
        ]
    for name, ok in checks:
        failures += not ok
        print("%s  %s" % ("PASS" if ok else "FAIL", name))
    print("%d failure(s)" % failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
