#!/usr/bin/env bash
# Installs the protocol into ~/.claude without overwriting existing files.
# Usage: ./install.sh            core protocol only
#        ./install.sh --extras   core plus the mu-DFE-humans project rules and hooks
#        ./install.sh --extras <name>   core plus extras/<name>
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DST="$HOME/.claude"
EXTRAS=0
EXTRA_NAME="mu-dfe-humans"
if [[ "${1:-}" == "--extras" ]]; then
  EXTRAS=1
  EXTRA_NAME="${2:-$EXTRA_NAME}"
  [[ -d "$SRC/extras/$EXTRA_NAME" ]] || { echo "no such extra: $EXTRA_NAME" >&2; exit 1; }
fi

mkdir -p "$DST/hooks/tests" "$DST/output-styles" "$DST/mods"

copy() {
  if [[ -e "$2" ]]; then
    echo "skip (exists): $2"
  else
    cp -r "$1" "$2"
    echo "installed: $2"
  fi
}

copy "$SRC/CLAUDE.md" "$DST/CLAUDE.md"
copy "$SRC/output-styles/amsdos-protocol.md" "$DST/output-styles/amsdos-protocol.md"
for f in "$SRC"/hooks/*.py "$SRC"/hooks/exec_gate_bypass.txt; do
  copy "$f" "$DST/hooks/$(basename "$f")"
done
for f in "$SRC"/hooks/tests/*.py; do
  copy "$f" "$DST/hooks/tests/$(basename "$f")"
done
copy "$SRC/mods/protocol-compose" "$DST/mods/protocol-compose"

FRAGMENTS=("$SRC/settings.hooks.json")
if (( EXTRAS )); then
  X="$SRC/extras/$EXTRA_NAME"
  if [[ -d "$X/hooks" ]]; then
    for f in "$X"/hooks/*; do
      copy "$f" "$DST/hooks/$(basename "$f")"
    done
  fi
  mkdir -p "$DST/rules"
  copy "$X/CLAUDE.extra.md" "$DST/rules/$EXTRA_NAME.md"
  if [[ -f "$X/settings.hooks.json" ]]; then
    FRAGMENTS+=("$X/settings.hooks.json")
    echo "Write the project's absolute path to $DST/hooks/project_root."
  fi
fi

# Merge hook fragments into settings.json, keeping every existing key.
python3 - "$DST/settings.json" "${FRAGMENTS[@]}" <<'PY'
import json, os, shutil, sys
target, fragments = sys.argv[1], sys.argv[2:]
settings = {}
if os.path.exists(target):
    shutil.copy(target, target + ".bak")
    with open(target) as fh:
        settings = json.load(fh)
for path in fragments:
    with open(path) as fh:
        frag = json.load(fh)
    for event, groups in frag.get("hooks", {}).items():
        existing = settings.setdefault("hooks", {}).setdefault(event, [])
        known = {h.get("command") for g in existing for h in g.get("hooks", [])}
        for group in groups:
            new = [h for h in group["hooks"] if h["command"] not in known]
            if new:
                existing.append(dict(group, hooks=new))
    for key, value in frag.get("permissions", {}).items():
        settings.setdefault("permissions", {}).setdefault(key, value)
with open(target, "w") as fh:
    json.dump(settings, fh, indent=2)
print("merged hooks into", target)
PY

echo "Select the output style with /config (Output style: amsdos-protocol)."
