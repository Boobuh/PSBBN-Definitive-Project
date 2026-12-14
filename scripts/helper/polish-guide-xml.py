#!/usr/bin/env python3
"""
Polish PSBBN user-guide / feega-guide XML for Ukrainian.

Line-by-line machine translation leaves broken mid-sentence wraps and
awkward grammar. This script:

  1. Reads English baseline TEXTAREA <LINE> blocks
  2. Joins them into full paragraphs (blank / @@IMG boundaries)
  3. Translates each paragraph as a whole (Google-first via translate-psbbn-xml)
  4. Applies small terminology fixes
  5. Rewraps to ~EN line length so PSBBN does not shrink/cut guide text
  6. Writes Ukrainian scene XML + caches paragraph glossary

Usage:
  ./scripts/helper/polish-guide-xml.py              # dry-run counts
  ./scripts/helper/polish-guide-xml.py --apply       # write XML
  ./scripts/helper/polish-guide-xml.py --apply --rebuild
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EN_SCRIPT = (
    ROOT
    / "translations"
    / "PSBBN-Definitive-Project-Language-Packs"
    / "eng"
    / "script"
)
UA_SCRIPT = ROOT / "translations" / "PSBBN_Ukrainian" / "opt0" / "bn" / "script"
PARA_GLOSSARY = ROOT / "scripts" / "helper" / "ukrainian-guide-paragraphs.json"
LINE_RE = re.compile(r"(<LINE[^>]*>)(.*?)(</LINE>)", re.DOTALL)
TEXTAREA_RE = re.compile(
    r"(<TEXTAREA\b[^>]*>)(.*?)(</TEXTAREA>)", re.DOTALL | re.IGNORECASE
)
FONT_RE = re.compile(r"^(@@FONT\b[^@]*@@)(.*)$")
MAX_WIDTH = 52
GUIDE_SUBDIRS = ("guide", "feegaguide")


def _load_translate_mod():
    path = ROOT / "scripts" / "helper" / "translate-psbbn-xml.py"
    spec = importlib.util.spec_from_file_location("translate_psbbn_xml", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TR = _load_translate_mod()


# Post-MT terminology / grammar fixes (applied after paragraph translate).
TERM_FIXES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bперсонаж(?:ів|і|я|ем|у)?\b", re.I), "символ"),
    (re.compile(r"\bхарактер(?:ів|и|у|ом)?\b", re.I), "символ"),
    (re.compile(r"кнопку ПУСК\b"), "кнопку START"),
    (re.compile(r"кнопку СТАРТ\b"), "кнопку START"),
    (re.compile(r"кнопку ВИБІР\b"), "кнопку SELECT"),
    (re.compile(r"кнопку ВИБРАТИ\b"), "кнопку SELECT"),
    (re.compile(r"\bроутер\b", re.I), "маршрутизатор"),
    (re.compile(r"на екран \(екранна"), "на екрані (екранна"),
    (re.compile(r"екранна клавіатура\."), "екранну клавіатуру."),
    (re.compile(r"\. коли\b"), ". Коли"),
    (re.compile(r"\. якщо\b"), ". Якщо"),
    (re.compile(r"\. щоб\b"), ". Щоб"),
    (re.compile(r"\. виберіть\b"), ". Виберіть"),
    (re.compile(r"\. натисніть\b"), ". Натисніть"),
]


def apply_term_fixes(text: str) -> str:
    out = text
    for pat, repl in TERM_FIXES:
        out = pat.sub(repl, out)
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r" +([,.;:!?])", r"\1", out)
    return out.strip()


def is_structural(line: str) -> bool:
    s = line.strip()
    return (not s) or s.startswith("@@IMG")


def split_font_prefix(line: str) -> tuple[str, str]:
    m = FONT_RE.match(line)
    if m:
        return m.group(1), m.group(2)
    return "", line


def extract_line_bodies(textarea_inner: str) -> list[str]:
    return [m.group(2) for m in LINE_RE.finditer(textarea_inner)]


def segment_paragraphs(lines: list[str]) -> list[tuple[str, str, str]]:
    """Return list of ('struct'|'text', font_prefix, body)."""
    out: list[tuple[str, str, str]] = []
    buf: list[str] = []
    prefix = ""

    def flush() -> None:
        nonlocal buf, prefix
        if not buf and not prefix:
            return
        body = " ".join(x.strip() for x in buf if x.strip())
        body = re.sub(r"\s+", " ", body).strip()
        out.append(("text", prefix, body))
        buf = []
        prefix = ""

    def starts_block(s: str) -> bool:
        t = s.lstrip()
        return t.startswith("・") or t.startswith("◆") or t.startswith("【")

    for raw in lines:
        if is_structural(raw):
            flush()
            out.append(("struct", "", raw))
            continue
        fp, rest = split_font_prefix(raw)
        if fp:
            # FONT marker starts a new visual block (e.g. 【Tips】 heading).
            flush()
            prefix = fp
            if rest.strip():
                buf.append(rest)
            # Heading-only FONT lines flush immediately so following bullets
            # do not glue onto 【Поради】 / 【Note】.
            if rest.strip().startswith("【") or len(rest.strip()) <= 24:
                flush()
            continue
        if not raw.strip():
            flush()
            continue
        # Bullet / section markers are their own paragraphs.
        if buf and starts_block(raw):
            flush()
        buf.append(raw)
    flush()
    return out


def wrap_paragraph(text: str, *, width: int = MAX_WIDTH) -> list[str]:
    text = text.strip()
    if not text:
        return [""]
    words = text.split()
    lines: list[str] = []
    cur = ""
    first = True
    cont_indent = "  " if (text.startswith("・") or text.startswith("◆")) else ""
    for w in words:
        candidate = w if not cur else f"{cur} {w}"
        limit = width if first else max(8, width - len(cont_indent))
        if len(candidate) <= limit:
            cur = candidate
            continue
        if cur:
            lines.append(cur if first else cont_indent + cur)
            first = False
        cur = w
    if cur:
        lines.append(cur if first else cont_indent + cur)
    return lines or [""]


def rebuild_textarea_inner(
    segments: list[tuple[str, str, str]],
    translations: dict[str, str],
    *,
    width: int = MAX_WIDTH,
) -> str:
    """Rebuild <LINE>…</LINE> sequence from EN segments + UA paragraph map."""
    parts: list[str] = []
    for kind, font_prefix, body in segments:
        if kind == "struct":
            parts.append(f"\t<LINE>{body}</LINE>")
            continue
        ua = apply_term_fixes(translations.get(body, body))
        if font_prefix:
            wrapped = wrap_paragraph(ua, width=width)
            if not ua:
                parts.append(f"\t<LINE>{font_prefix}</LINE>")
            else:
                parts.append(f"\t<LINE>{font_prefix}{wrapped[0]}</LINE>")
                for line in wrapped[1:]:
                    parts.append(f"\t<LINE>{line}</LINE>")
        else:
            for line in wrap_paragraph(ua, width=width):
                parts.append(f"\t<LINE>{line}</LINE>")
    # Leading newline keeps `<TEXTAREA…>\n\t<LINE>` like the English packs.
    return "\n" + "\n".join(parts) + "\n    "


def load_para_glossary() -> dict[str, str]:
    if PARA_GLOSSARY.exists():
        return json.loads(PARA_GLOSSARY.read_text(encoding="utf-8"))
    return {}


def save_para_glossary(glossary: dict[str, str]) -> None:
    ordered = dict(sorted(glossary.items(), key=lambda kv: kv[0].lower()))
    PARA_GLOSSARY.write_text(
        json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def collect_en_paragraphs() -> dict[Path, list[tuple[str, str, str]]]:
    mapping: dict[Path, list[tuple[str, str, str]]] = {}
    for sub in GUIDE_SUBDIRS:
        scene = EN_SCRIPT / sub / "scene"
        if not scene.is_dir():
            continue
        for path in sorted(scene.glob("*.xml")):
            content = path.read_text(encoding="utf-8", errors="replace")
            m = TEXTAREA_RE.search(content)
            if not m:
                continue
            mapping[path] = segment_paragraphs(extract_line_bodies(m.group(2)))
    return mapping


def translate_missing(paragraphs: list[str], glossary: dict[str, str], sleep: float) -> None:
    todo = [p for p in paragraphs if p and p not in glossary]
    total = len(todo)
    if total == 0:
        print("  nothing pending", flush=True)
        return
    started = time.monotonic()
    for i, src in enumerate(todo, 1):
        protected, tokens = TR.protect_placeholders(src)
        dst = TR.translate_remote(protected, src=TR.source_lang(src), dest="uk")
        restored = apply_term_fixes(TR.restore_placeholders(dst, tokens))
        glossary[src] = restored
        save_para_glossary(glossary)
        elapsed = time.monotonic() - started
        rate = i / elapsed if elapsed > 0 else 0
        rem = total - i
        eta = int(rem / rate) if rate > 0 else 0
        em, es = divmod(int(elapsed), 60)
        eta_m, eta_s = divmod(eta, 60)
        print(
            f"  [{i}/{total}] {100 * i / total:.1f}%"
            f" | elapsed {em}m{es:02d}s | ETA ~{eta_m}m{eta_s:02d}s",
            flush=True,
        )
        time.sleep(max(sleep, 0.25))


def apply_to_ua(
    file_map: dict[Path, list[tuple[str, str, str]]],
    glossary: dict[str, str],
    *,
    width: int = MAX_WIDTH,
) -> int:
    changed = 0
    for en_path, segments in file_map.items():
        rel = en_path.relative_to(EN_SCRIPT)
        ua_path = UA_SCRIPT / rel
        if not ua_path.exists():
            print(f"  skip missing UA: {rel}", flush=True)
            continue
        original = ua_path.read_text(encoding="utf-8", errors="replace")
        m = TEXTAREA_RE.search(original)
        if not m:
            print(f"  skip no TEXTAREA: {rel}", flush=True)
            continue
        needed = {body for kind, _, body in segments if kind == "text" and body}
        missing = [b for b in needed if b not in glossary]
        if missing:
            raise RuntimeError(f"{rel}: {len(missing)} paragraphs not in glossary")
        new_inner = rebuild_textarea_inner(segments, glossary, width=width)
        updated = original[: m.start(2)] + new_inner + original[m.end(2) :]
        if updated != original:
            ua_path.write_text(updated, encoding="utf-8")
            changed += 1
            print(f"  wrote {rel}", flush=True)
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Write polished UA guide XML")
    parser.add_argument(
        "--translate-only",
        action="store_true",
        help="Fill paragraph glossary from EN without writing XML",
    )
    parser.add_argument("--rebuild", action="store_true", help="Rebuild language-pak + bnupdate")
    parser.add_argument("--sleep", type=float, default=0.35, help="Delay between API calls")
    parser.add_argument(
        "--max-width",
        type=int,
        default=MAX_WIDTH,
        help="Soft wrap width for guide lines (default 52)",
    )
    args = parser.parse_args()

    if not EN_SCRIPT.is_dir():
        print(f"English pack missing: {EN_SCRIPT}", file=sys.stderr)
        return 1
    if not UA_SCRIPT.is_dir():
        print(f"Ukrainian workspace missing: {UA_SCRIPT}", file=sys.stderr)
        return 1

    file_map = collect_en_paragraphs()
    all_paras = sorted(
        {
            body
            for segs in file_map.values()
            for kind, _, body in segs
            if kind == "text" and body
        }
    )
    glossary = load_para_glossary()
    pending = [p for p in all_paras if p not in glossary]
    print(
        f"Guide scenes: {len(file_map)} | paragraphs: {len(all_paras)} "
        f"| cached: {len(all_paras) - len(pending)} | pending: {len(pending)}",
        flush=True,
    )

    if args.apply or args.translate_only or pending:
        if pending:
            print("Translating paragraphs…", flush=True)
            translate_missing(pending, glossary, sleep=args.sleep)
        else:
            print("Paragraph glossary complete.", flush=True)

    if args.apply:
        print("Writing Ukrainian guide XML…", flush=True)
        n = apply_to_ua(file_map, glossary, width=args.max_width)
        print(f"Updated {n} files.", flush=True)

    if args.rebuild:
        for script, ver in (
            ("build-language-pak.sh", "1.3.0"),
            ("build-bnupdate.sh", "1.3.0"),
        ):
            cmd = [str(ROOT / "scripts" / "helper" / script), ver]
            print("+", " ".join(cmd), flush=True)
            subprocess.check_call(cmd)

    if not args.apply and not args.translate_only and not args.rebuild:
        print("Dry-run only. Re-run with --apply to write XML.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
