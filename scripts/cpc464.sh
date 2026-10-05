#!/usr/bin/env bash
# Launches Claude Code with the terminal styled as the Amstrad GT64 green
# monochrome monitor: phosphor green on dark green, all 16 ANSI colours mapped
# to green brightness levels, and the GNOME Terminal profile font enlarged.
# Restores the terminal's own palette and font on exit. Arguments pass through
# to claude.

FONT='Source Code Pro 16'

osc() { printf '\033]%s\033\\' "$1"; }

profile="$(gsettings get org.gnome.Terminal.ProfilesList default 2>/dev/null | tr -d "'")"
key="/org/gnome/terminal/legacy/profiles:/:${profile}"
saved_sysfont=''
saved_font=''
if [ -n "$profile" ] && command -v dconf >/dev/null; then
  saved_sysfont="$(dconf read "$key/use-system-font")"
  saved_font="$(dconf read "$key/font")"
fi

put_back() {
  if [ -n "$2" ]; then dconf write "$key/$1" "$2"; else dconf reset "$key/$1"; fi
}

restore() {
  osc 104
  osc 110
  osc 111
  osc 112
  printf '\033[0m'
  if [ -n "$profile" ] && command -v dconf >/dev/null; then
    put_back use-system-font "$saved_sysfont"
    put_back font "$saved_font"
  fi
}
trap restore EXIT

if [ -n "$profile" ] && command -v dconf >/dev/null; then
  dconf write "$key/use-system-font" false
  dconf write "$key/font" "'$FONT'"
fi

osc '11;#001400'
osc '10;#33FF33'
osc '12;#33FF33'
greens=(
  '#001400' '#1F7F1F' '#2F9F2F' '#2FCF2F' '#145014' '#1F6F1F' '#2FBF2F' '#33DD33'
  '#1F5F1F' '#2FAF2F' '#33FF33' '#99FF99' '#1F7F1F' '#2F9F2F' '#66FF66' '#B3FFB3'
)
for i in "${!greens[@]}"; do osc "4;$i;${greens[$i]}"; done
printf '\033[2J\033[H'

printf ' Amstrad 64K Microcomputer  (v1)\n\n'
printf ' \302\2511984 Amstrad Consumer Electronics plc\n'
printf '           and Locomotive Software Ltd.\n\n'
printf ' BASIC 1.0\n\n'
printf 'Ready\n'

claude "$@"
