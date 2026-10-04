#!/usr/bin/env bash
# PostToolUse hook. Fires after Write/Edit and, when the edited file is the
# preprint manuscript, reports any figure or caption that the analysis tree has
# regenerated but the manuscript repo has not received.
#
# Reads the hook payload on stdin, emits hook JSON on stdout, never fails the
# tool call.
#
# Wired from ~/.claude/settings.json, hooks.PostToolUse, matcher "Write|Edit".

ROOT="$(cat "$HOME/.claude/hooks/project_root" 2>/dev/null || echo /path/to/project)"
TEX="$ROOT/manuscript/preprint/manuscript.tex"

f=$(jq -r '.tool_input.file_path // .tool_response.filePath // empty' 2>/dev/null)
[ "$f" = "$TEX" ] || exit 0

out=$(cd "$ROOT" && bash scripts/manuscript_tools/sync_manuscript_assets.sh --check 2>&1 \
      | grep -E 'CHANGED|MISSING' | head -20) || true
[ -n "$out" ] || exit 0

jq -cn --arg o "$out" '{
  hookSpecificOutput: {
    hookEventName: "PostToolUse",
    additionalContext: ("Assets the manuscript references are out of step with the analysis tree:\n"
      + $o
      + "\nRun scripts/manuscript_tools/sync_manuscript_assets.sh before rebuilding, or the PDF will compile the previous figures.")
  }
}'
