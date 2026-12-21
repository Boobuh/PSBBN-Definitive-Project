#!/usr/bin/env python3
"""Build scripts/assets/OPL/LNG/lang_Ukrainian.lng from scripts/helper/opl/Ukrainian.yml.

RiptOPL reads a .lng file by line number: line N is label N of RiptOPL's
lng/tmpl/_base.yml. A file built against another RiptOPL version shows the
wrong text everywhere after the first added label. CosmicScale asked for the
Ukrainian file to be based on RiptOPL v1.0.8, so this script compiles it from
the pinned v1.0.8 base, the same way RiptOPL's tools/lang_compiler.py does:
translated labels use the Ukrainian text, the rest fall back to English.

Checks (exit 1 on any error):
  - every translated label exists in the base
  - printf placeholders (%s, %d, %%) are the same and in the same order
  - leading indentation (used for sub-items in Settings) is kept
  - no line breaks inside a string
  - every character is in font_Ukrainian.ttf (when fontTools is installed)

Usage:
  build-opl-lng.py                 # write lang_Ukrainian.lng
  build-opl-lng.py --check         # exit 1 if the committed file is stale
  build-opl-lng.py --base FILE     # use a local _base.yml (offline)
  build-opl-lng.py --stats         # print untranslated labels
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import urllib.request
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    sys.exit("PyYAML is required: python3 -m pip install --user pyyaml")

HELPER = Path(__file__).resolve().parent
ROOT = HELPER.parents[1]
SOURCE = HELPER / "opl" / "Ukrainian.yml"
OUTPUT = ROOT / "scripts" / "assets" / "OPL" / "LNG" / "lang_Ukrainian.lng"
FONT = OUTPUT.parent / "font_Ukrainian.ttf"

RIPTOPL_VERSION = "v1.0.8"
BASE_URL = f"https://raw.githubusercontent.com/NathanNeurotic/RiptOPL/{RIPTOPL_VERSION}/lng/tmpl/_base.yml"
BASE_SHA256 = "350887ccde51b2cc576047080373cef449f3d12ec5ace673cbc9f8cb8d9c4af8"
BASE_CACHE = ROOT / "translations" / "riptopl" / f"_base-{RIPTOPL_VERSION}.yml"

PRINTF_RE = re.compile(r"%%|%[-+0 #]*\d*(?:\.\d+)?[sdioxXuc]")


def load_base(path: Path | None) -> list[dict]:
    if path is None:
        path = BASE_CACHE
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(BASE_URL, timeout=60) as r:
                path.write_bytes(r.read())
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != BASE_SHA256:
            path.unlink()
            sys.exit(f"[X] {BASE_URL} checksum mismatch ({digest}); refusing to build")
    return yaml.safe_load(path.read_text(encoding="utf-8"))["gui_strings"]


def problems(base: list[dict], tr: dict[str, str]) -> list[str]:
    out: list[str] = []
    english = {s["label"]: s["string"] for s in base}
    for label, text in tr.items():
        if label not in english:
            out.append(f"{label}: not in RiptOPL {RIPTOPL_VERSION} base (renamed or removed?)")
            continue
        if not isinstance(text, str):
            out.append(f"{label}: value is not a string")
            continue
        en = english[label]
        if PRINTF_RE.findall(en) != PRINTF_RE.findall(text):
            out.append(f"{label}: placeholders {PRINTF_RE.findall(en)} -> {PRINTF_RE.findall(text)}")
        if (len(en) - len(en.lstrip(" "))) != (len(text) - len(text.lstrip(" "))):
            out.append(f"{label}: leading indentation differs from English")
        if "\n" in text or "\r" in text:
            out.append(f"{label}: line break inside a string")
        if text.strip() == "" and en.strip():
            out.append(f"{label}: empty translation")
    return out


def font_problems(tr: dict[str, str]) -> list[str]:
    try:
        from fontTools.ttLib import TTFont
    except ImportError:
        return []
    cmap = TTFont(FONT).getBestCmap()
    missing = sorted({c for t in tr.values() for c in t if ord(c) > 127 and ord(c) not in cmap})
    return [f"{FONT.name} has no glyph for {''.join(missing)!r}"] if missing else []


def render(base: list[dict], src: dict) -> str:
    lines = [f"# {c}" for c in str(src.get("comments", "")).splitlines()]
    tr = src.get("translations") or {}
    for s in base:
        lines.append(tr.get(s["label"], s["string"]))
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", type=Path, help="local RiptOPL lng/tmpl/_base.yml")
    ap.add_argument("--check", action="store_true", help="fail if lang_Ukrainian.lng is not up to date")
    ap.add_argument("--stats", action="store_true", help="list labels still falling back to English")
    args = ap.parse_args()

    base = load_base(args.base)
    src = yaml.safe_load(SOURCE.read_text(encoding="utf-8"))
    tr = src.get("translations") or {}
    bad = problems(base, tr) + font_problems(tr)
    for p in bad:
        print(f"ERROR {SOURCE.name}: {p}")
    untranslated = [s["label"] for s in base if s["label"] not in tr]
    ra_only = [lb for lb in untranslated if lb.startswith(("RA_", "HINT_RA_", "CAD_"))]
    print(
        f"RiptOPL {RIPTOPL_VERSION}: {len(base)} labels, {len(tr)} translated, "
        f"{len(untranslated)} English fallback ({len(ra_only)} RetroAchievements-only)"
    )
    if args.stats:
        for lb in untranslated:
            print(f"  {lb}")
    if bad:
        print("[X] OPL language file has errors")
        return 1

    text = render(base, src)
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != text:
            print(f"[X] {OUTPUT.relative_to(ROOT)} is stale: run scripts/helper/build-opl-lng.py")
            return 1
        print(f"[✓] {OUTPUT.relative_to(ROOT)} matches {SOURCE.relative_to(ROOT)}")
        return 0
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"[✓] Wrote {OUTPUT.relative_to(ROOT)} ({len(text.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
