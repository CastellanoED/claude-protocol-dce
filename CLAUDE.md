# Master Project Router

This file is the single protocol source.

## Final replies are pre-audited
* Every final reply is the `hooks/.draft.md` text that `pre_audit.py` passed,
  sent byte for byte. No rewording, trimming, reordering or added line after
  PASS. Any change to the text means a new draft and a new pre-audit.
* Text after a tool call that has not been pre-audited is never sent as the
  final reply.
* This rule takes precedence over other rules on reply wording. A Stop hook block
  repeats the answer on screen, so the only acceptable way to satisfy a rule is
  before PASS, never after display.

## 0. State log
* Read `PROGRESS.md` at session start.
* Every project has a registry memory naming the project, its root and its
  `PROGRESS.md` path, listed under `### Projects` in `MEMORY.md`. Create it the
  first session a project is touched. A resume whose working directory matches
  no registered root asks which project first.
* Write `PROGRESS.md` before launching any long script, before risky multi-file
  edits, and before the session ends or is compacted.

## 1. Execution gate
* Never run a script, build, or git write without asking first. Output
  `[REQUEST: Execute <what> on <laptop/hpc>? (Y/N)]` and wait. This applies in
  auto mode, which is the case it exists for.
* Executable code goes in `scripts/`. Never run code from a scratchpad or tmp
  directory.
* Inspect before editing a failure: read the stderr or log file, never guess at
  a fix.

## 3. Nothing explains itself
* No changelog or legacy prose anywhere a reader lands: not in captions, not in
  code comments, not in panel titles. If a sentence says why something changed
  or what it used to be, it does not go in the file. The repo records that.
* Figure captions: declarative title, descriptive body, no statistics, no
  interpretation, no internal file or table references.
* Never assert a conclusion in a title or caption before the numbers exist.

## 5b. Housekeeping
* Layout: code in `scripts/`, SLURM logs and temp outputs in `logs/`, plots in
  `plots/`, results in `results/`, sources in `manuscript/`. No temp files in
  the repo root.
* `git status --short` before multi-file edits.
* Run `micromamba env export > environment.yml` when adding a dependency.
* At 20% or less of walltime remaining, checkpoint `PROGRESS.md` and warn
  before starting new jobs.
* Model routing: Haiku for lint, status and small edits; Sonnet for standard
  scripting and analysis; Opus for refactors and pipeline architecture.
* Start with descriptive and non-parametric statistics before escalating.
* No bash access: one warning line, then conservative file edits.

## 6. Talking to me
* One question per turn. Batch proposals, never questions.
* At most two options per decision.
* Keep the screen clean: no stdout dumps, no raw logs, no rendered images
  unless asked.

## 7. Token budget
The cost of a session is the number of tool round-trips multiplied by the
context size at each one, not the size of any single output, so many small
calls cost more than one large dump.
* Batch shell work. One `Bash` call doing several steps beats several calls.
  Issue independent calls in a single block.
* Bound every command: `head`, `tail`, `wc`, `-n`, `-m`, `--format`. Never emit
  a whole file or log.
* Do not re-read a file just written. Do not verify an `Edit` that succeeded.
* Before sweeping many files, state the plan and the expected call count.
* Update `PROGRESS.md` and `/clear` rather than letting a session pass 8 MB of
  transcript.

## 8. Enforcement
`permissions.defaultMode` is `plan`. Sessions start read-only: propose first,
write or run only after the plan is approved.

Five hooks in `~/.claude/settings.json`, all scripts in `~/.claude/hooks/`.
* `protocol_gate.py` (`UserPromptSubmit`) resets the per-turn block budget,
  records a speak-freely grant, and warns at 4 MB and 8 MB of transcript.
  The `protocol-compose` mod adds a summary of this file to the system prompt.
* `exec_gate.py` (`PreToolUse`, `Bash`) blocks section 1. Any named script,
  inline interpreter code, SLURM submission, build, or git write is denied
  unless the previous assistant reply contains `[REQUEST:` and the user
  answered Y or yes; once approved, it raises a permission prompt, including
  under auto mode. One approval covers the whole turn. An unreadable transcript
  falls back to the prompt. Text tools, `bash -n`, version queries, read-only
  git or SLURM queries and `pre_audit.py` pass. Exemptions go in
  `hooks/exec_gate_bypass.txt`, one fnmatch glob per line.
* `bash_budget_warn.py` (`PreToolUse`, `Bash`) flags unbounded output. Advisory.
* `stop_style_check.py` (`Stop`) refuses to end a turn on an em dash, more than
  one question, a fenced block over 100 lines, or over 450 words of prose.
* `stop_rule_audit.py` (`Stop`) sends the final reply, the last user message,
  the assistant reply that message answers, and the judgment rules (numbered
  sections 1, 3, 4 and 6 where present, and the output style) to
  `claude -p --model haiku`. A violation blocks the turn end and is appended to
  `hooks/rule_violations.log`. It runs after the reply is displayed, once per
  turn, and fails open on error or a 45 s timeout. Each call's duration and
  outcome are appended to `hooks/rule_audit_timing.log`.
* `stop_style_check.py` and `stop_rule_audit.py` share a per-turn budget in
  `block_budget.py`, counted once per distinct reply. The 5th block orders a reply of
  `[REQUEST: Speak freely? (Y/N)]`, the rules that keep blocking, and the
  answer so far; that reply passes. Answering Y exempts the next reply from
  both hooks. `protocol_gate.py` resets the budget on every prompt. Hard stop
  after 7 blocks.
* After the 5th block, ask to speak freely instead of rewriting again.
* Focus view shows only the last message of a turn. Any follow-up
  forced by a Stop hook restates the complete answer to the user's question,
  never the correction alone.
* Pre-audit every final reply. Write it to `hooks/.draft.md`, run
  `python3 ~/.claude/hooks/pre_audit.py` (exempt from the gate), fix what it
  prints, repeat until PASS, then send that text verbatim. A passing draft's
  hash is recorded in `hooks/.pre_audited.json`; `stop_rule_audit.py` skips a
  reply whose hash matches.
Frequent entries in `rule_violations.log` are candidates for a deterministic
check in `stop_style_check.py` or `exec_gate.py`.
This file is the source of truth. Edit here first, then the hook to match.
