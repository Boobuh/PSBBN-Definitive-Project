"""Read and write single-picture PS2 TIM2 (.tm2) textures, as used by PSBBN.

Supports 4bpp and 8bpp indexed pictures with a 32-bit CLUT (CSM1, the only
kind PSBBN's language textures use). encode_like() reuses an existing file's
headers and palette, so a translated texture keeps the exact GS settings and
colours of the English one; only pixel indices change.
"""

from __future__ import annotations

import struct
from pathlib import Path

from PIL import Image

FILE_HDR = 16
PIC_HDR = 48


def _csm1(i: int) -> int:
    """CSM1 CLUT order: within each block of 32, entries 8-15 and 16-23 swap."""
    block = i & 0x18
    return i ^ 0x18 if block in (0x08, 0x10) else i


def _parse(data: bytes) -> dict:
    if data[:4] != b"TIM2":
        raise ValueError("not a TIM2 file")
    if struct.unpack_from("<H", data, 6)[0] != 1:
        raise ValueError("only single-picture TIM2 files are supported")
    align = 128 if data[5] == 1 else 16
    o = align if align == 128 else FILE_HDR
    total, clut_size, img_size, hdr_size, colors, fmt, mips, clut_type, img_type, w, h = struct.unpack_from(
        "<IIIHHBBBBHH", data, o)
    if mips != 1:
        raise ValueError("mipmapped TIM2 is not supported")
    if img_type not in (4, 5):
        raise ValueError(f"unsupported image type {img_type} (only 4/8bpp indexed)")
    if clut_type & 0x3F != 3:
        raise ValueError(f"unsupported CLUT type {clut_type:#x} (only 32-bit)")
    if clut_type & 0x80:
        raise ValueError("CSM2 CLUTs are not supported")
    return dict(o=o, total=total, clut_size=clut_size, img_size=img_size, hdr_size=hdr_size,
                colors=colors, img_type=img_type, w=w, h=h, bpp=4 if img_type == 4 else 8)


def palette(data: bytes) -> list[tuple[int, int, int, int]]:
    p = _parse(data)
    base = p["o"] + p["hdr_size"] + p["img_size"]
    raw = [tuple(data[base + 4 * i: base + 4 * i + 4]) for i in range(p["colors"])]
    if p["bpp"] == 8:
        raw = [raw[_csm1(i)] for i in range(len(raw))]
    return [(r, g, b, min(255, a * 255 // 128)) for r, g, b, a in raw]


def decode(path_or_bytes) -> Image.Image:
    data = Path(path_or_bytes).read_bytes() if not isinstance(path_or_bytes, bytes) else path_or_bytes
    p = _parse(data)
    pal = palette(data)
    start = p["o"] + p["hdr_size"]
    w, h = p["w"], p["h"]
    if p["bpp"] == 8:
        idx = data[start:start + w * h]
    else:
        packed = data[start:start + (w * h + 1) // 2]
        idx = bytearray(w * h)
        for i, b in enumerate(packed):
            if 2 * i < w * h:
                idx[2 * i] = b & 0x0F
            if 2 * i + 1 < w * h:
                idx[2 * i + 1] = b >> 4
    im = Image.new("RGBA", (w, h))
    im.putdata([pal[i] for i in idx])
    return im


def _nearest(pal: list, px: tuple, cache: dict) -> int:
    hit = cache.get(px)
    if hit is not None:
        return hit
    r, g, b, a = px
    if a == 0:
        best = min(range(len(pal)), key=lambda i: (pal[i][3], 0))
    else:
        best = min(range(len(pal)), key=lambda i: (pal[i][0] - r) ** 2 + (pal[i][1] - g) ** 2
                   + (pal[i][2] - b) ** 2 + 2 * (pal[i][3] - a) ** 2)
    cache[px] = best
    return best


def encode_like(template: bytes, image: Image.Image) -> bytes:
    """Encode image with the template's headers and palette (same size required)."""
    p = _parse(template)
    if image.size != (p["w"], p["h"]):
        raise ValueError(f"image is {image.size}, texture is {(p['w'], p['h'])}")
    pal = palette(template)
    cache: dict = {}
    idx = [_nearest(pal, px, cache) for px in image.convert("RGBA").getdata()]
    if p["bpp"] == 8:
        pix = bytes(idx)
    else:
        pix = bytes((idx[i] & 0x0F) | ((idx[i + 1] if i + 1 < len(idx) else 0) << 4) for i in range(0, len(idx), 2))
    start = p["o"] + p["hdr_size"]
    out = bytearray(template)
    out[start:start + len(pix)] = pix
    return bytes(out)
