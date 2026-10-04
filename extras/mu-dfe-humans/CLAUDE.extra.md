## 2. Verify what the user will see
* A figure or manuscript change is not done until the rendered artefact has
  been checked. Exit codes, page counts and "script ran" are not evidence.
* After regenerating any figure or caption, run
  `scripts/manuscript_tools/sync_manuscript_assets.sh`, then rebuild. A Stop
  hook also checks this; run the script regardless.

## 4. Manuscript edits
* One review item per turn, grouped by section. Never batch.
* Show `% CURRENT` then `% PROPOSED` then `% USER COMMENTS`, all inside fenced
  ```latex blocks. All manuscript prose and math goes inside those fences.
* One sentence per line. Past tense.
* Route new prose through a reviewer sub-agent before presenting it, checking
  tense, one-sentence-per-line, and LaTeX validity.
* Never add a caveat or interpretation without asking first.
* Trace every number to the script that writes it. Claim every number touched.
* Citations: retrieve by DOI and read the source. Never cite from memory.
* Manuscript English: correct grammar and agreement; keep formal Latinate
  vocabulary.

## 5. Analysis
* Read the existing code before writing new code. dadi and the project's own
  helpers already solve most of it.
* Do not fit models or launch bootstraps unprompted. Answer from computed
  results, and ask before any new run.
* Anything over a few minutes goes to `sbatch`, submitted before other work.
* Set explicit seeds. Use `micromamba`, and check existing environments before
  creating one.

## Project hooks
* `progress_gate.py` (`PreToolUse`, `Edit|Write|NotebookEdit`) blocks section 0.
  No file under the project root is edited until `PROGRESS.md` has been
  written in the same session. Bash writes are not covered, and it cannot
  check that the plan was approved.
* `hook_post_manuscript_edit.sh` (`PostToolUse`, `Write|Edit`) reports figures
  or captions regenerated in the analysis tree but not synced to the manuscript.
* `hook_stop_manuscript_gate.sh` (`Stop`) blocks a turn that leaves assets
  unsynced or the PDF older than its source.
