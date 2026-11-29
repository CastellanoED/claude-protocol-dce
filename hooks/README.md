# Protocol hooks

Five hooks in `~/.claude/settings.json`; `install.sh` copies these scripts to
`~/.claude/hooks/`. `CLAUDE.md` section 8 holds the rules; this file holds the
mechanics.

* `protocol_gate.py` (`UserPromptSubmit`) resets the per-turn block budget,
  records a speak-freely grant, and warns at 4 MB and 8 MB of transcript.
  The `protocol-compose` mod adds a summary of `CLAUDE.md` to the system prompt.
* `exec_gate.py` (`PreToolUse`, `Bash` and `Monitor`) blocks section 1. Any
  named script, inline interpreter code, SLURM submission, build, git write,
  gh write (`repo create`, `auth setup-git`, `pr merge`, `api -X POST`, ...),
  background Bash run, or `Monitor` call is denied unless the previous
  assistant reply contains `[REQUEST:`, the user answered Y or yes, and the
  `[REQUEST:` line names it: the script file name, the build or SLURM tool, the
  git subcommand, the gh group and subcommand, `background`, or `monitor` /
  `watch`. Once approved, it raises a permission prompt, including under auto
  mode. The approval lasts the whole turn, for the named items only. An
  unreadable transcript falls back to the prompt. Text tools, `bash -n`,
  version queries, read-only git, gh or SLURM queries and `pre_audit.py` pass.
  Exemptions go in `hooks/exec_gate_bypass.txt`, one fnmatch glob per line.
* `bash_budget_warn.py` (`PreToolUse`, `Bash`) flags unbounded output. Advisory.
* `stop_style_check.py` (`Stop`) refuses to end a turn on an em dash, more than
  one question, a fenced block over 100 lines, over 450 words of prose, a
  missing final `Ready` line, a malformed three-part report, a verbatim
  repeat of the previous reply, or a first line that narrates progress
  ("Now the", "Let me"). Em dashes count inside fences too; questions count
  per `?` outside inline code, `[REQUEST:` lines excluded. A three-part report
  is malformed when a field is missing, Action Taken has more than one
  sentence, the Status Code is unknown, it answers a user message ending in
  `?`, anything follows the Output Block other than one question or
  `[REQUEST:` line and `Ready`, the Output Block holds a
  fenced block over 25 lines (` ```diff ` excepted), or PENDING_INPUT asks for
  nothing. Two candidate checks append to `hooks/style_candidates.log` without
  blocking: NOREPORT (a first line reporting finished work, such as "I wrote",
  with no three-part form) and LANGUAGE (a Spanish user message answered with
  no Spanish). Both Stop hooks judge only a reply written after the
  last user message and the last tool call, polling the transcript up to 3 s
  for it.
* `stop_rule_audit.py` (`Stop`) sends the final reply, the last user message,
  the assistant reply that message answers, and the judgment rules (numbered
  sections 1, 3, 4 and 6 where present, and the output style) to
  `claude -p --model haiku`. A violation blocks the turn end and is appended to
  `hooks/rule_violations.log` as date, session, category tag (READY, REPORT,
  REPEAT, ADVICE, FILLER, METAPHOR, UNANSWERED, EXEC, OTHER) and text. It runs
  after the reply is displayed, once per turn, and fails open on error or a
  45 s timeout. Each call's duration and outcome are appended to
  `hooks/rule_audit_timing.log`; `no_reply` marks a turn whose reply did not
  reach the transcript in time.
* `stop_style_check.py` and `stop_rule_audit.py` share a per-turn budget in
  `block_budget.py`, counted once per distinct reply. The 5th block orders a reply of
  `[REQUEST: Speak freely? (Y/N)]`, the rules that keep blocking, and the
  answer so far; that reply passes. Answering Y exempts the next reply from
  both hooks. `protocol_gate.py` resets the budget on every prompt. Hard stop
  after 7 blocks.
* `pre_audit.py` checks `hooks/.draft.md`. A passing draft's hash is recorded
  in `hooks/.pre_audited.json`; `stop_rule_audit.py` skips a reply whose hash
  matches.

Frequent entries in `rule_violations.log` are candidates for a deterministic
check in `stop_style_check.py` or `exec_gate.py`.
