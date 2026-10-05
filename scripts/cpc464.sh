#!/usr/bin/env bash
# Launches Claude Code with the terminal styled as the Amstrad GT64 green
# monochrome monitor: phosphor green on dark green, the VT323 font (a pixel copy
# of the DEC VT320 terminal font by Peter Hull, OFL, fetched into
# ~/.local/share/fonts on first use), an 80x24 character screen, and all 16 ANSI
# colours mapped to green levels with at least 4.5:1 contrast against the
# background. Bold renders at the bright level and selected text is reverse
# video. The boot banner stays up until a key is pressed. Restores the
# terminal's own palette, font, bold setting and size on exit. Arguments pass
# through to claude.
#
# VT323 draws on a grid of 40 font units per pixel, 25 pixels per em and 32 per
# line. When scripts/vt323_patch.py has written VT323-CC.ttf (VT323 plus the
# symbols Claude Code draws, sized to the cell), that font is used. The em is set to a whole number of screen pixels per font pixel: the
# largest that fits 24 lines in 90% of the display height, at least 1.

COLS=80
ROWS=24
EM_PIXELS=25
LINE_PIXELS=32
FONT_URL='https://raw.githubusercontent.com/google/fonts/main/ofl/vt323/VT323-Regular.ttf'
FONT_DIR="$HOME/.local/share/fonts"
FONT_FILE="$FONT_DIR/VT323-Regular.ttf"
BG='#000A00'
FG='#33FF33'

osc() { printf '\033]%s\033\\' "$1"; }

screen_h="$(xdpyinfo 2>/dev/null | awk '/dimensions:/ {split($2, d, "x"); print d[2]; exit}')"
[ -n "$screen_h" ] || screen_h=1080
scale=$(( screen_h * 9 / 10 / (LINE_PIXELS * ROWS) ))
[ "$scale" -ge 1 ] || scale=1
dpi="$(xrdb -query 2>/dev/null | awk '/^Xft.dpi:/ {print $2; exit}')"
[ -n "$dpi" ] || dpi=96
tsf="$(gsettings get org.gnome.desktop.interface text-scaling-factor 2>/dev/null)"
[ -n "$tsf" ] || tsf=1
SIZE="$(awk -v p=$(( EM_PIXELS * scale )) -v d="$dpi" -v t="$tsf" 'BEGIN { printf "%.2f", p * 72 / d / t }')"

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
[ -s "$FONT_DIR/VT323-CC.ttf" ] && FONT_FILE="$FONT_DIR/VT323-CC.ttf"
[ -s "$FONT_FILE" ] && family="$(fc-scan --format '%{family[0]}' "$FONT_FILE" 2>/dev/null)"
if [ -n "$family" ]; then
  FONT="$family $SIZE"
else
  FONT="Source Code Pro $SIZE"
  echo "cpc464: VT323 unavailable, using $FONT" >&2
fi
read -r saved_rows saved_cols < <(stty size </dev/tty 2>/dev/null)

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
  [ -n "$saved_rows" ] && printf '\033[8;%s;%st' "$saved_rows" "$saved_cols"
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
printf '\033[8;%s;%st' "$ROWS" "$COLS"
printf '\033[2J\033[H'

printf ' Amstrad 64K Microcomputer  (v1)\n\n'
printf ' \302\2511984 Amstrad Consumer Electronics plc\n'
printf '           and Locomotive Software Ltd.\n\n'
printf ' BASIC 1.0\n\n'
printf 'Ready\n'
read -r -s -n 1 </dev/tty

claude "$@"
