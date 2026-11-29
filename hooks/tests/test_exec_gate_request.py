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


def decision(transcript, command, tool="Bash", background=False):
    tool_input = {"command": command}
    if background:
        tool_input["run_in_background"] = True
    payload = json.dumps({"tool_name": tool, "tool_input": tool_input,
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
        script = transcript(tmp, "script", [
            rec("assistant", "[REQUEST: Execute python3 scripts/foo.py in the "
                             "background on hpc? (Y/N)]"), rec("user", "y")])
        cases = [
            ("request answered Y asks", yes, "git push origin main", "ask"),
            ("command outside the approved request denies", yes,
             "git commit -m x", "deny"),
            ("one write in scope and one outside denies", yes,
             "git push && git rebase main", "deny"),
            ("named script in scope asks", script, "python3 scripts/foo.py", "ask"),
            ("other script outside scope denies", script, "python3 scripts/bar.py", "deny"),
            ("background run named in the request asks", script,
             "python3 scripts/foo.py", "ask", "Bash", True),
            ("background run without a request denies", no_req, "tail -f log", "deny",
             "Bash", True),
            ("background run not named in the request denies", yes, "tail -f log",
             "deny", "Bash", True),
            ("Monitor without a request denies", no_req, "squeue -u me", "deny",
             "Monitor"),
            ("gh repo create without a request denies", no_req,
             "gh repo create me/x --private", "deny"),
            ("gh auth setup-git without a request denies", no_req,
             "gh auth setup-git", "deny"),
            ("gh api POST without a request denies", no_req,
             "gh api -X POST repos/me/x/issues", "deny"),
            ("gh read-only passes", no_req, "gh repo view me/x", "pass"),
            ("gh api GET passes", no_req, "gh api repos/me/x", "pass"),
            ("untokenizable script run denies", no_req, "python3 foo.py \"", "deny"),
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
        for name, path, command, expected, *extra in cases:
            got = decision(path, command, *extra)
            ok = got == expected
            failures += not ok
            print("%s  %s  expected=%s got=%s" % ("PASS" if ok else "FAIL", name, expected, got))
    print("%d failure(s)" % failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
