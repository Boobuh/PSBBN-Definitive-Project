#!/usr/bin/env python3
"""
Lint installer-side localisation files against their English originals.

Checks (all relative to the English source CosmicScale maintains):
  TXT   scripts/assets/lang/<lang>.txt: same keys in the same order as eng.txt,
        no empty values, no "..." truncation English does not have
  CHG   changelog_{main,patch}_<lang>.txt: same line layout as English
  PS1   PSBBN-Launcher-For-Windows.ps1: <lang> block has exactly the eng keys,
        the locale switch maps to <lang>, file keeps upstream encoding (BOM, LF)
  MD    README-<LANG>.md: every in-page #anchor resolves (GitHub slug rules),
        images and external links match README.md, same heading structure
  URL   every https://…/PSBBN-Definitive-Project#anchor in <lang>.txt exists
        in README.md (installers link to the English README, like rus.txt)
  ENC   UTF-8, no BOM (except the .ps1, which upstream ships with one), LF only
  TXT0  no zero-width / replacement characters, no MT debris (XYZ…XYZ, __PH0__)

Usage:
  lint-installer-lang.py                 # ukr (default)
  lint-installer-lang.py --lang rus      # any language
  lint-installer-lang.py --readme README-UKR.md

Exit status: 0 clean, 1 errors.
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LANG_DIR = ROOT / "scripts" / "assets" / "lang"
PS1 = ROOT / "scripts" / "PSBBN-Launcher-For-Windows.ps1"

KEY_RE = re.compile(r"^([A-Z0-9_]+)=(.*)$")
INVISIBLE_RE = re.compile(r"[\u200b\u200c\u200d\u2060\ufeff\ufffd]")
LEAK_RE = re.compile(r"XYZ\w*XYZ|__PH\d+__|MYMEMORY WARNING", re.I)
README_URL_RE = re.compile(r"https://github\.com/CosmicScale/PSBBN-Definitive-Project/?#([\w%-]+)")
VAR_RE = re.compile(r"\$\{?\w+\}?|%[sd]")


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, code: str, where: str, msg: str) -> None:
        self.errors.append(f"ERROR {code} {where}: {msg}")

    def warn(self, code: str, where: str, msg: str) -> None:
        self.warnings.append(f"WARN  {code} {where}: {msg}")


def read_kv(path: Path) -> list[tuple[str, str]]:
    out = []
    for line in path.read_text(encoding="utf-8").split("\n"):
        m = KEY_RE.match(line)
        if m:
            out.append((m.group(1), m.group(2)))
    return out


def check_encoding(path: Path, report: Report, *, bom: bool = False, scan_text: bool = True) -> str:
    raw = path.read_bytes()
    where = path.relative_to(ROOT).as_posix() if ROOT in path.resolve().parents else str(path)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        report.error("ENC", where, f"not UTF-8: {exc}")
        return raw.decode("utf-8", errors="replace")
    if raw.startswith(b"\xef\xbb\xbf") != bom:
        report.error("ENC", where, "UTF-8 BOM " + ("missing (upstream has one)" if bom else "present (upstream has none)"))
    if b"\r\n" in raw:
        report.error("ENC", where, "CRLF line endings (upstream uses LF)")
    body = text[1:] if bom and text.startswith("\ufeff") else text
    if not scan_text:
        return body
    for i, line in enumerate(body.split("\n"), 1):
        m = INVISIBLE_RE.search(line)
        if m:
            report.error("TXT0", f"{where}:{i}", f"invisible/replacement char U+{ord(m.group(0)):04X}")
        m = LEAK_RE.search(line)
        if m:
            report.error("TXT0", f"{where}:{i}", f"MT debris {m.group(0)!r}")
    return body


def github_slug(heading: str) -> str:
    """GitHub's heading anchor: lowercase, drop punctuation, spaces → '-'."""
    text = re.sub(r"<[^>]+>", "", heading)  # inline HTML
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)  # links/images → text
    text = text.replace("`", "").strip().lower()
    out = []
    for ch in text:
        cat = unicodedata.category(ch)
        if ch in "-_" or ch == " " or cat[0] in ("L", "N") or cat == "Mn":
            out.append("-" if ch == " " else ch)
    return "".join(out)


def md_anchors(text: str) -> set[str]:
    anchors: set[str] = set()
    seen: Counter = Counter()
    in_code = False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if m:
            slug = github_slug(m.group(2))
            anchors.add(slug if not seen[slug] else f"{slug}-{seen[slug]}")
            seen[slug] += 1
    anchors |= set(re.findall(r'<a\s+(?:name|id)="([^"]+)"', text))
    return anchors


def md_structure(text: str) -> list[int]:
    levels, in_code = [], False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        m = None if in_code else re.match(r"^(#{1,6})\s+\S", line)
        if m:
            levels.append(len(m.group(1)))
    return levels


def md_links(text: str) -> tuple[Counter, Counter, list[str]]:
    images = Counter(re.findall(r"!\[[^\]]*\]\(([^)\s]+)", text))
    images += Counter(re.findall(r'<img[^>]*\ssrc="([^"]+)"', text))
    external = Counter(
        u for u in re.findall(r"\]\((https?://[^)\s]+)\)", text) + re.findall(r'href="(https?://[^"]+)"', text)
        if not re.search(r"\.(png|jpe?g|gif|webp)$", u, re.I)
    )
    internal = re.findall(r"\]\(#([^)\s]+)\)", text) + re.findall(r'href="#([^"]+)"', text)
    return images, external, internal


def lint_txt(lang: str, report: Report, readme_anchors: set[str]) -> None:
    eng_p, loc_p = LANG_DIR / "eng.txt", LANG_DIR / f"{lang}.txt"
    if not loc_p.exists():
        report.error("TXT", loc_p.name, "missing")
        return
    check_encoding(loc_p, report)
    eng, loc = read_kv(eng_p), read_kv(loc_p)
    ek, lk = [k for k, _ in eng], [k for k, _ in loc]
    missing, extra = sorted(set(ek) - set(lk)), sorted(set(lk) - set(ek))
    if missing:
        report.error("TXT", loc_p.name, f"{len(missing)} key(s) missing vs eng.txt: {missing[:8]}")
    if extra:
        report.error("TXT", loc_p.name, f"{len(extra)} obsolete key(s) not in eng.txt: {extra[:8]}")
    if not missing and not extra and ek != lk:
        report.warn("TXT", loc_p.name, "keys not in eng.txt order (harder to diff on updates)")
    ev, lv = dict(eng), dict(loc)
    for k in ek:
        if k not in lv:
            continue
        e, v = ev[k], lv[k]
        if e.strip() and not v.strip():
            report.error("TXT", f"{loc_p.name}:{k}", "empty translation")
        if v.rstrip().endswith(("...", "…")) and not e.rstrip().endswith(("...", "…")):
            report.error("TXT", f"{loc_p.name}:{k}", f"looks truncated: {v[-40:]!r}")
        if Counter(VAR_RE.findall(e)) != Counter(VAR_RE.findall(v)):
            report.error("TXT", f"{loc_p.name}:{k}", f"variables {VAR_RE.findall(e)} → {VAR_RE.findall(v)}")
        for anchor in README_URL_RE.findall(v):
            if anchor not in readme_anchors:
                report.error("URL", f"{loc_p.name}:{k}", f"README.md has no anchor #{anchor}")
        e_urls = set(re.findall(r"https?://\S+", e))
        v_urls = set(re.findall(r"https?://\S+", v))
        if e_urls != v_urls:
            report.error("URL", f"{loc_p.name}:{k}", f"URLs differ from English: {sorted(e_urls ^ v_urls)}")


def lint_changelogs(lang: str, report: Report) -> None:
    for kind in ("main", "patch"):
        e_p, l_p = LANG_DIR / f"changelog_{kind}_eng.txt", LANG_DIR / f"changelog_{kind}_{lang}.txt"
        if not l_p.exists():
            report.error("CHG", l_p.name, "missing")
            continue
        body = check_encoding(l_p, report)
        el, ll = e_p.read_text(encoding="utf-8").split("\n"), body.split("\n")
        if len(el) != len(ll):
            report.error("CHG", l_p.name, f"{len(ll)} lines, English has {len(el)}")
            continue
        for i, (a, b) in enumerate(zip(el, ll), 1):
            if bool(a.strip()) != bool(b.strip()):
                report.error("CHG", f"{l_p.name}:{i}", "blank/non-blank layout differs from English")
            elif a.lstrip().startswith("•") != b.lstrip().startswith("•"):
                report.error("CHG", f"{l_p.name}:{i}", "bullet differs from English")


def ps1_block(text: str, lang: str) -> dict[str, str] | None:
    m = re.search(r"\n(\s*)" + lang + r" = @\{\n(.*?)\n\1\}", text, re.S)
    if not m:
        return None
    return dict(re.findall(r'^\s*(\w+)\s*=\s*"(.*)"\s*$', m.group(2), re.M))


def lint_ps1(lang: str, report: Report) -> None:
    text = check_encoding(PS1, report, bom=True, scan_text=False)
    where = PS1.relative_to(ROOT).as_posix()
    # Text checks: errors for this language's block, warnings for the others.
    current = None
    for i, line in enumerate(text.split("\n"), 1):
        m = re.match(r"^\s{4}(\w{3}) = @\{", line)
        if m:
            current = m.group(1)
        bad = INVISIBLE_RE.search(line) or LEAK_RE.search(line)
        if bad:
            msg = f"invisible/replacement char or MT debris {bad.group(0)!r} (block {current})"
            (report.error if current == lang else report.warn)("TXT0", f"{where}:{i}", msg)
    eng, loc = ps1_block(text, "eng"), ps1_block(text, lang)
    if loc is None:
        report.error("PS1", where, f"no `{lang} = @{{…}}` string block")
        return
    if set(eng) != set(loc):
        report.error("PS1", where, f"{lang} keys differ from eng: {sorted(set(eng) ^ set(loc))}")
    for k, v in loc.items():
        if not v.strip() and eng.get(k, "").strip():
            report.error("PS1", f"{where}:{lang}.{k}", "empty string")
    prefix = {"ukr": "uk", "rus": "ru", "jpn": "ja"}.get(lang, lang[:2])
    if not re.search(r'"' + prefix + r'\*"\s*\{\s*\$winLang\s*=\s*"' + lang + '"', text):
        report.error("PS1", where, f'locale switch has no "{prefix}*" → "{lang}" mapping')


def lint_readme(readme: Path, report: Report) -> None:
    if not readme.exists():
        report.error("MD", readme.name, "missing")
        return
    body = check_encoding(readme, report)
    eng = (ROOT / "README.md").read_text(encoding="utf-8")
    anchors = md_anchors(body)
    imgs, ext, internal = md_links(body)
    e_imgs, e_ext, _ = md_links(eng)
    e_anchors = md_anchors(eng)
    _, _, e_internal = md_links(eng)
    e_broken = {a for a in e_internal if a not in e_anchors}
    broken = sorted({a for a in internal if a not in anchors})
    for a in broken:
        if a in e_broken:
            # Same dead link exists in README.md: fix it upstream, not here.
            report.warn("MD", readme.name, f"in-page link #{a} is broken in README.md too (inherited)")
        else:
            report.error("MD", readme.name, f"in-page link #{a} has no matching heading/anchor")
    # English section links (and README_URL_RE links from installer text) must
    # keep working in the translation, whatever the translated headings say.
    lost = sorted(e_anchors - anchors - set(re.findall(r'<a\s+(?:name|id)="([^"]+)"', eng)))
    if lost:
        report.error(
            "MD", readme.name,
            f"{len(lost)} English section anchor(s) missing (run sync-readme-anchors.py): {lost[:6]}",
        )
    spaced = [n for n, line in enumerate(body.split("\n"), 1) if re.search(r"\]\s+\((#|https?:)", line)]
    if spaced:
        report.error("MD", readme.name, f"'] (' breaks Markdown links on line(s) {spaced[:8]}")
    if set(imgs) != set(e_imgs):
        report.error("MD", readme.name, f"images differ from README.md: {sorted(set(imgs) ^ set(e_imgs))[:6]}")
    missing_ext = sorted(set(e_ext) - set(ext))
    if missing_ext:
        report.warn("MD", readme.name, f"{len(missing_ext)} external link(s) from README.md missing: {missing_ext[:5]}")
    # The language switcher legitimately links back to README.md.
    extra_ext = sorted(u for u in set(ext) - set(e_ext) if not re.search(r"/blob/main/README[-\w]*\.md$", u))
    if extra_ext:
        report.error("MD", readme.name, f"external link(s) not in README.md (MT debris?): {extra_ext[:5]}")
    es, ls = md_structure(eng), md_structure(body)
    if es != ls:
        report.error("MD", readme.name, f"heading structure differs from README.md ({len(ls)} vs {len(es)} headings)")


LOCALE_PREFIX = {"ukr": "uk", "rus": "ru", "jpn": "ja"}


def lint_wiring(lang: str, report: Report) -> None:
    """The language must be selectable everywhere Russian (bb31904) is."""
    scripts = ROOT / "scripts"
    patch = (ROOT / "PSBBN-Definitive-Patch.sh").read_text(encoding="utf-8")
    prefix = LOCALE_PREFIX.get(lang, lang[:2])
    if not re.search(r"^\s*" + prefix + r"\*\)\s*\n\s*LANG_FILE=\"" + lang + '"', patch, re.M):
        report.error("WIRE", "PSBBN-Definitive-Patch.sh", f'locale case has no {prefix}*) -> LANG_FILE="{lang}"')
    for path in (ROOT / "PSBBN-Definitive-Patch.sh", scripts / "PSBBN-Installer.sh"):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r'if \[\[ "\$lang" != "jpn".*\]\]; then', text):
            if f'"$lang" != "{lang}"' not in m.group(0):
                line = text.count("\n", 0, m.start()) + 1
                report.error("WIRE", f"{path.relative_to(ROOT)}:{line}", f"supported-language check resets {lang} to eng")
    want = {
        "PSBBN-Installer.sh": [rf'^\s*{lang}\)\s*\n\s*lang="{lang}"', rf"^\s*{lang}\) SIZE_NAME="],
        "HOSDMenu-Installer.sh": [rf'^\s*{lang}\)\s*\n\s*lang="{lang}"'],
        "Game-Installer.sh": [rf'^\s*{lang}\)\s*\n\s*OPL_LANG="'],
        "Extras.sh": [rf'lang="{lang}"\s*\n\s*OPL_LANG="', rf'^\s*{lang}\) SIZE_NAME="'],
    }
    for name, patterns in want.items():
        text = (scripts / name).read_text(encoding="utf-8")
        for pat in patterns:
            if not re.search(pat, text, re.M):
                report.error("WIRE", f"scripts/{name}", f"no {lang} branch matching /{pat}/")
    for name in ("Game-Installer.sh", "Extras.sh"):
        text = (scripts / name).read_text(encoding="utf-8")
        for m in re.finditer(rf'(?:^\s*{lang}\)|lang="{lang}")\s*\n\s*OPL_LANG="([^"]+)"', text, re.M):
            lng = ROOT / "scripts" / "assets" / "OPL" / "LNG" / f"lang_{m.group(1)}.lng"
            if not lng.exists():
                report.error("WIRE", f"scripts/{name}", f"OPL_LANG={m.group(1)} but {lng.relative_to(ROOT)} is missing")
    # The language's display name key: every language file must define it.
    menu_key = None
    m = re.search(rf'lang="{lang}"(?:\s*\n\s*\w+="[^"]*")*\s*\n\s*LANG_DISPLAY="\$\{{UI_TEXT\[(\w+)\]\}}"',
                  (scripts / "Extras.sh").read_text(encoding="utf-8"))
    if m:
        menu_key = m.group(1)
        if menu_key not in (scripts / "Extras.sh").read_text(encoding="utf-8").split("LANG_DISPLAY", 1)[0]:
            report.error("WIRE", "scripts/Extras.sh", f"{menu_key} is never printed in the language menu")
        for txt in sorted(LANG_DIR.glob("[a-z][a-z][a-z].txt")):
            if not re.search(rf"^{menu_key}=\S", txt.read_text(encoding="utf-8"), re.M):
                report.error("WIRE", txt.name, f"missing {menu_key} (name of the {lang} language)")
    if not (ROOT / "scripts" / "assets" / "POPStarter" / lang / "man.xml").exists():
        report.warn("WIRE", f"scripts/assets/POPStarter/{lang}", "no POPStarter man.xml for this language")
    for tm2 in (ROOT / "scripts" / "assets" / "POPStarter" / lang).glob("*.TM2"):
        report.error("WIRE", str(tm2.relative_to(ROOT)), "POPStarter IGR textures were removed upstream (336c162)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lang", default="ukr")
    ap.add_argument("--readme", default=None, help="README to check (default README-<LANG>.md for ukr)")
    ap.add_argument("--skip", action="append", default=[], choices=["txt", "chg", "ps1", "md", "wire"])
    args = ap.parse_args()

    report = Report()
    readme_anchors = md_anchors((ROOT / "README.md").read_text(encoding="utf-8"))
    if "txt" not in args.skip:
        lint_txt(args.lang, report, readme_anchors)
    if "chg" not in args.skip:
        lint_changelogs(args.lang, report)
    if "ps1" not in args.skip:
        lint_ps1(args.lang, report)
    if "wire" not in args.skip:
        lint_wiring(args.lang, report)
    readme = args.readme or (f"README-{args.lang.upper()}.md" if args.lang == "ukr" else None)
    if readme and "md" not in args.skip:
        lint_readme(ROOT / readme, report)

    for line in report.errors + report.warnings:
        print(line)
    print(f"Result: {len(report.errors)} error(s), {len(report.warnings)} warning(s).")
    print("[X] Installer localisation lint FAILED" if report.errors else "[✓] Installer localisation lint passed")
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
