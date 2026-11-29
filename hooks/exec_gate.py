#!/usr/bin/env python3
"""PreToolUse hook on Bash and Monitor. Enforces CLAUDE.md section 1: no script,
build, or git write runs without approval. A gated command is denied unless the
previous assistant reply contains a [REQUEST: line, the user answered Y or yes,
and a [REQUEST: line names what the command runs: the script file name, the
build or SLURM tool, the git subcommand, the gh command group and subcommand,
"background" for a background Bash run, "monitor" or "watch" for a Monitor
call. An approved command returns permissionDecision "ask", so Claude Code
raises its own permission prompt even under auto or acceptEdits mode.
pre_audit.py is never gated.

Gated: named scripts (Rscript x.R, python3 x.py, bash x.sh), inline interpreter
code (python3 -c, python3 -, Rscript -e, bash -c), SLURM submission, builds
(make, LaTeX), workflow engines, git writes, gh writes, background Bash runs,
and every Monitor call.
Ungated: text tools (awk, grep, jq, sed, cat), syntax checks (bash -n), version
queries, and every read-only git, gh or SLURM query.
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

GH_WRITES = {
    "repo": {"create", "delete", "edit", "fork", "rename", "archive", "unarchive",
             "sync", "set-default"},
    "auth": {"login", "logout", "refresh", "setup-git", "switch"},
    "pr": {"create", "merge", "close", "reopen", "edit", "comment", "review",
           "ready", "checkout", "lock", "unlock"},
    "issue": {"create", "close", "reopen", "edit", "comment", "delete", "lock",
              "unlock", "transfer", "pin", "unpin"},
    "release": {"create", "delete", "edit", "upload", "delete-asset"},
    "gist": {"create", "edit", "delete", "rename"},
    "secret": {"set", "delete"},
    "variable": {"set", "delete"},
    "workflow": {"run", "enable", "disable"},
    "run": {"rerun", "cancel", "delete"},
    "label": {"create", "edit", "delete", "clone"},
    "config": {"set", "clear-cache"},
    "extension": {"install", "upgrade", "remove", "create"},
}
GH_API_BODY_FLAGS = {"-f", "-F", "--field", "--raw-field", "--input"}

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


def gh_write(args):
    """Return the gh words that name a write ("repo create", "api"), else None."""
    words = [a for a in args if not a.startswith("-")]
    if not words:
        return None
    group = words[0].lower()
    if group == "api":
        lower = [a.lower() for a in args]
        method = next((lower[i + 1] for i, a in enumerate(lower[:-1])
                       if a in ("-x", "--method")), "")
        if (method and method != "get") or any(a in GH_API_BODY_FLAGS for a in args):
            return ("api",)
        return None
    if len(words) > 1 and words[1].lower() in GH_WRITES.get(group, ()):
        return (group, words[1].lower())
    return None


def inspect(seg):
    """Return (reason, names) if this segment needs approval, else None.
    `names` are the words a [REQUEST: line must contain to cover it."""
    seg = peel_wrappers(seg)
    if not seg:
        return None
    exe = basename(seg[0])
    args = seg[1:]
    lower = [a.lower() for a in args]

    if exe in ALWAYS:
        return "%s (%s)" % (seg[0], ALWAYS[exe]), (exe,)

    if exe == "git":
        j = 0
        while j < len(args) and args[j].startswith("-"):
            j += 2 if args[j] in ("-c", "-C", "--git-dir", "--work-tree") else 1
        if j < len(args):
            sub = args[j].lower()
            if sub in GIT_WRITES:
                return "git %s (git write)" % sub, (sub,)
            if sub == "branch" and any(f in lower for f in ("-d", "-D", "-m", "-M")):
                return "git branch (git write)", ("branch",)
        return None

    if exe == "gh":
        names = gh_write(args)
        if names:
            return "gh %s (gh write)" % " ".join(names), names
        return None

    if exe in RUNNERS:
        if any(a in VERSION_FLAGS for a in args):
            return None
        if exe in SHELLS and "-n" in lower:
            return None
        inline = next((a for a in lower if a in INLINE_FLAGS), None)
        if inline:
            return "%s %s (inline code)" % (seg[0], inline), (exe,)
        script = next((a for a in args if a.lower().endswith(RUNNERS[exe])), None)
        if script:
            return "%s %s (script run)" % (seg[0], script), (basename(script),)
        if exe == "r" and any(a in lower for a in ("cmd", "-f", "--file")):
            return "R (script run)", ("r",)
    return None


def fallback_scan(cmd):
    """Used when the command will not tokenize. Errs toward asking."""
    for name, what in ALWAYS.items():
        if re.search(r"(^|[\s/;|&])%s\s" % re.escape(name), cmd):
            return "%s (%s)" % (name, what), (name,)
    for name, suffixes in RUNNERS.items():
        for suf in suffixes:
            m = re.search(r"(^|[\s/;|&])%s\s+(\S*%s)\b" % (re.escape(name), re.escape(suf)),
                          cmd, re.I)
            if m:
                return "%s (script run)" % name, (basename(m.group(2)),)
    for sub in GIT_WRITES:
        if re.search(r"\bgit\s+(-\S+\s+\S+\s+)*%s\b" % re.escape(sub), cmd):
            return "git %s (git write)" % sub, (sub,)
    if re.search(r"(^|[\s/;|&])gh\s", cmd):
        return "gh (gh command)", ("gh",)
    return None


def covers(request, names):
    """True when every name appears as a word in the [REQUEST: text."""
    low = request.lower()
    return all(re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(n.lower()), low)
               for n in names)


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


def approved_request(transcript):
    """The approved [REQUEST: text from the last exchange, "" when there is none,
    None when the transcript is unreadable."""
    if not transcript or not os.path.isfile(transcript):
        return None
    prev, user = last_exchange(transcript)
    if REQUEST_TAG not in prev or not YES.match(user):
        return ""
    return "\n".join(ln for ln in prev.split("\n") if REQUEST_TAG in ln)


def gated(payload):
    """List of (reason, names) for everything in this tool call that needs approval."""
    if payload.get("tool_name") == "Monitor":
        return [("Monitor watcher", ("monitor|watch",))]
    tool_input = payload.get("tool_input") or {}
    cmd = tool_input.get("command") or ""
    found = []
    if tool_input.get("run_in_background"):
        found.append(("background run", ("background",)))
    if not cmd.strip() or bypassed(cmd):
        return found
    stripped = strip_heredocs(cmd)
    try:
        found += [r for seg in segments(tokenize(stripped))
                  if not is_pre_audit(seg) and (r := inspect(seg))]
    except ValueError:
        r = fallback_scan(stripped)
        if r:
            found.append(r)
    return found


def in_scope(request, names):
    return all(any(covers(request, (alt,)) for alt in n.split("|")) for n in names)


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    found = gated(payload)
    if not found:
        sys.exit(0)

    host = socket.gethostname().split(".")[0]
    reason = ", ".join(r for r, _ in found)
    request = "[REQUEST: Execute %s on hpc:%s? (Y/N)]" % (reason, host)
    approved = approved_request(payload.get("transcript_path"))
    missing = [r for r, names in found if approved and not in_scope(approved, names)]
    if approved == "":
        decision = "deny"
        why = ("CLAUDE.md section 1: no approved request in the last exchange. "
               "End the turn with %s and wait for Y." % request)
    elif missing:
        decision = "deny"
        why = ("CLAUDE.md section 1: the approved request does not name %s. "
               "End the turn with %s and wait for Y." % (", ".join(missing), request))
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
