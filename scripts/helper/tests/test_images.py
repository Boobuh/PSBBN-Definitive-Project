"""
Regression tests for the Ukrainian console pictures (render-ukrainian-images.py).

Each test pins a problem found while rendering the 31 pictures:
  * TIM2 textures must keep English's headers and CLUT (round trip is exact)
  * GIMP 3 font aliases, escaped newlines and markup without a closing ")"
  * GIMP 2.10 files store markup sizes as pixels whatever the resolution
    (info_d.xcf is 96 dpi: scaling made its text a third too big)
  * hand-centred table labels stay centred; left-aligned columns stay left
  * a legend is re-wrapped at full size instead of shrunk
  * bar textures: English glyphs outside the template box are erased too
  * the pack lint flags a localised picture that is still English

Run: python3 -m unittest discover -s scripts/helper/tests -v
"""

from __future__ import annotations

import importlib.util
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

HELPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HELPER))

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover - CI installs pillow
    Image = None


def load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HELPER / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def have_font() -> bool:
    import xcf_render as X

    try:
        X.font_path("Arial")
        return True
    except FileNotFoundError:
        return False


def make_tim2(w: int, h: int, bpp: int, pixels: list[int], colours: list[tuple]) -> bytes:
    """A single-picture TIM2 with a 32-bit CSM1 CLUT, as PSBBN's textures are."""
    n = 16 if bpp == 4 else 256
    cols = (colours + [(0, 0, 0, 0)] * n)[:n]
    if bpp == 8:  # stored in CSM1 order
        import tim2

        cols = [cols[tim2._csm1(i)] for i in range(n)]
    clut = b"".join(bytes((r, g, b, a)) for r, g, b, a in cols)
    if bpp == 4:
        img = bytes(pixels[i] | (pixels[i + 1] << 4) for i in range(0, len(pixels), 2))
    else:
        img = bytes(pixels)
    hdr = struct.pack("<IIIHHBBBBHH", 48 + len(img) + len(clut), len(clut), len(img), 48, n, 0, 1, 3,
                      4 if bpp == 4 else 5, w, h) + b"\0" * 24
    return b"TIM2" + bytes((4, 0)) + struct.pack("<H", 1) + b"\0" * 8 + hdr + img + clut


@unittest.skipIf(Image is None, "pillow not installed")
class Tim2Tests(unittest.TestCase):
    def setUp(self):
        import tim2

        self.tim2 = tim2

    def round_trip(self, bpp: int):
        colours = [(i * 15, 255 - i * 15, i * 7, 0x80) for i in range(16)]
        pixels = [(x * 3 + y) % 16 for y in range(4) for x in range(8)]
        data = make_tim2(8, 4, bpp, pixels, colours)
        img = self.tim2.decode(data)
        self.assertEqual(img.size, (8, 4))
        self.assertEqual(img.getpixel((1, 0)), (45, 210, 21, 255))
        self.assertEqual(self.tim2.encode_like(data, img), data)

    def test_4bpp_round_trip_is_exact(self):
        self.round_trip(4)

    def test_8bpp_round_trip_is_exact(self):
        self.round_trip(8)

    def test_new_pixels_map_to_the_english_palette(self):
        colours = [(0, 0, 0, 0), (200, 200, 200, 0x80), (10, 20, 30, 0x80)]
        data = make_tim2(4, 2, 4, [0] * 8, colours)
        img = Image.new("RGBA", (4, 2), (0, 0, 0, 0))
        img.putpixel((1, 1), (190, 205, 198, 255))
        out = self.tim2.encode_like(data, img)
        self.assertEqual(len(out), len(data))
        self.assertEqual(out[:64], data[:64])
        self.assertEqual(self.tim2.decode(out).getpixel((1, 1)), (200, 200, 200, 255))


class XcfTextTests(unittest.TestCase):
    def setUp(self):
        import xcf_render as X

        self.X = X

    GIMP3 = ('(markup "<markup><span font=\\"font199\\"><span size=\\"14336\\" letter_spacing=\\"1024\\">'
             'Two\\nlines\u2060</span></span></markup>"\n(font "GimpFont")\n(justify center)\n'
             '(markupfont "font199" (font (fullname "Arial Bold") (family "Arial") (style "Bold")))\n'
             '(color (color-rgb 1 1 1))')

    def test_gimp3_alias_newline_and_spacing(self):
        info = self.X._parse_text(self.GIMP3, 96.0, gimp3=True)
        self.assertEqual(info["font"], "Arial Bold")
        self.assertEqual(info["justify"], "center")
        self.assertAlmostEqual(info["size_px"], 14 * 96 / 72)
        self.assertAlmostEqual(info["letter_spacing"], 96 / 72)
        self.assertEqual(info["text"], "Two\nlines")

    def test_gimp210_markup_size_is_pixels(self):
        par = ('(markup "<markup><span font=\\"Arial\\"><span size=\\"17408\\">Info</span></span></markup>")\n'
               '(font "Segoe UI Heavy")\n(font-size 62)\n(font-size-unit pixels)')
        info = self.X._parse_text(par, 95.99, gimp3=False)
        self.assertAlmostEqual(info["size_px"], 17.0)
        self.assertEqual(info["font"], "Arial")


@unittest.skipIf(Image is None or not have_font(), "pillow or Arial/Liberation Sans missing")
class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.R = load("render_ukrainian_images", "render-ukrainian-images.py")
        self.X = self.R.X

    def layer(self, text, x, y, w, h=18, size=15.0, justify="left"):
        return self.X.TextLayer(name=text, x=x, y=y, width=w, height=h, text=text, size_px=size,
                                color=(255, 255, 255), justify=justify, font="Arial",
                                letter_spacing=0.0, line_spacing=0.0, visible=True, index=0)

    def table(self) -> Image.Image:
        """Two cells, x 0..100 and 100..300, with 1 px borders."""
        img = Image.new("RGBA", (301, 40), (10, 10, 40, 255))
        d = ImageDraw.Draw(img)
        for x in (0, 100, 300):
            d.line([(x, 0), (x, 39)], fill=(150, 150, 150, 255))
        return img

    def centred(self, text, cell=(100, 300), y=10):
        from PIL import ImageFont

        w = ImageFont.truetype(self.X.font_path("Arial"), 15).getlength(text)
        return self.layer(text, round(cell[0] + (cell[1] - cell[0] - w) / 2), y, round(w))

    def test_hand_centred_label_is_centred(self):
        t = self.centred("Pause / Play")
        _, center_in, _, filled = self.R.limits(self.table(), t, [t])
        self.assertIsNotNone(center_in)
        self.assertFalse(filled)
        self.assertLess(abs(center_in[0] - 101 - self.R.MARGIN), 2)
        self.assertLess(abs(center_in[1] - 300 + self.R.MARGIN), 2)

    def test_left_label_with_neighbour_is_not_centred(self):
        t = self.layer("Purchased", 104, 10, 60)
        _, center_in, _, _ = self.R.limits(self.table(), t, [t])
        self.assertIsNone(center_in)

    def test_room_stops_at_border_and_other_label(self):
        t = self.layer("Key", 104, 10, 25)
        other = self.layer("Next", 200, 10, 30)
        bands, _, _, _ = self.R.limits(self.table(), t, [t, other])
        left, right = bands(0)
        self.assertLessEqual(left, 104)
        self.assertLessEqual(right, 200)

    def test_legend_rewrapped_with_indent(self):
        t = self.layer("1: Partitions created when the Navigator was\n    installed.", 0, 0, 300)
        out = self.R.wrap_items(t, "1: Розділи, створені під час встановлення «PlayStation\u00a0BB\u00a0Navigator».", 260)
        lines = out.split("\n")
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(ln.startswith("    ") for ln in lines[1:]), lines)
        self.assertIn("PlayStation\u00a0BB\u00a0Navigator", out)

    def test_bar_erase_reaches_glyphs_left_of_the_box(self):
        bar = Image.new("RGBA", (120, 30), (11, 60, 100, 255))
        ImageDraw.Draw(bar).rectangle([5, 10, 7, 20], fill=(191, 191, 191, 255))   # "F" left of the box
        ImageDraw.Draw(bar).rectangle([12, 10, 40, 20], fill=(191, 191, 191, 255))
        self.R.erase_row(bar, self.layer("From", 11, 8, 30, 15))
        self.assertEqual({bar.getpixel((x, 15)) for x in range(0, 120)}, {(11, 60, 100, 255)})


class ImageTextTests(unittest.TestCase):
    def test_translations_are_complete_strings(self):
        data = json.loads((HELPER / "ukrainian-image-text.json").read_text(encoding="utf-8"))
        for en, uk in data.items():
            if en.startswith("_"):
                continue
            self.assertIsInstance(uk, str, en)
            self.assertTrue(uk.strip(), f"empty translation for {en!r}")
            self.assertNotIn("\ufffd", uk)
            # A line break in the English layer is layout; keep the same leading indent
            # where English uses one for a button glyph ("    button:").
            if en.startswith("    "):
                self.assertTrue(uk.startswith("    "), f"{en!r} lost its glyph indent")


class ImageLintTests(unittest.TestCase):
    def setUp(self):
        self.LINT = load("lint_language_pack", "lint-language-pack.py")

    def png(self, w: int, h: int, salt: bytes = b"") -> bytes:
        return (b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + w.to_bytes(4, "big") + h.to_bytes(4, "big")
                + b"\x08\x03\0\0\0" + salt)

    def run_lint(self, ukr: bytes, name: str = "script/guide/images/x.png"):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for lang, body in (("eng", self.png(10, 5)), ("rus", self.png(10, 5, b"rus")), ("ukr", ukr)):
                p = root / lang / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(body)
            report = self.LINT.Report()
            self.LINT.lint_images(root / "eng", root / "ukr", report)
            return set(report.errors), set(report.warnings)

    def test_still_english_is_flagged(self):
        self.assertIn("IMG001", self.run_lint(self.png(10, 5))[1])

    def test_localised_picture_passes(self):
        self.assertEqual(self.run_lint(self.png(10, 5, b"ukr")), (set(), set()))

    def test_wrong_size_is_an_error(self):
        self.assertIn("IMG002", self.run_lint(self.png(12, 5, b"ukr"))[0])

    def test_about_png_may_stay_english(self):
        errors, warnings = self.run_lint(self.png(10, 5), "script/system/texture/about.png")
        self.assertNotIn("IMG001", warnings)


if __name__ == "__main__":
    unittest.main()
