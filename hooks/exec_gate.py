#!/usr/bin/env python3
"""PreToolUse hook on Bash. Enforces CLAUDE.md section 1: no script, build, or git
write runs without approval. A gated command is denied unless the previous
assistant reply contains a [REQUEST: line and the user answered Y or yes. An
approved command returns permissionDecision "ask", so Claude Code raises its own
permission prompt even under auto or acceptEdits mode. pre_audit.py is never gated.

Gated: named scripts (Rscript x.R, python3 x.py, bash x.sh), inline interpreter
code (python3 -c, python3 -, Rscript -e, bash -c), SLURM submission, builds
(make, LaTeX), workflow engines, and git writes.
Ungated: text tools (awk, grep, jq, sed, cat), syntax checks (bash -n), version
queries, and every read-only git or SLURM query.
"""
import fnmatch
import json
import os
import re
import shlex
import socket
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from stop_rule_audit import last_exchange  # noqa: E402

BYPASS_FILE = os.path.expanduser("~/.claude/hooks/exec_gate_bypass.txt")
PRE_AUDIT = os.path.realpath(os.path.join(HERE, "pre_audit.py"))
REQUEST_TAG = "[REQUEST:"
YES = re.compile(r"\s*(y|yes)\b", re.I)

ALWAYS = {
    "sbatch": "SLURM job submission",
    "srun": "SLURM interactive run",
    "salloc": "SLURM allocation",
    "scancel": "SLURM job cancellation",
    "scontrol": "SLURM control write",
    "make": "build",
    "cmake": "build",
    "pdflatex": "LaTeX build",
    "xelatex": "LaTeX build",
    "lualatex": "LaTeX build",
    "latexmk": "LaTeX build",
    "bibtex": "bibliography build",
    "biber": "bibliography build",
    "snakemake": "workflow run",
    "nextflow": "workflow run",
}

RUNNERS = {
    "rscript": (".r",),
    "r": (".r",),
    "python": (".py",),
    "python2": (".py",),
    "python3": (".py",),
    "bash": (".sh",),
    "sh": (".sh",),
    "zsh": (".sh",),
    "ksh": (".sh",),
    "perl": (".pl",),
}
SHELLS = {"bash", "sh", "zsh", "ksh"}
INLINE_FLAGS = {"-e", "-c", "-m", "-"}
VERSION_FLAGS = ("--version", "--help", "-V", "-h")

GIT_WRITES = {
    "commit", "push", "pull", "merge", "rebase", "reset", "checkout", "switch",
    "cherry-pick", "revert", "tag", "am", "apply", "clean", "stash", "rm", "mv",
    "filter-branch", "gc", "prune", "init", "remote", "submodule", "worktree",
    "restore", "notes", "replace",
}

WRAPPERS = {
    "micromamba", "conda", "mamba", "env", "nohup", "time", "timeout", "stdbuf",
    "exec", "command", "xargs", "sudo", "nice", "ionice", "setsid",
}
WRAPPER_VALUE_FLAGS = {"-n", "--name", "-p", "--prefix", "--cwd", "-u", "-s"}
OPERATORS = {"|", "||", "&&", ";", "&", "(", ")", "{", "}", "!", "\n"}


def strip_heredocs(cmd):
    """Remove heredoc bodies so their contents are never read as commands."""
    lines = cmd.split("\n")
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        delims = re.findall(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?", line)
        i += 1
        for delim in delims:
            while i < len(lines) and lines[i].strip() != delim:
                i += 1
            i += 1
    return "\n".join(out)


def tokenize(cmd):
    lex = shlex.shlex(cmd, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    return list(lex)


def basename(tok):
    return os.path.basename(os.path.expanduser(tok)).lower()


def segments(tokens):
    """Split a token list on control operators. Each segment starts in command position."""
    seg, out = [], []
    for tok in tokens:
        if tok in OPERATORS:
            if seg:
                out.append(seg)
            seg = []
        else:
            seg.append(tok)
    if seg:
        out.append(seg)
    return out


def peel_wrappers(seg):
    """Advance past env assignments and wrapper commands to the real executable."""
    i = 0
    while i < len(seg):
        tok = seg[i]
        if "=" in tok and not tok.startswith("-") and re.match(r"^\w+=", tok):
            i += 1
            continue
        if basename(tok) in WRAPPERS:
            i += 1
            while i < len(seg):
                nxt = seg[i]
                if nxt in ("run", "activate", "exec"):
                    i += 1
                elif nxt in WRAPPER_VALUE_FLAGS:
                    i += 2
                elif nxt.startswith("-"):
                    i += 1
                else:
                    break
            continue
        break
    return seg[i:]


def inspect(seg):
    """Return a reason string if this segment needs approval, else None."""
    seg = peel_wrappers(seg)
    if not seg:
        return None
    exe = basename(seg[0])
    args = seg[1:]
    lower = [a.lower() for a in args]

    if exe in ALWAYS:
        return "%s (%s)" % (seg[0], ALWAYS[exe])

    if exe == "git":
        j = 0
        while j < len(args) and args[j].startswith("-"):
            j += 2 if args[j] in ("-c", "-C", "--git-dir", "--work-tree") else 1
        if j < len(args):
            sub = args[j].lower()
            if sub in GIT_WRITES:
                return "git %s (git write)" % sub
            if sub == "branch" and any(f in lower for f in ("-d", "-D", "-m", "-M")):
                return "git branch (git write)"
        return None

    if exe in RUNNERS:
        if any(a in VERSION_FLAGS for a in args):
            return None
        if exe in SHELLS and "-n" in lower:
            return None
        inline = next((a for a in lower if a in INLINE_FLAGS), None)
        if inline:
            return "%s %s (inline code)" % (seg[0], inline)
        script = next((a for a in args if a.lower().endswith(RUNNERS[exe])), None)
        if script:
            return "%s %s (script run)" % (seg[0], script)
        if exe == "r" and any(a in lower for a in ("cmd", "-f", "--file")):
            return "R (script run)"
    return None


def fallback_scan(cmd):
    """Used when the command will not tokenize. Errs toward asking."""
    for name, what in ALWAYS.items():
        if re.search(r"(^|[\s/;|&])%s\s" % re.escape(name), cmd):
            return "%s (%s)" % (name, what)
    for name, (suffixes, _) in RUNNERS.items():
        for suf in suffixes:
            if re.search(r"(^|[\s/;|&])%s\s+\S*%s\b" % (re.escape(name), re.escape(suf)), cmd, re.I):
                return "%s (script run)" % name
    for sub in GIT_WRITES:
        if re.search(r"\bgit\s+(-\S+\s+\S+\s+)*%s\b" % re.escape(sub), cmd):
            return "git %s (git write)" % sub
    return None


def bypassed(cmd):
    try:
        with open(BYPASS_FILE) as fh:
            for line in fh:
                pat = line.strip()
                if pat and not pat.startswith("#") and fnmatch.fnmatch(cmd, pat):
                    return True
    except OSError:
        pass
    return False


def is_pre_audit(seg):
    return (len(seg) >= 2 and basename(seg[0]).startswith("python")
            and os.path.realpath(os.path.expanduser(seg[1])) == PRE_AUDIT)


def approved(transcript):
    """True or False from the last exchange; None when the transcript is unreadable."""
    if not transcript or not os.path.isfile(transcript):
        return None
    prev, user = last_exchange(transcript)
    return REQUEST_TAG in prev and bool(YES.match(user))


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    cmd = (payload.get("tool_input") or {}).get("command") or ""
    if not cmd.strip() or bypassed(cmd):
        sys.exit(0)

    stripped = strip_heredocs(cmd)
    try:
        reasons = [r for seg in segments(tokenize(stripped))
                   if not is_pre_audit(seg) and (r := inspect(seg))]
        reason = reasons[0] if reasons else None
    except ValueError:
        reason = fallback_scan(stripped)
    if not reason:
        sys.exit(0)

    host = socket.gethostname().split(".")[0]
    request = "[REQUEST: Execute %s on hpc:%s? (Y/N)]" % (reason, host)
    if approved(payload.get("transcript_path")) is False:
        decision = "deny"
        why = ("CLAUDE.md section 1: no approved request in the last exchange. "
               "End the turn with %s and wait for Y." % request)
    else:
        decision = "ask"
        why = ("%s CLAUDE.md section 1 requires approval before any script, build, "
               "or git write." % request)
    json.dump(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": decision,
                "permissionDecisionReason": why,
            }
        },
        sys.stdout,
    )


if __name__ == "__main__":
    main()
