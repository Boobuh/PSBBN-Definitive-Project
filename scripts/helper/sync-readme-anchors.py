#!/usr/bin/env python3
"""
Make in-page links of a translated README independent of the translation.

GitHub derives heading anchors from heading text, so translating a heading
silently breaks every "#…" link to it (README-PT-BR/README-SPA show this).
This tool, for a README-<LANG>.md with the same heading structure as
README.md:

  1. puts <a name="<english-slug>"></a> before every heading (the slug
     README.md's matching heading has), and
  2. rewrites each section's in-page links to the English slugs README.md's
     same section uses, in order.

After that, #installation-guide works in every language no matter how the
heading is worded, and links can be checked mechanically
(lint-installer-lang.py).

Usage:
  sync-readme-anchors.py README-UKR.md            # rewrite in place
  sync-readme-anchors.py README-UKR.md --check    # exit 1 if changes needed
"""

from __future__ import annotations

import argparse
import difflib
import importlib.util
import re
import sys
from collections import Counter
from pathlib import Path

HELPER = Path(__file__).resolve().parent
ROOT = HELPER.parents[1]
_spec = importlib.util.spec_from_file_location("lint_installer_lang", HELPER / "lint-installer-lang.py")
_lint = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_lint)

ANCHOR_LINE_RE = re.compile(r'^<a name="[^"]*"></a>$')
LINK_RE = re.compile(r'(\]\(#)([^)\s]+)(\))|(href="#)([^"]+)(")')


def split_sections(text: str) -> list[list]:
    """[[heading_line, [body lines]]]; section 0 is the preamble."""
    secs: list[list] = [["", []]]
    in_code = False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            in_code = not in_code
        if not in_code and re.match(r"^#{1,6}\s+\S", line):
            secs.append([line, []])
        else:
            secs[-1][1].append(line)
    return secs


def english_slugs(secs: list[list]) -> list[str]:
    seen: Counter = Counter()
    out = [""]
    for heading, _ in secs[1:]:
        slug = _lint.github_slug(re.sub(r"^#{1,6}\s+", "", heading).rstrip("# "))
        out.append(slug if not seen[slug] else f"{slug}-{seen[slug]}")
        seen[slug] += 1
    return out


def links(lines: list[str]) -> list[str]:
    out = []
    for line in lines:
        for m in LINK_RE.finditer(line):
            out.append(m.group(2) or m.group(5))
    return out


def sync(text: str, eng: str) -> tuple[str, list[str]]:
    problems: list[str] = []
    esecs, tsecs = split_sections(eng), split_sections(text)
    elev = [len(h) - len(h.lstrip("#")) for h, _ in esecs[1:]]
    tlev = [len(h) - len(h.lstrip("#")) for h, _ in tsecs[1:]]
    if elev != tlev:
        return text, [f"heading structure differs from README.md ({len(tlev)} vs {len(elev)}); fix headings first"]
    slugs = english_slugs(esecs)
    tslugs = english_slugs(tsecs)  # slugs GitHub derives from *translated* headings
    by_translated = {t: e for t, e in zip(tslugs, slugs) if t}
    known = set(slugs) | set(re.findall(r'<a\s+(?:name|id)="([^"]+)"', eng))
    lower = {k.lower(): k for k in known}

    def resolve(target: str) -> str | None:
        if target in known:
            return target
        if target in by_translated:
            return by_translated[target]
        return lower.get(target.lower())

    out: list[str] = []
    for i, ((eh, ebody), (th, tbody)) in enumerate(zip(esecs, tsecs)):
        # Drop our own anchor lines (re-added below) so the tool is idempotent.
        while tbody and ANCHOR_LINE_RE.match(tbody[-1].strip()):
            tbody = tbody[:-1]
        while tbody and not tbody[-1].strip() and len(tbody) > 1 and ANCHOR_LINE_RE.match(tbody[-2].strip()):
            tbody = tbody[:-2]
        if i > 0:
            out.append(f'<a name="{slugs[i]}"></a>')
            out.append(th)
        targets = links(ebody + [eh])
        mine = links(tbody + [th])
        if len(targets) != len(mine):
            # Translation added/dropped links: resolve each by meaning instead.
            problems.append(
                f"section {i} ({eh.strip()[:50]!r}): {len(mine)} in-page links, README.md has {len(targets)} "
                f"(missing: {sorted(set(targets) - {resolve(t) for t in mine})[:6]})"
            )

            # Align the two link sequences; inside a same-length "replace" block
            # map positionally, so translated slugs still reach the English one.
            resolved = [resolve(t) or t for t in mine]
            mapping: dict[int, str] = {}
            sm = difflib.SequenceMatcher(a=resolved, b=targets, autojunk=False)
            for tag, a0, a1, b0, b1 in sm.get_opcodes():
                if tag == "equal" or (tag == "replace" and a1 - a0 == b1 - b0):
                    for k in range(a1 - a0):
                        mapping[a0 + k] = targets[b0 + k]
            counter = iter(range(len(mine)))

            def repl_meaning(m: re.Match) -> str:
                old = m.group(2) or m.group(5)
                idx = next(counter)
                new = mapping.get(idx) or resolve(old) or old
                if m.group(1):
                    return f"{m.group(1)}{new}{m.group(3)}"
                return f"{m.group(4)}{new}{m.group(6)}"

            out.extend(LINK_RE.sub(repl_meaning, line) for line in tbody)
            continue
        it = iter(targets)

        def repl(m: re.Match) -> str:
            new = next(it)
            if m.group(1):
                return f"{m.group(1)}{new}{m.group(3)}"
            return f"{m.group(4)}{new}{m.group(6)}"

        out.extend(LINK_RE.sub(repl, line) for line in tbody)
    return "\n".join(out), problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("readme")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    path = Path(args.readme)
    if not path.is_absolute():
        path = ROOT / path
    text = path.read_text(encoding="utf-8")
    eng = (ROOT / "README.md").read_text(encoding="utf-8")
    new, problems = sync(text, eng)
    for p in problems:
        print(f"[!] {p}")
    if args.check:
        changed = new != text
        print("[X] README anchors out of sync" if changed or problems else "[✓] README anchors in sync")
        return 1 if changed or problems else 0
    if new != text:
        path.write_text(new, encoding="utf-8")
        print(f"[✓] Updated {path.name}")
    else:
        print(f"[✓] {path.name} already in sync")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
