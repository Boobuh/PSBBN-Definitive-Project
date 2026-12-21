#!/usr/bin/env python3
"""Render the Ukrainian console images and textures from the v5.1 translation-pack templates.

PSBBN has 32 language-specific pictures (guide screenshots, mailer and keyboard
help textures, about.png); about.png keeps its English trademark notices, as the
Russian pack does. For each of the other 31 this script:

  1. starts from the official English picture (so every non-text pixel, including
     the circle/cross button variants, stays exactly as CosmicScale exported it),
  2. erases each English text layer: the template background for guide images,
     the bar's own colour for textures,
  3. draws the Ukrainian text with the template layer's font, size, colour, letter
     spacing and alignment. Labels English centred by hand in a table cell are
     centred again. Text shrinks (to 75% at most) only where a border, a leader
     line or another label is in the way, and legends are re-wrapped,
  4. writes a 256-colour PNG, or a .tm2 with the English texture's headers and CLUT.

Text comes from ukrainian-image-text.json (English -> Ukrainian). A missing
translation, or text that still does not fit, is an error.

Usage:
  render-ukrainian-images.py                 # write into translations/PSBBN_Ukrainian/opt0/bn
  render-ukrainian-images.py --list          # print every English string, its room, centred or not
  render-ukrainian-images.py --preview DIR   # also write side-by-side English|Ukrainian previews
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image

HELPER = Path(__file__).resolve().parent
sys.path.insert(0, str(HELPER))
import tim2  # noqa: E402
import xcf_render as X  # noqa: E402

ROOT = HELPER.parents[1]
WS = ROOT / "translations"
TEMPLATES = WS / "image-templates"
ENG = WS / "PSBBN-Definitive-Project-Language-Packs" / "eng"
OUT = WS / "PSBBN_Ukrainian" / "opt0" / "bn"
TEXT = HELPER / "ukrainian-image-text.json"

G = "script/guide/images/"
M = "script/mailer/texture/"
K = "data/skb/tex/help/"

# output path -> (template, options)
#   bg:      "template" = repaint text boxes from the template; "row" = extend the
#            background from the left of each box (flat bars and transparent textures)
#   layers:  only these template text layers (by English text) are used
#   swap:    English text substitutions for this variant before translating
#   over:    glyph layers pasted back from English on top of the new text
#   wrap:    re-wrap multi-line legends to the English width at full size
#   clear:   template image layers whose area is made transparent instead of erasing rows
#   justify: alignment instead of the template's (to line up with the other titles)
#   color, stroke: text colour and 1 px outline colour instead of the template's
#   font:    font instead of the template's (to match the English picture)
#   solid:   (fill, edge) colours for textures without partial transparency
#   text:    translations for this picture only (where a shared English string reads
#            differently); "English@x,y" picks one layer by its position
JOBS: dict[str, tuple[str, dict]] = {
    G + "SW_KBD_A.png": ("Images/SW_KBD_A.xcf", {}),
    G + "SW_KBD_B_circle.png": ("Images/SW_KBD_B.xcf", {}),
    G + "SW_KBD_B_cross.png": ("Images/SW_KBD_B.xcf", {}),
    G + "USB_KBD.png": ("Images/USB_KBD.xcf", {}),
    G + "anakon2_circle.png": ("Images/anakon2.xcf", {"swap": {"    button:\n Back": "    button:\n Enter",
                                                                "    button:\n Enter": "    button:\n Back"}}),
    G + "anakon2_cross.png": ("Images/anakon2.xcf", {}),
    G + "fotoacon.png": ("Images/fotoacon.xcf", {}),
    G + "fotomenu.png": ("Images/fotomenu.xcf", {}),
    G + "icon.png": ("Images/icon.xcf", {}),
    G + "info_d.png": ("Images/info_d.xcf", {}),
    G + "keybind.png": ("Images/keybind.xcf", {"text": {"Clause break": "Звузити", "contraction": "фразу"}}),
    G + "mailicon.png": ("Images/mailicon.xcf", {}),
    G + "movieacon.png": ("Images/movieacon.xcf", {"over": ["START"], "text": {"START button": "START кнопка"}}),
    G + "moviemenu.png": ("Images/moviemenu.xcf", {}),
    G + "musicacon.png": ("Images/musicacon.xcf", {}),
    G + "musicmenu.png": ("Images/musicmenu.xcf", {}),
    G + "partitionA.png": ("Images/partitionA.xcf", {"wrap": True}),
    G + "partitionB.png": ("Images/partitionB.xcf", {"text": {"Free@186,167": "Вільно", "Free@200,138": "Вільно"}}),
    G + "router_SW_KBD.png": ("Images/router_SW_KBD.xcf", {}),
    G + "router_controller_circle.png": ("Images/router_controller.xcf", {}),
    G + "router_controller_cross.png": ("Images/router_controller.xcf", {}),
    "script/feegaguide/images/feegaicon.png": ("Images/feegaicon.xcf", {}),
    # about.png keeps its English trademark notices, as the Russian pack does.
    M + "box_draft.tm2": ("Textures/mail_textures_1.xcf", {"bg": "row"}),
    M + "box_jyushin.tm2": ("Textures/mail_textures_1.xcf", {"bg": "row"}),
    M + "box_misousin.tm2": ("Textures/mail_textures_1.xcf", {"bg": "row"}),
    M + "box_sousin.tm2": ("Textures/mail_textures_1.xcf", {"bg": "row"}),
    M + "From_Back_atesaki.tm2": ("Textures/mail_textures_2.xcf", {"bg": "row", "layers": ["To"]}),
    M + "From_Back_sousin.tm2": ("Textures/mail_textures_2.xcf", {"bg": "row", "layers": ["From"]}),
    M + "Title_Back.tm2": ("Textures/mail_textures_3.xcf", {"bg": "row"}),
    K + "skbHItem.tm2": ("Textures/skbHItem.xcf", {"bg": "row", "swap": {"Alapműveletek": "Basic Operations"},
                                                   "clear": ["English"], "justify": "left", "color": (170, 130, 11),
                                                   "stroke": (63, 48, 6)}),
    K + "skbHJp.tm2": ("Textures/skbHJp.xcf", {"bg": "row",
                                               "solid": ((102, 102, 102), (69, 69, 69))}),
}

MARGIN = 2       # px kept free before a border or another label
OBSTACLE = 60    # colour distance that counts as "not background"
CENTRED = 5      # an English label whose cell gaps differ by at most this is centred in it


def load_english(rel: str) -> Image.Image:
    p = ENG / rel
    return tim2.decode(p.read_bytes()) if p.suffix == ".tm2" else Image.open(p).convert("RGBA")


def dist(a, b) -> int:
    return max(abs(a[i] - b[i]) for i in range(4))


def box(t: X.TextLayer, pad: int = 1) -> tuple[int, int, int, int]:
    return (t.x - pad, t.y - pad, t.x + t.width + pad, t.y + t.height + pad)


def bg_colour(img: Image.Image, t: X.TextLayer) -> tuple:
    """Most common colour just outside the box (left, then above) = what the text sits on."""
    x0, y0, x1, y1 = box(t, 2)
    samples = []
    for y in range(max(0, y0), min(img.height, y1)):
        for x in (x0, x0 - 1):
            if 0 <= x < img.width:
                samples.append(img.getpixel((x, y)))
    if not samples:
        return (0, 0, 0, 0)
    return max(set(samples), key=samples.count)


def _scan(img: Image.Image, rows: range, x0: int, x1: int, bgc: tuple) -> tuple[int, int]:
    """First non-background column left of x0 and right of x1 on these rows
    (between them the English text already sat, glyph pictures included)."""
    left, right = 0, img.width
    for y in rows:
        for x in range(max(0, x1), img.width):
            if dist(img.getpixel((x, y)), bgc) > OBSTACLE:
                right = min(right, x)
                break
        for x in range(min(img.width, x0) - 1, -1, -1):
            if dist(img.getpixel((x, y)), bgc) > OBSTACLE:
                left = max(left, x + 1)
                break
    return left, right


def _ink_spans(t: X.TextLayer) -> list[tuple[float, float, float, float]]:
    """(x0, y0, x1, y1) of the English ink of each line of layer t, from capital
    top to baseline (text boxes are taller and often wider than what is drawn)."""
    from PIL import ImageFont

    font = ImageFont.truetype(X.font_path(t.font), round(t.size_px))
    lh = X.line_height(t)
    ascent, _ = font.getmetrics()
    cap = font.getbbox("H", anchor="ls")[1]          # negative: capital height above baseline
    spans = []
    for i, ln in enumerate(t.text.split("\n")):
        lead = X._line_width(font, ln[:len(ln) - len(ln.lstrip(" "))], t.letter_spacing)
        w = X._line_width(font, ln.strip(), t.letter_spacing)
        if t.justify == "right":
            x0 = t.x + t.width - w
        elif t.justify == "center":
            x0 = t.x + (t.width - w) / 2
        else:
            x0 = t.x + lead
        base = t.y + i * lh + ascent
        spans.append((x0, base + cap, x0 + w, base))
    return spans


def limits(clean: Image.Image, t: X.TextLayer, others: list):
    """Room for the text, line by line, before a border, a glyph or another label.

    Returns (bands, center_in, widest, filled): bands(i) -> (left, right) for line i
    of the translation, scanned on the rows of English line i from where its ink
    starts; center_in = the cell span when the English label sits centred in a
    table cell; filled = it fills the cell, so its alignment is only a guess.
    """
    spans = _ink_spans(t)
    lh = X.line_height(t)
    other_ink = [(o, s) for o in others if o is not t for s in _ink_spans(o) if s[2] > s[0]]
    cache: dict[int, tuple[int, int]] = {}

    def band(i: int) -> tuple[int, int]:
        if i in cache:
            return cache[i]
        if i < len(spans):
            x0, y0, x1, y1 = spans[i]
        else:                                        # an extra Ukrainian line below the English ones
            x0, y0, _, y1 = spans[-1]
            y0, y1 = y0 + (i - len(spans) + 1) * lh, y1 + (i - len(spans) + 1) * lh
            if t.justify == "left":
                x0 = t.x
        rows = range(max(0, int(y0)), min(clean.height, int(y1) + 1))
        cols = range(max(0, int(x0)), min(clean.width, int(spans[min(i, len(spans) - 1)][2]) + 1))
        # What the text sits on: the commonest colour under the English line (clean has no text).
        under = [clean.getpixel((x, y)) for y in rows for x in cols]
        bgc = max(set(under), key=under.count) if under else bg_colour(clean, t)
        ex0, _, ex1, _ = spans[min(i, len(spans) - 1)]
        left, right = _scan(clean, rows, int(min(x0, ex0)), int(ex1 + 0.999), bgc) if len(rows) else (0, clean.width)
        for o, (ox0, oy0, ox1, oy1) in other_ink:
            if oy0 >= y1 or oy1 <= y0:
                continue
            if ox0 >= x0:
                right = min(right, int(ox0))
            elif ox1 <= x0:
                left = max(left, int(ox1) + 1)
        # Never stricter than where the English line itself already sat.
        cache[i] = (min(left + MARGIN, int(ex0)), max(right - MARGIN, int(ex1 + 0.999)))
        return cache[i]

    # Left-justified English labels in table cells were centred by hand (often with
    # leading spaces on later lines): centre the translation in the cell as well.
    center_in = None
    if t.justify == "left" and not t.text.startswith(" "):
        cells = [band(i) for i in range(len(spans))]
        gaps = [(a - l, r - b) for (a, _, b, _), (l, r) in zip(spans, cells)]
        tol = CENTRED if len(spans) == 1 else CENTRED + 3     # hand-centred with spaces
        if len(set(cells)) == 1 and all(gl >= 0 and gr >= 0 and abs(gl - gr) <= tol for gl, gr in gaps):
            center_in = cells[0]
    widest = max(band(i)[1] - band(i)[0] for i in range(len(spans)))
    # A label that fills its cell looks centred whatever its alignment.
    filled = center_in is not None and max(max(g) for g in gaps) <= 2 * CENTRED
    return band, center_in, widest, filled


def wrap_items(t: X.TextLayer, text: str, width: float) -> str:
    """Re-wrap a legend ("1: ...", "A: ..." items, continuation lines indented as in
    English) to `width` px at the layer's own font size."""
    from PIL import ImageFont

    font = ImageFont.truetype(X.font_path(t.font), round(t.size_px))
    indent = next((ln[:len(ln) - len(ln.lstrip(" "))] for ln in t.text.split("\n") if ln.startswith(" ")), "    ")
    items: list[str] = []
    for ln in text.split("\n"):
        if ln.startswith(" ") and items:
            items[-1] += " " + ln.strip()
        else:
            items.append(ln.strip())
    out = []
    for item in items:
        line = ""
        for word in item.split(" "):
            cand = f"{line} {word}" if line else word
            if line and X._line_width(font, cand, t.letter_spacing) > width:
                out.append(line)
                line = indent + word
            else:
                line = cand
        out.append(line)
    return "\n".join(out)


def erase_row(img: Image.Image, t: X.TextLayer) -> None:
    """Erase the English text on a flat bar or a transparent texture.

    The English glyphs need not sit where the template box is (From_Back_sousin's
    "From" starts 6 px further left), so on the box's rows every run of
    non-background pixels touching the box (gaps under 6 px, as between letters)
    is painted with that row's commonest colour."""
    x0, y0, x1, y1 = box(t, 2)
    y0, y1 = max(0, y0), min(img.height, y1)
    x0, x1 = max(0, x0), min(img.width, x1)
    rows = range(y0, y1)
    bg = {}
    for y in rows:
        row = [img.getpixel((x, y)) for x in range(img.width)]
        bg[y] = max(set(row), key=row.count)

    def ink(x: int) -> bool:
        return any(dist(img.getpixel((x, y)), bg[y]) > OBSTACLE // 2 for y in rows)

    def grow(x: int, step: int) -> int:
        gap = 0
        while 0 <= x + step < img.width and gap < 6:
            x += step
            gap = 0 if ink(x) else gap + 1
        return x - step * gap

    lo, hi = grow(x0, -1), grow(x1 - 1, 1)
    for y in rows:
        for x in range(lo, hi + 1):
            img.putpixel((x, y), bg[y])


def render(rel: str, template: str, opts: dict, tr: dict, report: list, listing: bool = False):
    x = X.read(TEMPLATES / template)
    eng = load_english(rel)
    if eng.size != (x.width, x.height):
        raise SystemExit(f"{rel}: English is {eng.size}, template {template} is {(x.width, x.height)}")
    swap = opts.get("swap", {})
    texts = [t for t in x.texts if (t.visible or opts.get("layers")) and t.text.strip()]
    if opts.get("layers"):
        texts = [t for t in x.texts if t.text in opts["layers"]]
    out = eng.copy()
    if opts.get("bg", "template") == "template":
        clean = X.composite(x, skip=lambda layer: layer[7])
        glyphs = [(ox, oy, img.width, img.height) for _, _, img, ox, oy, _, vis, is_text in x.layers
                  if vis and not is_text and img.size != (x.width, x.height)]
        for t in texts:
            region = tuple(max(0, v) for v in box(t, 1))
            out.paste(clean.crop(region), region[:2])
        # Glyph images that sit inside text boxes (e.g. "    button:") come back from English.
        for gx, gy, gw, gh in glyphs:
            for t in texts:
                bx0, by0, bx1, by1 = box(t, 1)
                if gx < bx1 and gx + gw > bx0 and gy < by1 and gy + gh > by0:
                    region = (max(gx, bx0), max(gy, by0), min(gx + gw, bx1), min(gy + gh, by1))
                    out.paste(eng.crop(region), region[:2])
        measure = clean
    else:
        for t in texts if not opts.get("clear") else []:
            erase_row(out, t)
        for name in opts.get("clear", []):
            for _, lname, img, ox, oy, _, _, _ in x.layers:
                if lname == name:
                    out.paste((0, 0, 0, 0), (ox - 1, oy - 1, ox + img.width + 1, oy + img.height + 1))
        measure = out.copy()
    for t in texts:
        t.justify = opts.get("justify", t.justify)
        t.font = opts.get("font", t.font)
    lims = {id(t): limits(measure, t, texts) for t in texts}
    for t in texts:
        en = swap.get(t.text, t.text)
        bands, center_in, widest, filled = lims[id(t)]
        if filled:
            # Follow the column: centre only if no label in the same cell span is left-aligned.
            col = [lims[id(o)] for o in texts if o is not t and abs(o.x - t.x) < 40
                   and t.justify == "left" and not lims[id(o)][3]]
            if any(c[1] is None and abs(c[0](0)[1] - bands(0)[1]) <= MARGIN for c in col):
                center_in = None
        own = opts.get("text", {})
        uk = own.get(f"{en}@{t.x},{t.y}", own.get(en, tr.get(en)))
        if uk is not None and center_in:
            uk = "\n".join(line.strip() for line in uk.split("\n"))
        if uk is not None and opts.get("wrap") and "\n" in t.text:
            uk = wrap_items(t, uk, max(x1 for _, _, x1, _ in _ink_spans(t)) - t.x)
        if listing:
            report.append((rel, en, t.width, round(widest), "centred " if center_in else "", uk))
            continue
        if uk is None:
            report.append(f"{rel}: no translation for {en!r}")
            continue
        if opts.get("solid"):
            # 16-colour textures have no partial alpha: draw an anti-aliased mask and
            # turn it into opaque pixels, darker at the edges as in English.
            fill, edge = opts["solid"]
            mask = Image.new("RGBA", out.size, (0, 0, 0, 0))
            res = X.draw_text(mask, t, uk, bands=bands, center_in=center_in, color=(255, 255, 255))
            for (px, py), a in zip(((i % out.width, i // out.width) for i in range(out.width * out.height)),
                                   mask.getchannel("A").getdata()):
                if a >= 80:
                    k = (a - 80) / 175
                    out.putpixel((px, py), tuple(round(e + (f - e) * k) for f, e in zip(fill, edge)) + (255,))
        else:
            res = X.draw_text(out, t, uk, bands=bands, center_in=center_in,
                              color=opts.get("color"), stroke=opts.get("stroke"))
        if res["overflow"]:
            report.append(f"{rel}: {uk!r} runs {res['worst']:.0f}px past its room (English {t.width}px)")
    # Glyph pictures drawn over their own label in English (movieacon's START).
    for name in opts.get("over", []):
        for _, lname, img, ox, oy, _, _, _ in x.layers:
            if lname == name:
                region = (ox, oy, ox + img.width, oy + img.height)
                out.paste(eng.crop(region), region[:2])
    return eng, out


def save(rel: str, img: Image.Image) -> None:
    dest = OUT / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.suffix == ".tm2":
        dest.write_bytes(tim2.encode_like((ENG / rel).read_bytes(), img))
        return
    if img.getextrema()[3][0] == 255:
        img.convert("RGB").quantize(256, method=Image.MEDIANCUT, dither=Image.NONE).save(dest, optimize=True)
    else:
        img.quantize(256, method=Image.FASTOCTREE, dither=Image.NONE).save(dest, optimize=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="print English strings, width and room")
    ap.add_argument("--preview", type=Path, help="write English|Ukrainian previews here")
    ap.add_argument("--only", help="render only outputs containing this text")
    args = ap.parse_args()
    if not (TEMPLATES / "Images").exists() or not ENG.exists():
        sys.exit("[X] Run scripts/helper/setup-translation-workspace.sh first (templates + Language-Packs).")
    tr = json.loads(TEXT.read_text(encoding="utf-8")) if TEXT.exists() else {}
    tr = {k: v for k, v in tr.items() if not k.startswith("_")}
    report: list = []
    done = 0
    for rel, (template, opts) in JOBS.items():
        if args.only and args.only not in rel:
            continue
        done += 1
        eng, out = render(rel, template, opts, tr, report, listing=args.list)
        if args.list:
            continue
        save(rel, out)
        if args.preview:
            args.preview.mkdir(parents=True, exist_ok=True)
            done = tim2.decode((OUT / rel).read_bytes()) if rel.endswith(".tm2") else Image.open(OUT / rel).convert("RGBA")
            sheet = Image.new("RGBA", (eng.width * 2 + 6, eng.height), (255, 0, 255, 255))
            sheet.paste(eng, (0, 0))
            sheet.paste(done, (eng.width + 6, 0))
            back = Image.new("RGBA", sheet.size, (24, 48, 24, 255))
            Image.alpha_composite(back, sheet).save(args.preview / (Path(rel).stem + ".png"))
    if args.list:
        for rel, en, w, avail, centred, uk in report:
            print(f"{Path(rel).name:28s} w={w:3d} room={avail:4d} {centred}{en!r} -> {uk!r}")
        return 0
    for line in report:
        print(f"ERROR {line}")
    print(f"{done} pictures, {len(report)} problem(s)")
    return 1 if report else 0


if __name__ == "__main__":
    sys.exit(main())
