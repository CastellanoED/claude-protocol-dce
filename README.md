# claude-protocol-dce

A Claude Code working protocol: one instruction file, one output style, a set of
hooks that enforce it, and a mod that adds a summary of it to the system prompt.

## Contents

| Path | Role |
|---|---|
| `CLAUDE.md` | The protocol. Installed as `~/.claude/CLAUDE.md`, so it loads in every project. |
| `output-styles/amsdos-protocol.md` | Terse reply register and the three-part task report. |
| `hooks/` | Hook scripts, installed in `~/.claude/hooks/`. |
| `mods/protocol-compose/` | Adds a summary of `CLAUDE.md` to the system prompt. |
| `settings.hooks.json` | Hook registrations and `permissions.defaultMode: plan`, merged into `~/.claude/settings.json`. |
| `extras/mu-dfe-humans/` | Rules and hooks for one research project (manuscript sync, analysis, PROGRESS.md gate). Optional. |
| `extras/biostat-ca/` | Rules for the Catalan Biostatistics UAB lessons (language, session structure, build, exam questions). Optional; install with `./install.sh --extras biostat-ca`. |
| `install.sh` | Copies files without overwriting and merges the hook registrations. |

## Hooks

| Hook | Event | Effect |
|---|---|---|
| `protocol_gate.py` | UserPromptSubmit | Resets the per-turn block budget, records a speak-freely grant, warns at 4 MB and 8 MB of transcript. |
| `exec_gate.py` | PreToolUse Bash | Turns scripts, builds, SLURM submissions and git writes into a permission prompt. Exemptions in `hooks/exec_gate_bypass.txt`. |
| `bash_budget_warn.py` | PreToolUse Bash | Warns on commands with unbounded output. |
| `stop_style_check.py` | Stop | Blocks a reply with an em dash, more than one question, a fenced block over 100 lines, over 450 words of prose, no final `Ready` line, a malformed three-part report, a verbatim repeat of the previous reply, or a progress-narration first line. |
| `stop_rule_audit.py` | Stop | Sends the reply and the judgment rules to Claude Haiku; blocks on a violation and logs it with a category tag. |
| `pre_audit.py` | run by the model | Checks a draft reply before it is sent; a passing hash makes `stop_rule_audit.py` skip it. |

Run the hook tests with `python3 ~/.claude/hooks/tests/run_all.py`.

## Requirements

* Claude Code, with the `claude` CLI on `PATH` (`stop_rule_audit.py` and `pre_audit.py` call `claude -p --model haiku`; each call is billed to the user's account).
* `python3`.

## Install

```bash
git clone <repo-url> ~/claude-protocol-dce
cd ~/claude-protocol-dce
./install.sh            # core protocol
./install.sh --extras   # core plus extras/mu-dfe-humans
```

`install.sh` never overwrites an existing file and backs up `settings.json` to
`settings.json.bak` before merging. Then select the output style with `/config`.

With `--extras`, `CLAUDE.extra.md` is installed as
`~/.claude/rules/mu-dfe-humans.md`, which Claude Code loads in every session.
Write the project's absolute path to `~/.claude/hooks/project_root`; the three
project hooks read it.

## Keeping a machine in sync with the repo

Instead of `install.sh`, symlink each file in `~/.claude/` to its counterpart in
the clone. Edits made in `~/.claude/` then land in the repo, ready to commit.
Hook state files, `settings.json` and `hooks/project_root` stay local.

## Uninstall

Remove the hook entries from `~/.claude/settings.json` (or restore
`settings.json.bak`), then delete the installed files.
