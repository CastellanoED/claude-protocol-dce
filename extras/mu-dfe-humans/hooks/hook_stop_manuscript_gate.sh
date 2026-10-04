#!/usr/bin/env bash
# Stop hook. Refuses to end a turn that leaves the manuscript in a state the
# reader would not see: assets regenerated but not synced, or a PDF older than
# the source it was built from.
#
# Blocks only on those two conditions. An uncommitted but synced and rebuilt
# manuscript is a legitimate state and passes. So does a turn whose last
# assistant message ends on a pending "[REQUEST: Execute ...]": the sync and
# rebuild are waiting on the user's Y under CLAUDE.md section 1.
#
# Blocks at most once per distinct problem state per session: a turn already
# ended under this hook (stop_hook_active), or a state identical to the one
# last blocked, passes, so a declined sync does not re-trigger every turn.
#
# Emits hook JSON on stdout. Wired from ~/.claude/settings.json, hooks.Stop.

ROOT="$(cat "$HOME/.claude/hooks/project_root" 2>/dev/null || echo /path/to/project)"
PRE="$ROOT/manuscript/preprint"
STATE_DIR="$HOME/.claude/hooks/state"

input=$(cat)
[ "$(jq -r '.stop_hook_active // false' <<<"$input" 2>/dev/null)" = "true" ] && exit 0
sid=$(jq -r '.session_id // "nosession"' <<<"$input" 2>/dev/null)

last=$(jq -r '.last_assistant_message // empty' <<<"$input" 2>/dev/null)
if [ -z "$last" ]; then
  tp=$(jq -r '.transcript_path // empty' <<<"$input" 2>/dev/null)
  [ -f "$tp" ] && last=$(tail -n 200 "$tp" | jq -rs '
    [.[] | select(.type == "assistant") | .message.content[]?
         | select(.type == "text") | .text] | last // empty' 2>/dev/null)
fi
printf '%s' "$last" | grep -q '\[REQUEST: Execute' && exit 0

problems=""

stale=$(cd "$ROOT" && bash scripts/manuscript_tools/sync_manuscript_assets.sh --check 2>&1 \
        | grep -E 'CHANGED|MISSING' | head -20) || true
[ -n "$stale" ] && problems="assets not synced:
$stale"

if [ "$PRE/manuscript.tex" -nt "$PRE/manuscript.pdf" ]; then
  [ -n "$problems" ] && problems="$problems
"
  problems="${problems}manuscript.pdf is older than manuscript.tex, so the PDF does not show the current text"
fi

[ -n "$problems" ] || exit 0

mkdir -p "$STATE_DIR"
state_file="$STATE_DIR/manuscript_gate_$sid"
hash=$( { printf '%s' "$problems"; stat -c %Y "$PRE/manuscript.tex" 2>/dev/null; } | sha1sum | cut -d' ' -f1)
[ -f "$state_file" ] && [ "$(cat "$state_file")" = "$hash" ] && exit 0
printf '%s' "$hash" > "$state_file"

jq -cn --arg p "$problems" '{
  decision: "block",
  reason: ($p
    + "\n\nBefore ending: run sync_manuscript_assets.sh, rebuild with pdflatex, verify the rendered page rather than the exit code, and route new manuscript prose through the CLAUDE_PAPER.md section 4 reviewer pass.")
}'
