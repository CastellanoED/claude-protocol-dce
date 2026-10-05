#!/usr/bin/env bash
# Launches Claude Code with the terminal styled as the Amstrad GT64 green
# monochrome monitor: phosphor green on dark green, the CPC 464 Mode 1 screen
# font (CPC464 pixel font by Damian Vila, OFL, fetched into ~/.local/share/fonts
# on first use), and all 16 ANSI colours mapped to green levels with at least
# 4.5:1 contrast against the background. Bold renders at the bright level and
# selected text is reverse video. Restores the terminal's own palette, font and
# bold setting on exit. Arguments pass through to claude.

SIZE=18
FONT_URL='https://codeberg.org/Dmian/font-cpc464/raw/branch/main/fonts/static/CPC464-Mode1.ttf'
FONT_DIR="$HOME/.local/share/fonts"
FONT_FILE="$FONT_DIR/CPC464-Mode1.ttf"
BG='#000A00'
FG='#33FF33'

osc() { printf '\033]%s\033\\' "$1"; }

if [ ! -s "$FONT_FILE" ]; then
  mkdir -p "$FONT_DIR"
  if curl -fsSL --max-time 20 "$FONT_URL" -o "$FONT_FILE.part"; then
    mv "$FONT_FILE.part" "$FONT_FILE"
    fc-cache -f "$FONT_DIR" >/dev/null 2>&1
  else
    rm -f "$FONT_FILE.part"
  fi
fi
family=''
[ -s "$FONT_FILE" ] && family="$(fc-scan --format '%{family[0]}' "$FONT_FILE" 2>/dev/null)"
if [ -n "$family" ]; then
  FONT="$family $SIZE"
else
  FONT="Source Code Pro $SIZE"
  echo "cpc464: CPC font unavailable, using $FONT" >&2
fi

profile="$(gsettings get org.gnome.Terminal.ProfilesList default 2>/dev/null | tr -d "'")"
key="/org/gnome/terminal/legacy/profiles:/:${profile}"
saved_sysfont=''
saved_font=''
saved_bold=''
if [ -n "$profile" ] && command -v dconf >/dev/null; then
  saved_sysfont="$(dconf read "$key/use-system-font")"
  saved_font="$(dconf read "$key/font")"
  saved_bold="$(dconf read "$key/bold-is-bright")"
fi

put_back() {
  if [ -n "$2" ]; then dconf write "$key/$1" "$2"; else dconf reset "$key/$1"; fi
}

restore() {
  osc 104
  osc 110
  osc 111
  osc 112
  osc 117
  osc 119
  printf '\033[0m'
  if [ -n "$profile" ] && command -v dconf >/dev/null; then
    put_back use-system-font "$saved_sysfont"
    put_back font "$saved_font"
    put_back bold-is-bright "$saved_bold"
  fi
}
trap restore EXIT

if [ -n "$profile" ] && command -v dconf >/dev/null; then
  dconf write "$key/use-system-font" false
  dconf write "$key/font" "'$FONT'"
  dconf write "$key/bold-is-bright" true
fi

osc "11;$BG"
osc "10;$FG"
osc "12;$FG"
osc "17;$FG"
osc "19;$BG"
greens=(
  "$BG"     '#2FAF2F' '#2FCF2F' '#33DD33' '#2A9A2A' '#2FBF2F' '#2FCF2F' "$FG"
  '#2A8A2A' '#33DD33' "$FG"     '#99FF99' '#2FBF2F' '#66FF66' '#80FF80' '#B3FFB3'
)
for i in "${!greens[@]}"; do osc "4;$i;${greens[$i]}"; done
printf '\033[2J\033[H'

printf ' Amstrad 64K Microcomputer  (v1)\n\n'
printf ' \302\2511984 Amstrad Consumer Electronics plc\n'
printf '           and Locomotive Software Ltd.\n\n'
printf ' BASIC 1.0\n\n'
printf 'Ready\n'

claude "$@"
