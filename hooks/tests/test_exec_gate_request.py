#!/usr/bin/env python3
"""Check the approval rule of exec_gate.py against synthetic transcripts.

Each case pipes a PreToolUse payload into the hook and reads its decision.
"""
import json
import os
import subprocess
import sys
import tempfile

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "exec_gate.py")
PRE_AUDIT = os.path.join(os.path.dirname(HOOK), "pre_audit.py")
REQUEST = "Proposal.\n\n[REQUEST: Execute the push on hpc? (Y/N)]"


def rec(role, text):
    return json.dumps({"message": {"role": role,
                                   "content": [{"type": "text", "text": text}]}}) + "\n"


def decision(transcript, command):
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command},
                          "transcript_path": transcript})
    out = subprocess.run([sys.executable, HOOK], input=payload,
                         capture_output=True, text=True).stdout
    if not out.strip():
        return "pass"
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"]


def transcript(tmp, name, records):
    path = os.path.join(tmp, name + ".jsonl")
    with open(path, "w") as fh:
        fh.writelines(records)
    return path


def main():
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        yes = transcript(tmp, "yes", [rec("assistant", REQUEST), rec("user", "Y")])
        no_req = transcript(tmp, "noreq", [rec("assistant", "Done."), rec("user", "push")])
        said_no = transcript(tmp, "no", [rec("assistant", REQUEST), rec("user", "N")])
        cases = [
            ("request answered Y asks", yes, "git push origin main", "ask"),
            ("no request denies", no_req, "git push origin main", "deny"),
            ("request answered N denies", said_no, "git push origin main", "deny"),
            ("missing transcript asks", os.path.join(tmp, "absent.jsonl"),
             "git push origin main", "ask"),
            ("read-only command passes", no_req, "git log -1", "pass"),
            ("pre_audit is never gated", no_req,
             "python3 %s 2>&1 | tail -8" % PRE_AUDIT, "pass"),
            ("pre_audit does not exempt a chained write", no_req,
             "python3 %s; git push" % PRE_AUDIT, "deny"),
        ]
        for name, path, command, expected in cases:
            got = decision(path, command)
            ok = got == expected
            failures += not ok
            print("%s  %s  expected=%s got=%s" % ("PASS" if ok else "FAIL", name, expected, got))
    print("%d failure(s)" % failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
