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
* A Y covers only what the `[REQUEST:` line names: each script file, build or
  SLURM tool, git or gh subcommand, background run and watcher. Anything else
  needs a new request.
* Executable code goes in `scripts/`. Never run code from a scratchpad or tmp
  directory. One-line text tools (`awk`, `sed`, `grep`) are exempt.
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

Five hooks in `~/.claude/settings.json` enforce sections 1, 3, 4 and 6 and the
output style; mechanics in `~/claude-protocol-dce/hooks/README.md`.
* `exec_gate.py` denies execution unless the previous reply holds `[REQUEST:`
  answered Y. Stop hooks block a reply; the 5th block in a turn orders
  `[REQUEST: Speak freely? (Y/N)]`, hard stop after 7.
* After the 5th block, ask to speak freely instead of rewriting again.
* Focus view shows only the last message of a turn. Any follow-up
  forced by a Stop hook restates the complete answer to the user's question,
  never the correction alone.
* Pre-audit every final reply. Write it to `hooks/.draft.md`, run
  `python3 ~/.claude/hooks/pre_audit.py` (exempt from the gate), fix what it
  prints, repeat until PASS, then send that text verbatim.
This file is the source of truth. Edit here first, then the hook to match.
