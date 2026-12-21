"""Minimal GIMP XCF reader for the PSBBN translation-pack image templates.

Supports what those templates use: XCF v0-v11+, 8-bit gamma precision, RGB/
grayscale/indexed images, RLE or uncompressed tiles, Normal mode layers with
opacity and visibility, no groups or masks. Text layers are returned with their
text, font size, colour, justification and position so the caller can draw a
translation in their place; everything else is composited with Pillow.
"""

from __future__ import annotations

import re
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

PROP_END, PROP_COLORMAP, PROP_OPACITY, PROP_MODE, PROP_VISIBLE = 0, 1, 6, 7, 8
PROP_OFFSETS, PROP_COMPRESSION, PROP_RESOLUTION, PROP_PARASITES = 15, 17, 19, 21
PROP_TEXT_LAYER_FLAGS, PROP_GROUP_ITEM, PROP_FLOAT_OPACITY = 26, 29, 33
TILE = 64


@dataclass
class TextLayer:
    name: str
    x: int
    y: int
    width: int
    height: int
    text: str                # plain text, "\n" between lines
    size_px: float           # font size in pixels
    color: tuple             # (r, g, b)
    justify: str             # left | right | center | fill
    font: str
    letter_spacing: float = 0.0
    line_spacing: float = 0.0
    visible: bool = True
    index: int = 0           # stacking order, 0 = top


@dataclass
class Xcf:
    width: int
    height: int
    base: int
    resolution: float
    layers: list = field(default_factory=list)       # (index, name, Image RGBA, x, y, opacity, visible, is_text)
    texts: list = field(default_factory=list)        # TextLayer


class _R:
    def __init__(self, data: bytes, ver: int):
        self.d, self.ver = data, ver

    def u32(self, o):
        return struct.unpack_from(">I", self.d, o)[0]

    def ptr(self, o):
        return (struct.unpack_from(">Q", self.d, o)[0], o + 8) if self.ver >= 11 else (self.u32(o), o + 4)

    def string(self, o):
        n = self.u32(o)
        return self.d[o + 4:o + 4 + n].rstrip(b"\0").decode("utf-8", "replace"), o + 4 + n

    def props(self, o):
        out = {}
        while True:
            t, n = struct.unpack_from(">II", self.d, o)
            o += 8
            if t == PROP_END:
                return out, o
            out.setdefault(t, []).append(self.d[o:o + n])
            o += n


def _parasites(b: bytes) -> dict:
    res, i = {}, 0
    while i < len(b):
        n = struct.unpack_from(">I", b, i)[0]
        name = b[i + 4:i + 4 + n].rstrip(b"\0").decode()
        i += 4 + n
        _, size = struct.unpack_from(">II", b, i)
        i += 8
        res[name] = b[i:i + size]
        i += size
    return res


def _unescape(s: str) -> str:
    return re.sub(r'\\(["\\n])', lambda m: "\n" if m.group(1) == "n" else m.group(1), s)


def _parse_text(par: str, res: float, gimp3: bool = True) -> dict:
    """Parse GIMP's gimp-text-layer parasite (a Lisp-like property list).

    Markup span sizes are 1/1024 pt: GIMP 3 (XCF v19+) renders them at the image
    resolution, GIMP 2.10 (XCF v11) at 72 dpi, i.e. as pixels (info_d.xcf is a
    96 dpi v11 file whose 17 pt text is 17 px in the English picture)."""
    info = {"justify": "left", "letter_spacing": 0.0, "line_spacing": 0.0}
    m = re.search(r'\(markup "((?:[^"\\]|\\.)*)"', par, re.S)
    t = re.search(r'\(text "((?:[^"\\]|\\.)*)"', par, re.S)
    raw = _unescape(m.group(1)) if m else (_unescape(t.group(1)) if t else "")
    size = re.search(r"\(font-size ([\d.]+)\)", par)
    unit = re.search(r"\(font-size-unit (\w+)\)", par)
    size_px = float(size.group(1)) if size else 12.0
    if unit and unit.group(1) in ("points", "point"):
        size_px *= res / 72.0
    spans = [int(s) for s in re.findall(r'size="(\d+)"', raw)]
    if spans:
        size_px = max(spans) / 1024.0 * (res / 72.0 if gimp3 else 1.0)
    col = re.search(r"\(color \(color-rgb ([\d.e-]+) ([\d.e-]+) ([\d.e-]+)", par)
    color = tuple(round(float(c) * 255) for c in col.groups()) if col else (255, 255, 255)
    fg = re.findall(r'foreground="#([0-9a-fA-F]{6})"', raw)
    if fg:
        color = tuple(int(fg[-1][i:i + 2], 16) for i in (0, 2, 4))
    fonts = re.findall(r'font="([^"]+)"', raw)
    f = re.search(r'\(font "([^"]+)"\)', par)
    font = fonts[0] if fonts else (f.group(1) if f else "Sans-serif")
    # GIMP 3 stores markup fonts as aliases: (markupfont "font199" (font ... (family "Arial") (style "Bold")
    mf = re.search(r'\(markupfont "' + re.escape(font) + r'".*?\(family "([^"]+)"\).*?\(style "([^"]+)"\)', par, re.S)
    if mf:
        font = mf.group(1) if mf.group(2) in ("Regular", "Normal") else f"{mf.group(1)} {mf.group(2)}"
    info["font"] = font
    spacing = [int(v) for v in re.findall(r'letter_spacing="(-?\d+)"', raw)]
    if spacing:
        info["letter_spacing"] = max(spacing) / 1024.0 * (res / 72.0 if gimp3 else 1.0)
    j = re.search(r"\(justify (\w+)\)", par)
    if j:
        info["justify"] = j.group(1)
    ls = re.search(r"\(letter-spacing ([-\d.]+)\)", par)
    if ls and not info["letter_spacing"]:
        info["letter_spacing"] = float(ls.group(1))
    lsp = re.search(r"\(line-spacing ([-\d.]+)\)", par)
    if lsp:
        info["line_spacing"] = float(lsp.group(1))
    text = re.sub(r"<[^>]+>", "", raw)
    text = (text.replace("&quot;", '"').replace("&apos;", "'").replace("&lt;", "<")
            .replace("&gt;", ">").replace("&amp;", "&").replace("\u2060", ""))
    info.update(text=text, size_px=size_px, color=color)
    return info


def _tile_rle(d: bytes, o: int, npix: int, bpp: int) -> tuple[bytes, int]:
    planes = []
    for _ in range(bpp):
        out = bytearray()
        while len(out) < npix:
            n = d[o]
            o += 1
            if n <= 126:                      # n+1 identical bytes
                out += bytes([d[o]]) * (n + 1)
                o += 1
            elif n == 127:                    # long run of identical bytes
                cnt = (d[o] << 8) | d[o + 1]
                out += bytes([d[o + 2]]) * cnt
                o += 3
            elif n == 128:                    # long literal
                cnt = (d[o] << 8) | d[o + 1]
                out += d[o + 2:o + 2 + cnt]
                o += 2 + cnt
            else:                             # 256-n literal bytes
                cnt = 256 - n
                out += d[o:o + cnt]
                o += cnt
        planes.append(bytes(out[:npix]))
    inter = bytearray(npix * bpp)
    for c, p in enumerate(planes):
        inter[c::bpp] = p
    return bytes(inter), o


def _level(r: _R, o: int, bpp: int, comp: int) -> bytes:
    w, h = r.u32(o), r.u32(o + 4)
    o += 8
    out = bytearray(w * h * bpp)
    tx, ty = (w + TILE - 1) // TILE, (h + TILE - 1) // TILE
    ptrs = []
    for _ in range(tx * ty + 1):
        p, o = r.ptr(o)
        ptrs.append(p)
    for i in range(tx * ty):
        x0, y0 = (i % tx) * TILE, (i // tx) * TILE
        tw, th = min(TILE, w - x0), min(TILE, h - y0)
        if comp == 1:
            data, _ = _tile_rle(r.d, ptrs[i], tw * th, bpp)
        elif comp == 2:
            data = zlib.decompress(r.d[ptrs[i]:ptrs[i + 1]])
        else:
            data = r.d[ptrs[i]:ptrs[i] + tw * th * bpp]
        for row in range(th):
            s = row * tw * bpp
            dst = ((y0 + row) * w + x0) * bpp
            out[dst:dst + tw * bpp] = data[s:s + tw * bpp]
    return bytes(out)


def _to_rgba(raw: bytes, w: int, h: int, ltype: int, cmap: list) -> Image.Image:
    if ltype == 0:
        return Image.frombytes("RGB", (w, h), raw).convert("RGBA")
    if ltype == 1:
        return Image.frombytes("RGBA", (w, h), raw)
    if ltype == 2:
        return Image.frombytes("L", (w, h), raw).convert("RGBA")
    if ltype == 3:
        return Image.frombytes("LA", (w, h), raw).convert("RGBA")
    pal = bytes(c for rgb in cmap for c in rgb)
    if ltype == 4:
        im = Image.frombytes("P", (w, h), raw)
        im.putpalette(pal)
        return im.convert("RGBA")
    idx, alpha = raw[0::2], raw[1::2]
    im = Image.frombytes("P", (w, h), idx)
    im.putpalette(pal)
    im = im.convert("RGBA")
    im.putalpha(Image.frombytes("L", (w, h), alpha))
    return im


def read(path: str | Path) -> Xcf:
    data = Path(path).read_bytes()
    if not data.startswith(b"gimp xcf "):
        raise ValueError(f"{path}: not an XCF file")
    tag = data[9:13]
    ver = 0 if tag == b"file" else int(tag[1:])
    r = _R(data, ver)
    w, h, base = struct.unpack_from(">III", data, 14)
    o = 26
    if ver >= 4:
        prec = r.u32(o)
        o += 4
        if prec not in (150, 0, 1):
            raise ValueError(f"{path}: unsupported precision {prec}")
    props, o = r.props(o)
    comp = props.get(PROP_COMPRESSION, [b"\1"])[0][0]
    res = struct.unpack(">ff", props[PROP_RESOLUTION][0])[0] if PROP_RESOLUTION in props else 72.0
    cmap = []
    if PROP_COLORMAP in props:
        b = props[PROP_COLORMAP][0]
        n = struct.unpack_from(">I", b, 0)[0]
        cmap = [tuple(b[4 + 3 * i:7 + 3 * i]) for i in range(n)]
    ptrs = []
    while True:
        p, o = r.ptr(o)
        if not p:
            break
        ptrs.append(p)
    x = Xcf(w, h, base, res)
    for idx, p in enumerate(ptrs):
        lw, lh, lt = struct.unpack_from(">III", data, p)
        name, q = r.string(p + 12)
        lp, q = r.props(q)
        if PROP_GROUP_ITEM in lp:
            raise ValueError(f"{path}: layer groups are not supported ({name})")
        mode = struct.unpack(">I", lp[PROP_MODE][0])[0] if PROP_MODE in lp else 0
        if mode not in (0, 28):
            raise ValueError(f"{path}: layer {name!r} uses blend mode {mode}")
        vis = bool(struct.unpack(">I", lp[PROP_VISIBLE][0])[0]) if PROP_VISIBLE in lp else True
        if PROP_FLOAT_OPACITY in lp:
            opacity = struct.unpack(">f", lp[PROP_FLOAT_OPACITY][0])[0]
        elif PROP_OPACITY in lp:
            opacity = struct.unpack(">I", lp[PROP_OPACITY][0])[0] / 255.0
        else:
            opacity = 1.0
        ox, oy = struct.unpack(">ii", lp[PROP_OFFSETS][0]) if PROP_OFFSETS in lp else (0, 0)
        hier, q = r.ptr(q)
        mask, q = r.ptr(q)
        hw, hh, bpp = struct.unpack_from(">III", data, hier)
        lvl, _ = r.ptr(hier + 12)
        img = _to_rgba(_level(r, lvl, bpp, comp), hw, hh, lt, cmap)
        para = _parasites(lp[PROP_PARASITES][0]) if PROP_PARASITES in lp else {}
        is_text = "gimp-text-layer" in para
        x.layers.append((idx, name, img, ox, oy, opacity, vis, is_text))
        if is_text:
            info = _parse_text(para["gimp-text-layer"].decode("utf-8", "replace"), res, gimp3=ver >= 19)
            x.texts.append(TextLayer(name=name, x=ox, y=oy, width=lw, height=lh, visible=vis, index=idx, **info))
    return x


def composite(x: Xcf, skip=lambda layer: False, show=None) -> Image.Image:
    """Flatten bottom-up. skip(layer) drops a layer; show maps layer name -> forced visibility."""
    canvas = Image.new("RGBA", (x.width, x.height), (0, 0, 0, 0))
    for layer in reversed(x.layers):
        idx, name, img, ox, oy, opacity, vis, is_text = layer
        if show and name in show:
            vis = show[name]
        if not vis or skip(layer):
            continue
        if opacity < 1.0:
            a = img.getchannel("A").point(lambda v: round(v * opacity))
            img = img.copy()
            img.putalpha(a)
        tmp = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        tmp.paste(img, (ox, oy))
        canvas = Image.alpha_composite(canvas, tmp)
    return canvas


# ---------------------------------------------------------------- text drawing
FONT_FILES = {
    "Arial": ["/System/Library/Fonts/Supplemental/Arial.ttf", "/usr/share/fonts/truetype/msttcorefonts/Arial.ttf",
              "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"],
    "Arial Bold": ["/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                   "/usr/share/fonts/truetype/msttcorefonts/Arial_Bold.ttf",
                   "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"],
}
FONT_FILES["Sans-serif"] = FONT_FILES["Arial"]


def font_path(name: str) -> str:
    for cand in FONT_FILES.get(name, FONT_FILES["Arial"]):
        if Path(cand).exists():
            return cand
    raise FileNotFoundError(f"no font file for {name!r}; install Arial or Liberation Sans")


def _line_width(font, line: str, spacing: float) -> float:
    if not line:
        return 0.0
    return font.getlength(line) + spacing * len(line)


def line_height(t: TextLayer) -> float:
    from PIL import ImageFont

    a, d = ImageFont.truetype(font_path(t.font), round(t.size_px)).getmetrics()
    return a + d + t.line_spacing


def draw_text(canvas: Image.Image, t: TextLayer, text: str, *, bands=None, center_in=None,
              min_scale: float = 0.75, color: tuple | None = None, stroke: tuple | None = None) -> dict:
    """Draw text where layer t was, matching GIMP/Pango placement.

    Left-justified text keeps its left edge, right-justified its right edge,
    centred text its centre; center_in=(left, right) centres every line in that
    span instead. bands(i) -> (left, right) limits the ink of line i (leading
    spaces, which leave room for a button glyph, do not count); the font shrinks
    (down to min_scale) until every line fits, otherwise the result reports overflow.
    """
    from PIL import ImageDraw, ImageFont

    lines = text.split("\n")
    a0, d0 = ImageFont.truetype(font_path(t.font), round(t.size_px)).getmetrics()

    def place(font, spacing):
        out = []
        for i, ln in enumerate(lines):
            lw = _line_width(font, ln, spacing)
            if center_in:
                x = center_in[0] + (center_in[1] - center_in[0] - lw) / 2
            elif t.justify == "right":
                x = t.x + t.width - lw
            elif t.justify == "center":
                x = t.x + (t.width - lw) / 2
            else:
                x = t.x
            lead = _line_width(font, ln[:len(ln) - len(ln.lstrip(" "))], spacing)
            out.append((x, lw, lead))
        return out

    size = t.size_px
    while True:
        font = ImageFont.truetype(font_path(t.font), round(size))
        spacing = t.letter_spacing * size / t.size_px
        spots = place(font, spacing)
        worst = 0.0
        if bands:
            for i, (x, lw, lead) in enumerate(spots):
                if not lines[i].strip():
                    continue
                left, right = bands(i)
                worst = max(worst, left - (x + lead), x + lw - right)
        if worst <= 0 or size <= t.size_px * min_scale:
            break
        size -= 0.5
    ascent, descent = font.getmetrics()
    line_h = ascent + descent + t.line_spacing
    draw = ImageDraw.Draw(canvas)
    fill = tuple(color or t.color) + (255,)
    extra = {"stroke_width": 1, "stroke_fill": tuple(stroke) + (255,)} if stroke else {}
    # Pango puts the first line at the top of the layer; a shrunk font keeps the
    # original line's vertical centre so it stays level with its neighbours.
    y = t.y + ((a0 + d0) - (ascent + descent)) / 2
    for ln, (x, _, _) in zip(lines, spots):
        if spacing:
            cx = x
            for ch in ln:
                draw.text((cx, y), ch, font=font, fill=fill, anchor="la", **extra)
                cx += font.getlength(ch) + spacing
        else:
            draw.text((x, y), ln, font=font, fill=fill, anchor="la", **extra)
        y += line_h
    return {"size": size, "overflow": worst > 0, "worst": worst,
            "width": max(lw - lead for _, lw, lead in spots)}
