#!/usr/bin/env python3
"""
Lint a PSBBN console language pack against the English base.

Every check compares the translated pack with CosmicScale's English pack, so
the rules are "a translation may change text, never structure":

  XML   every scene file is well-formed XML (PSBBN runtime entities such as
        &btn_enter; are allowed only if English uses them)
  FILE  every English script file exists in the pack
  STR   element structure (ignoring <LINE>) is identical to English
  ATTR  non-text attributes (href, src, id, LnkNum, …) are byte-identical;
        layout attributes (x, y, visible, …) may change with a warning
  LINK  every href/src/@@IMG target that exists in English also resolves in
        the pack, and link-list textareas (<LINK id="ln_N"> → N-th <LINE>)
        keep English's exact line count, with no empty link lines
  FIT   fixed (scrollbar="false") textareas do not exceed their visible
        line count; lines much wider than English get a warning
  PH    placeholders (%s, %d, &btn_enter;, @@IMG…@@, @@FONT…@@) survive
  LEAK  no machine-translation debris (__PH0__, XYZ…XYZ, U+FFFD, quota text)
  FONT  every character used exists in the pack's fonts/SGR_SCE.PST
  TR    English text left untranslated (warning, summary only); TR003 lists
        each <TEXT> value still English that the Russian pack (the template
        language for new translations) localises
  IMG   pictures other language packs localise are not still English (warning),
        and every pack picture keeps English's format and size (error)

Usage:
  lint-language-pack.py                          # workspace vs Language-Packs eng/
  lint-language-pack.py PATH                     # dir with script/ or opt0/bn, or a .tar.gz
  lint-language-pack.py PATH --base ENG_DIR      # explicit English base
  lint-language-pack.py --strict                 # warnings fail too

Exit status: 0 clean, 1 errors (or warnings with --strict), 2 usage problem.
"""

from __future__ import annotations

import argparse
import re
import sys
import tarfile
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from psbbn_xmlutil import (  # noqa: E402
    CJK_RE,
    CUSTOM_ENTITY_RE,
    LAYOUT_ATTRS,
    LEAK_RE,
    PLACEHOLDER_RE,
    TEXT_ATTRS,
    XML_STD_ENTITIES,
    english_run,
    local,
    parse_psbbn_xml,
    placeholder_problem,
    unmask,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASE = ROOT / "translations" / "PSBBN-Definitive-Project-Language-Packs" / "eng"
DEFAULT_PACK = ROOT / "translations" / "PSBBN_Ukrainian" / "opt0" / "bn"

IMG_SRC_RE = re.compile(r'@@IMG\s+src="([^"]+)"')
LINK_ID_RE = re.compile(r"ln_\d+$")
WORD_RE = re.compile(r"[A-Za-z]{3,}")
CYR_RE = re.compile(r"[\u0400-\u04FF]")
LINK_ATTRS = ("href", "src")
# Localised pictures that legitimately stay English (trademark notices, as in rus).
IMG_KEEP_ENGLISH = {"script/system/texture/about.png"}
IMG_SUFFIXES = (".png", ".tm2")
# Fixed textarea lines may be this much wider than English's widest line.
WIDTH_SLACK = 1.20


class Report:
    def __init__(self) -> None:
        self.errors: dict[str, list[str]] = defaultdict(list)
        self.warnings: dict[str, list[str]] = defaultdict(list)

    def error(self, code: str, where: str, msg: str) -> None:
        self.errors[code].append(f"{where}: {msg}")

    def warn(self, code: str, where: str, msg: str) -> None:
        self.warnings[code].append(f"{where}: {msg}")

    def print(self, limit: int) -> None:
        for title, bucket in (("ERROR", self.errors), ("WARN", self.warnings)):
            for code in sorted(bucket):
                items = bucket[code]
                print(f"{title} {code} ({len(items)})")
                for line in items[:limit]:
                    print(f"    {line}")
                if len(items) > limit:
                    print(f"    … {len(items) - limit} more")

    @property
    def n_errors(self) -> int:
        return sum(len(v) for v in self.errors.values())

    @property
    def n_warnings(self) -> int:
        return sum(len(v) for v in self.warnings.values())


def find_bn_root(path: Path) -> Path | None:
    """Locate the directory that contains script/ (pack root)."""
    for cand in (path, path / "opt0" / "bn", path / "__linux.4" / "bn", path / "bn"):
        if (cand / "script").is_dir():
            return cand
    for p in sorted(path.rglob("script")):
        if p.is_dir() and any(p.rglob("*.xml")):
            return p.parent
    return None


def open_pack(arg: str, tmp: Path) -> Path:
    path = Path(arg)
    if path.is_file() and path.name.endswith((".tar.gz", ".tgz", ".tar")):
        with tarfile.open(path) as tf:
            safe = [
                m for m in tf.getmembers()
                if not (m.name.startswith("/") or ".." in Path(m.name).parts)
                and (m.isfile() or m.isdir())
            ]
            tf.extractall(tmp, members=safe)  # noqa: S202 (members filtered)
        path = tmp
    root = find_bn_root(path)
    if root is None:
        raise SystemExit(f"[X] No script/ directory found under {arg}")
    return root


def line_text(el) -> str:
    return unmask(el.text) or ""


def visible_text(s: str) -> str:
    """Text a player sees (markup and placeholders removed)."""
    s = PLACEHOLDER_RE.sub("", s)
    s = re.sub(r"&(?:amp|lt|gt|quot|apos);", "x", s)
    return s.replace("\\n", " ")


def textarea_kind(root, ta) -> str:
    if any(local(e.tag) == "LINK" and LINK_ID_RE.match(e.get("id", "")) for e in root.iter()):
        return "links"
    if ta.get("scrollbar") == "false":
        return "fixed"
    return "scroll"


def line_shape(s: str) -> str:
    """Structural role of a <LINE> inside a link list."""
    t = s.strip()
    if not t:
        return "blank"
    if t.startswith("@@IMG"):
        return "image"
    if t.startswith("@@FONT"):
        return "heading"
    return "text"


def is_continuation(s: str) -> bool:
    """Indented wrapped line of a multi-line link item (may legitimately empty)."""
    return s.startswith("  ") and bool(s.strip())


def resolve(base_file: Path, target: str) -> Path | None:
    if not target or re.match(r"^[a-z]+:", target, re.I) or target.startswith("/"):
        return None  # URLs / absolute device paths are not pack files
    return (base_file.parent / target.split("#", 1)[0]).resolve()


def link_targets(root) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for el in root.iter():
        for attr in LINK_ATTRS:
            v = el.get(attr)
            if v:
                out.append((f"<{local(el.tag)} {attr}>", unmask(v)))
        if local(el.tag) == "LINE":
            for m in IMG_SRC_RE.finditer(line_text(el)):
                out.append(("@@IMG src", m.group(1)))
    return out


def font_cmaps(pack: Path) -> dict[str, set[int]] | None:
    try:
        from fontTools.ttLib import TTFont  # type: ignore
    except ImportError:
        return None
    cmaps: dict[str, set[int]] = {}
    for f in sorted((pack / "fonts").glob("*.PST")):
        try:
            cmaps[f.name] = set(TTFont(f, fontNumber=0, lazy=True).getBestCmap())
        except Exception:  # noqa: BLE001 - encrypted stock fonts are not inspectable
            cmaps[f.name] = set()
    return cmaps


TEXT_VALUE_RE = re.compile(r"""<TEXT\s+id="([^"]+)"\s+value=(["'])(.*?)\2""")
# Values Ukrainian deliberately keeps in English although Russian changes them.
KEEP_ENGLISH_VALUES = {"OK", "PocketStation®/"}


def sibling_packs(base: Path) -> list[Path]:
    root = base.parent
    return [d for d in sorted(root.iterdir()) if d.is_dir() and d != base and (d / "script").is_dir()] \
        if root.is_dir() else []


def lint_kept_english(base: Path, pack: Path, report: Report) -> None:
    """TR003: short UI words are never machine-translated, so 'To', 'On', 'All' once
    stayed English. Anything the Russian pack next to base localises must be
    localised here too (Japanese differs everywhere, so it is no guide)."""
    def values(path: Path) -> dict[str, str]:
        if not path.exists():
            return {}
        return {m.group(1): m.group(3) for m in TEXT_VALUE_RE.finditer(path.read_text("utf-8", "replace"))}

    others = [o for o in sibling_packs(base) if o.name == "rus"]
    if not others or pack.resolve() == (others[0]).resolve():
        return
    for bpath in sorted((base / "script").rglob("*.xml")):
        rel = bpath.relative_to(base)
        eng, mine = values(bpath), values(pack / rel)
        theirs = [values(o / rel) for o in others]
        for key, text in eng.items():
            if mine.get(key) != text or text in KEEP_ENGLISH_VALUES or not re.search(r"[A-Za-z]{2,}", text):
                continue
            if any(t.get(key, text) != text for t in theirs):
                report.warn("TR003", f"{rel.relative_to('script')}:{key}", f"still English {text!r} (Russian localises it)")


def picture_shape(path: Path) -> tuple[str, int, int] | None:
    """(format, width, height) from a PNG IHDR or a TIM2 picture header."""
    head = path.read_bytes()[:64]
    if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
        return "png", int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    if head[:4] == b"TIM2" and len(head) >= 64:
        return "tim2", int.from_bytes(head[16 + 36:16 + 38], "little"), int.from_bytes(head[16 + 38:16 + 40], "little")
    return None


def lint_images(base: Path, pack: Path, report: Report) -> int:
    """IMG checks. The localised set is what other packs next to base (rus, ger, …)
    change compared with English, so no list has to be kept by hand."""
    others = sibling_packs(base)
    pictures = sorted(p.relative_to(base) for p in base.rglob("*") if p.suffix.lower() in IMG_SUFFIXES)
    checked = 0
    for rel in pictures:
        where, mine, eng = str(rel), pack / rel, base / rel
        if not mine.exists():
            continue
        checked += 1
        want, got = picture_shape(eng), picture_shape(mine)
        if want and got != want:
            report.error("IMG002", where, f"{got} but English is {want}")
        localised = any((o / rel).exists() and (o / rel).read_bytes() != eng.read_bytes() for o in others)
        if localised and where not in IMG_KEEP_ENGLISH and mine.read_bytes() == eng.read_bytes():
            report.warn("IMG001", where, "still the English picture (other packs localise it); "
                        "run scripts/helper/render-ukrainian-images.py")
    return checked


def lint(base: Path, pack: Path, report: Report, *, check_font: bool = True) -> dict[str, int]:
    base_script, pack_script = base / "script", pack / "script"
    base_files = sorted(p.relative_to(base_script) for p in base_script.rglob("*.xml"))
    pack_files = {
        p.relative_to(pack_script) for p in pack_script.rglob("*.xml") if not p.name.startswith("._")
    }

    # Entities English relies on are legitimate PSBBN runtime substitutions.
    allowed: set[str] = set()
    for rel in base_files:
        txt = (base_script / rel).read_text("utf-8", errors="replace")
        allowed |= {n for n in CUSTOM_ENTITY_RE.findall(txt) if n not in XML_STD_ENTITIES}

    used_chars: Counter = Counter()
    english_chars: set[str] = set()
    char_where: dict[str, str] = {}
    untranslated = 0
    stats = Counter(files=len(base_files))

    for rel in sorted(pack_files - set(base_files)):
        report.warn("FILE002", str(rel), "not in English base (extra file)")
    # macOS metadata (tar without COPYFILE_DISABLE=1) must never reach the PS2.
    for junk in sorted(pack.rglob("*")):
        if junk.name.startswith("._") or junk.name in (".DS_Store", "Thumbs.db"):
            report.error("FILE003", str(junk.relative_to(pack)), "OS metadata file in pack")

    for rel in base_files:
        where = str(rel)
        bpath, ppath = base_script / rel, pack_script / rel
        if not ppath.exists():
            report.error("FILE001", where, "missing (exists in English)")
            continue
        try:
            broot = parse_psbbn_xml(bpath, allowed)
        except Exception as exc:  # noqa: BLE001
            report.warn("BASE", where, f"English base does not parse: {exc}")
            continue
        for e in broot.iter():
            for t in [line_text(e)] if local(e.tag) == "LINE" else []:
                english_chars.update(visible_text(t))
            for attr in TEXT_ATTRS:
                if e.get(attr):
                    english_chars.update(visible_text(unmask(e.get(attr))))
        try:
            proot = parse_psbbn_xml(ppath, allowed)
        except UnicodeDecodeError as exc:
            report.error("XML002", where, f"not valid UTF-8: {exc}")
            continue
        except Exception as exc:  # noqa: BLE001
            report.error("XML001", where, f"parse error: {exc}")
            continue
        stats["parsed"] += 1

        bel = [e for e in broot.iter() if local(e.tag) != "LINE"]
        pel = [e for e in proot.iter() if local(e.tag) != "LINE"]
        if [local(e.tag) for e in bel] != [local(e.tag) for e in pel]:
            report.error("STR001", where, "element structure differs from English")
        else:
            for be, pe in zip(bel, pel):
                tag = local(be.tag)
                for attr in sorted(set(be.attrib) | set(pe.attrib)):
                    bv, pv = be.get(attr), pe.get(attr)
                    if bv == pv:
                        if attr in TEXT_ATTRS and bv and WORD_RE.search(bv) and not CYR_RE.search(bv) \
                                and not CJK_RE.search(bv) and len(WORD_RE.findall(bv)) >= 2:
                            untranslated += 1
                        continue
                    # <TEXTAREA value="4;3;3;…"> is per-item line heights for
                    # link lists, not text.
                    structural_value = tag == "TEXTAREA" and attr == "value"
                    if structural_value:
                        report.error("ATTR001", where, f"<TEXTAREA value> (item heights) must stay {bv!r}, got {pv!r}")
                    elif bv is None or pv is None:
                        if attr in LAYOUT_ATTRS:
                            report.warn("ATTR002", where, f"<{tag} {attr}> added/removed (layout tweak)")
                        else:
                            report.error("ATTR003", where, f"<{tag}> attribute {attr!r} added/removed")
                    elif attr in TEXT_ATTRS:
                        problem = placeholder_problem(unmask(bv), unmask(pv))
                        if problem:
                            report.error("PH001", where, f"<{tag} {attr}> {problem}: {unmask(pv)[:60]!r}")
                    elif attr in LAYOUT_ATTRS:
                        report.warn("ATTR002", where, f"<{tag} {attr}> {bv!r} → {pv!r} (layout tweak)")
                    else:
                        report.error("ATTR001", where, f"<{tag} {attr}> must stay {bv!r}, got {pv!r}")

        # Link targets: anything English can reach, the pack must reach too.
        for kind, target in link_targets(proot):
            p_t, b_t = resolve(ppath, target), resolve(bpath, target)
            if p_t is None:
                continue
            stats["links"] += 1
            b_rel = b_t.relative_to(base.resolve()) if b_t and str(b_t).startswith(str(base.resolve())) else None
            if b_t is not None and b_t.exists() and not p_t.exists():
                report.error("LINK001", where, f"{kind} {target!r} is missing from the pack ({b_rel})")

        # Textareas: link lists, fixed boxes, placeholders.
        btas = [e for e in broot.iter() if local(e.tag) == "TEXTAREA"]
        ptas = [e for e in proot.iter() if local(e.tag) == "TEXTAREA"]
        for bta, pta in zip(btas, ptas):
            blines = [line_text(e) for e in bta if local(e.tag) == "LINE"]
            plines = [line_text(e) for e in pta if local(e.tag) == "LINE"]
            kind = textarea_kind(broot, bta)
            if kind == "links":
                stats["link_textareas"] += 1
                if len(blines) != len(plines):
                    report.error(
                        "LINK002", where,
                        f"link list has {len(plines)} <LINE>s, English has {len(blines)}; "
                        f"ln_N links would open the wrong page",
                    )
                else:
                    for i, (b, p) in enumerate(zip(blines, plines), 1):
                        if b.strip() and not p.strip() and not is_continuation(b):
                            report.error("LINK003", where, f"link line {i} is empty (English: {b.strip()[:40]!r})")
                        if line_shape(b) != line_shape(p):
                            report.error(
                                "LINK004", where,
                                f"line {i} is {line_shape(p)} but English is {line_shape(b)}; "
                                f"item boundaries would shift",
                            )
            # A box is fixed if the *pack* still has no scrollbar.
            if kind == "links" or pta.get("scrollbar", bta.get("scrollbar")) == "false":
                vis = pta.get("visible") or bta.get("visible")
                if vis and vis.isdigit() and len(plines) > int(vis) and len(blines) <= int(vis):
                    report.error(
                        "FIT001", where,
                        f'{len(plines)} lines in a fixed box with visible="{vis}" '
                        f"(English: {len(blines)}) — text will be cut off",
                    )
                bw = max((len(visible_text(x).strip()) for x in blines), default=0)
                bound = bw * WIDTH_SLACK
                try:  # estimated box capacity: width px / average glyph width
                    bound = max(bound, float(bta.get("width")) / (float(bta.get("fontsize", "15")) * 0.49))
                except (TypeError, ValueError):
                    pass
                for i, p in enumerate(plines, 1):
                    pw = len(visible_text(p).strip())
                    if bw and pw > bound and pw - bw > 4:
                        report.warn("FIT002", where, f"line {i} is {pw} chars (box fits ~{bound:.0f}, English max {bw}): {p.strip()[:50]!r}")
            problem = placeholder_problem("\n".join(blines), "\n".join(plines))
            if problem:
                report.error("PH002", where, f"textarea placeholders: {problem}")

        # Text-level checks over everything the player can see.
        texts: list[str] = []
        for e in proot.iter():
            if local(e.tag) == "LINE":
                texts.append(line_text(e))
            for attr in TEXT_ATTRS:
                if e.get(attr):
                    texts.append(unmask(e.get(attr)))
        for t in texts:
            m = LEAK_RE.search(t)
            if m:
                report.error("LEAK001", where, f"MT debris {m.group(0)!r} in {t[:60]!r}")
            run = english_run(t)
            if run and CYR_RE.search(t):
                report.error("TR002", where, f"partly untranslated: {run[:50]!r} in {t[:70]!r}")
            for ch in visible_text(t):
                if ord(ch) > 0x7E:
                    used_chars[ch] += 1
                    char_where.setdefault(ch, where)

    stats["pictures"] = lint_images(base, pack, report)
    lint_kept_english(base, pack, report)

    if untranslated:
        report.warn("TR001", "pack", f"{untranslated} text attributes still identical to English (brands are fine)")

    if check_font:
        cmaps = font_cmaps(pack)
        if cmaps is None:
            report.warn("FONT000", "fonts", "fontTools not installed; glyph coverage not checked (pip install fonttools)")
        elif "SGR_SCE.PST" not in cmaps:
            report.error("FONT002", "fonts", "fonts/SGR_SCE.PST missing (eng/rus packs ship it)")
        elif not cmaps["SGR_SCE.PST"]:
            report.error("FONT003", "fonts/SGR_SCE.PST", "not a readable TTF (encrypted stock font?)")
        else:
            cmap = cmaps["SGR_SCE.PST"]
            # CJK is drawn by the console's stock Japanese fonts, not SGR_SCE.
            missing = sorted(
                (c for c in used_chars if ord(c) not in cmap and not CJK_RE.match(c)
                 and not ("\u3000" <= c <= "\u303f") and not ("\uff00" <= c <= "\uffef")),
                key=lambda c: -used_chars[c],
            )
            for c in missing:
                msg = f"no glyph for {c!r} U+{ord(c):04X} (used {used_chars[c]}×, e.g. {char_where[c]})"
                if c in english_chars:
                    # English shows it too, so a stock fallback font may draw it.
                    report.warn("FONT004", "fonts/SGR_SCE.PST", msg + " — also used by English")
                else:
                    report.error("FONT001", "fonts/SGR_SCE.PST", msg)
            stats["glyphs_checked"] = len(used_chars)
    return stats


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", nargs="?", default=str(DEFAULT_PACK), help="pack dir or .tar.gz")
    ap.add_argument("--base", default=str(DEFAULT_BASE), help="English pack dir (contains script/)")
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    ap.add_argument("--no-font", action="store_true", help="skip glyph coverage check")
    ap.add_argument("--limit", type=int, default=8, help="examples shown per check")
    args = ap.parse_args()

    base = Path(args.base)
    if not (base / "script").is_dir():
        print(f"[X] English base not found: {base} (run setup-translation-workspace.sh)", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        pack = open_pack(args.pack, Path(tmp))
        report = Report()
        stats = lint(base.resolve(), pack.resolve(), report, check_font=not args.no_font)
        report.print(args.limit)
        print(
            f"\nLinted {stats['files']} scene files ({stats['parsed']} parsed), "
            f"{stats['links']} link targets, {stats['link_textareas']} link lists, "
            f"{stats.get('glyphs_checked', 0)} distinct non-ASCII glyphs, {stats.get('pictures', 0)} pictures."
        )
        print(f"Result: {report.n_errors} error(s), {report.n_warnings} warning(s).")
        failed = report.n_errors > 0 or (args.strict and report.n_warnings > 0)
        print("[X] Language pack lint FAILED" if failed else "[✓] Language pack lint passed")
        return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
