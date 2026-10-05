#!/usr/bin/env python3
"""Builds VT323 CC: VT323 plus the symbols Claude Code draws, sized to the VT323 cell.

Outlines come from DejaVu Sans Mono. Box drawing and block elements map the
DejaVu cell onto the VT323 cell so that lines join across cells; every other
symbol is scaled uniformly to fit the cell and centred in it. Code points that
no monospace font on the system covers take the outline of a similar symbol.
Writes ~/.local/share/fonts/VT323-CC.ttf.
"""
import os
import sys

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.transformPen import TransformPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

FONT_DIR = os.path.expanduser("~/.local/share/fonts")
BASE = os.path.join(FONT_DIR, "VT323-Regular.ttf")
SOURCE = "/usr/share/fonts/dejavu-sans-mono-fonts/DejaVuSansMono.ttf"
OUT = os.path.join(FONT_DIR, "VT323-CC.ttf")
FAMILY = "VT323 CC"

CELL_RANGES = [range(0x2500, 0x25A0)]
SYMBOL_RANGES = [
    range(0x2190, 0x2200),
    range(0x25A0, 0x2600),
    range(0x2600, 0x2700),
    range(0x2700, 0x27C0),
    range(0x2200, 0x2300),
    range(0x2000, 0x2070),
    range(0x00A0, 0x0180),
]
SUBSTITUTES = {0x23F5: 0x25B6, 0x23F8: 0x2016, 0x23FA: 0x25CF, 0x23BF: 0x2514}


def main():
    base = TTFont(BASE)
    src = TTFont(SOURCE)
    base_cmap = base.getBestCmap()
    src_cmap = src.getBestCmap()
    src_glyphs = src.getGlyphSet()

    adv = base["hmtx"][base_cmap[ord("M")]][0]
    src_adv = src["hmtx"][src_cmap[ord("M")]][0]
    asc, desc = base["hhea"].ascent, base["hhea"].descent
    src_asc, src_desc = src["hhea"].ascent, src["hhea"].descent
    sx = adv / src_adv
    sy = (asc - desc) / (src_asc - src_desc)
    s = min(sx, sy)
    cell = (sx, 0, 0, sy, 0, desc - src_desc * sy)
    symbol = (s, 0, 0, s, (adv - src_adv * s) / 2, 0)

    wanted = {}
    for r in CELL_RANGES:
        for cp in r:
            wanted[cp] = (cp, cell)
    for r in SYMBOL_RANGES:
        for cp in r:
            wanted.setdefault(cp, (cp, symbol))
    for cp, sub in SUBSTITUTES.items():
        wanted[cp] = (sub, symbol)

    order = list(base.getGlyphOrder())
    added = 0
    for cp, (from_cp, matrix) in sorted(wanted.items()):
        if cp in base_cmap or from_cp not in src_cmap:
            continue
        pen = TTGlyphPen(None)
        rec = DecomposingRecordingPen(src_glyphs)
        src_glyphs[src_cmap[from_cp]].draw(rec)
        rec.replay(TransformPen(pen, matrix))
        glyph = pen.glyph()
        if glyph.numberOfContours:
            glyph.coordinates.toInt()
            glyph.recalcBounds(base["glyf"])
        name = "uni%04X" % cp
        order.append(name)
        base["glyf"].glyphs[name] = glyph
        base["hmtx"][name] = (adv, getattr(glyph, "xMin", 0))
        for table in base["cmap"].tables:
            if table.isUnicode():
                table.cmap[cp] = name
        added += 1
    base.setGlyphOrder(order)
    base["glyf"].glyphOrder = order

    for tag in ("hdmx", "LTSH", "VDMX"):
        if tag in base:
            del base[tag]
    for rec in base["name"].names:
        if rec.nameID in (1, 4, 16):
            rec.string = FAMILY
        elif rec.nameID == 6:
            rec.string = FAMILY.replace(" ", "-")
        elif rec.nameID == 3:
            rec.string = FAMILY.replace(" ", "-") + "-Regular"

    base.save(OUT)
    check = TTFont(OUT)
    widths = {check["hmtx"][g][0] for g in order[len(order) - added:]}
    print(f"{OUT}: {added} glyphs added; advance widths {sorted(widths)}")
    return 0 if widths == {adv} else 1


if __name__ == "__main__":
    sys.exit(main())
