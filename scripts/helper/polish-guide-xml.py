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
sys.path.insert(0, str(Path(__file__).resolve().parent))
from psbbn_xmlutil import escape_text  # noqa: E402

# <LINK id="ln_N"> opens the N-th <LINE> of the scene's TEXTAREA, so link-list
# textareas must keep English's exact line structure (CosmicScale #641:
# guide_B_3.xml lost its links when menu items were joined into prose).
LINK_LIST_RE = re.compile(r'<LINK\s+id="ln_\d+"')
# --offline: never call machine translation; missing strings are an error.
OFFLINE = False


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
                parts.append(f"\t<LINE>{font_prefix}{escape_text(wrapped[0])}</LINE>")
                for line in wrapped[1:]:
                    parts.append(f"\t<LINE>{escape_text(line)}</LINE>")
        else:
            for line in wrap_paragraph(ua, width=width):
                parts.append(f"\t<LINE>{escape_text(line)}</LINE>")
    # Leading newline keeps `<TEXTAREA…>\n\t<LINE>` like the English packs.
    return "\n" + "\n".join(parts) + "\n    "


def textarea_kind(en_content: str, open_tag: str) -> str:
    """'links' (positional ln_N targets), 'fixed' (no scrollbar) or 'scroll'."""
    if LINK_LIST_RE.search(en_content):
        return "links"
    if re.search(r'scrollbar\s*=\s*"false"', open_tag):
        return "fixed"
    return "scroll"


def visible_lines(open_tag: str) -> int | None:
    m = re.search(r'visible\s*=\s*"(\d+)"', open_tag)
    return int(m.group(1)) if m else None


def english_width(lines: list[str]) -> int:
    """Widest English text line (markup stripped): wrap Ukrainian to match."""
    widths = [
        len(split_font_prefix(x)[1].strip())
        for x in lines
        if not is_structural(x)
    ]
    return max(widths, default=MAX_WIDTH)


def rebuild_line_by_line(lines: list[str], strings: dict[str, str]) -> str:
    """Translate each English <LINE> on its own; line count stays identical."""
    parts: list[str] = []
    for raw in lines:
        if is_structural(raw):
            parts.append(f"\t<LINE>{raw}</LINE>")
            continue
        full = raw if raw in strings else raw.strip()
        if full in strings and strings[full] != full:
            # translate-psbbn-xml.py stores whole lines, @@FONT prefix included.
            lead = raw[: len(raw) - len(raw.lstrip())]
            parts.append(f"\t<LINE>{lead}{escape_text(apply_term_fixes(strings[full]))}</LINE>")
            continue
        fp, rest = split_font_prefix(raw)
        key = rest.strip()
        if key and TR.should_translate(key, include_japanese=True):
            if key not in strings:
                if OFFLINE:
                    raise RuntimeError(f"--offline: no glossary entry for link line {key!r}")
                strings[key] = TR.translate_string(key, strings)
                TR.save_glossary(strings)
            ua = apply_term_fixes(strings[key])
        else:
            ua = key
        lead = rest[: len(rest) - len(rest.lstrip())]
        parts.append(f"\t<LINE>{fp}{lead}{escape_text(ua)}</LINE>")
    return "\n" + "\n".join(parts) + "\n    "


def item_heights(open_tag: str) -> list[int] | None:
    """<TEXTAREA value="4;3;3;…">: lines per link item (trouble_B_3.xml)."""
    m = re.search(r'\bvalue\s*=\s*"([0-9;]+)"', open_tag)
    if not m:
        return None
    return [int(x) for x in m.group(1).split(";") if x]


def split_exact(text: str, k: int) -> list[str]:
    """Wrap text into exactly k balanced lines (pads with '' if very short)."""
    if k <= 1:
        return [text]
    lo, hi = 1, max(1, len(text))
    while lo < hi:  # smallest width that needs at most k lines
        mid = (lo + hi) // 2
        if len(wrap_paragraph(text, width=mid)) <= k:
            hi = mid
        else:
            lo = mid + 1
    lines = wrap_paragraph(text, width=lo)
    return lines + [""] * (k - len(lines))


USED_PARAGRAPHS: set[str] = set()


def rebuild_items(
    en_lines: list[str],
    heights: list[int],
    paragraphs: dict[str, str],
    strings: dict[str, str],
) -> str:
    """Variable-height link list: translate each item's wrapped text as one
    sentence, then re-split into English's line count for that item so every
    item (and the ln_N link it carries) keeps its exact line range."""
    out: list[str] = []
    run: list[str] = []

    def flush() -> None:
        if not run:
            return
        body = re.sub(r"\s+", " ", " ".join(x.strip() for x in run)).strip()
        USED_PARAGRAPHS.add(body)
        indent = run[0][: len(run[0]) - len(run[0].lstrip())]
        if body in paragraphs:
            ua = paragraphs[body]
        elif body in strings:
            ua = strings[body]
        elif not TR.should_translate(body, include_japanese=True):
            ua = body
        elif OFFLINE:
            raise RuntimeError(f"--offline: no paragraph entry for link item {body!r}")
        else:
            protected, tokens = TR.protect_placeholders(body)
            ua = TR.restore_placeholders(TR.translate_remote(protected), tokens)
            paragraphs[body] = ua
            save_para_glossary(paragraphs)
        for line in split_exact(apply_term_fixes(ua), len(run)):
            out.append(f"\t<LINE>{indent}{escape_text(line)}</LINE>" if line else "\t<LINE></LINE>")
        run.clear()

    for raw in en_lines:
        fp, _rest = split_font_prefix(raw)
        if is_structural(raw) or fp:
            flush()
            out.append(rebuild_line_by_line([raw], strings).strip("\n ").rstrip())
        else:
            run.append(raw)
    flush()
    return "\n" + "\n".join(out) + "\n    "


def build_inner(
    en_content: str,
    en_open_tag: str,
    en_lines: list[str],
    segments: list[tuple[str, str, str]],
    glossary: dict[str, str],
    strings: dict[str, str],
    *,
    width: int,
) -> tuple[str, str]:
    """Return (new TEXTAREA inner XML, strategy used)."""
    kind = textarea_kind(en_content, en_open_tag)
    if kind == "links":
        heights = item_heights(en_open_tag)
        if heights and sum(heights) <= len(en_lines):
            return rebuild_items(en_lines, heights, glossary, strings), "links:items"
        return rebuild_line_by_line(en_lines, strings), "links:line-by-line"
    # Wrap to the box's real width: English's widest line (not a global cap).
    target = max(24, english_width(en_lines)) if width == MAX_WIDTH else width
    if kind == "fixed":
        limit = visible_lines(en_open_tag)
        if limit is None:
            limit = len(en_lines)
        limit = max(limit, len(en_lines))
        # Allow up to 15% wider lines before giving up on a fixed layout.
        for w in range(target, int(target * 1.15) + 1):
            inner = rebuild_textarea_inner(segments, glossary, width=w)
            if inner.count("<LINE>") <= limit:
                return inner, f"fixed:wrap{w}"
        # Still too long: keep whole sentences and let the box scroll, as the
        # approved Russian pack does (guide_D_16.xml). Never cut text off.
        return rebuild_textarea_inner(segments, glossary, width=target), "fixed->scroll:wrap"
    return rebuild_textarea_inner(segments, glossary, width=target), f"scroll:wrap{target}"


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


def is_link_scene(path: Path) -> bool:
    content = path.read_text(encoding="utf-8", errors="replace")
    m = TEXTAREA_RE.search(content)
    return bool(m) and textarea_kind(content, m.group(1)) == "links"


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
    strings = TR.load_glossary()
    stats: dict[str, int] = {}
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
        en_content = en_path.read_text(encoding="utf-8", errors="replace")
        en_m = TEXTAREA_RE.search(en_content)
        en_lines = extract_line_bodies(en_m.group(2))
        needed = {body for kind, _, body in segments if kind == "text" and body}
        missing = [b for b in needed if b not in glossary]
        if missing and textarea_kind(en_content, en_m.group(1)) != "links":
            raise RuntimeError(f"{rel}: {len(missing)} paragraphs not in glossary")
        new_inner, strategy = build_inner(
            en_content, en_m.group(1), en_lines, segments, glossary, strings, width=width
        )
        bucket = re.sub(r"\d+$", "", strategy)
        stats[bucket] = stats.get(bucket, 0) + 1
        open_tag = m.group(1)
        if strategy.startswith("fixed->scroll"):
            open_tag = re.sub(r'scrollbar\s*=\s*"false"', 'scrollbar="true"', open_tag)
        updated = original[: m.start(1)] + open_tag + new_inner + original[m.end(2) :]
        if updated != original:
            ua_path.write_text(updated, encoding="utf-8")
            changed += 1
            print(f"  wrote {rel}", flush=True)
    print(f"  strategies: {stats}", flush=True)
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
    parser.add_argument(
        "--prune",
        action="store_true",
        help="With --apply: drop paragraph-glossary entries no scene uses any more",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Never call machine translation; fail if a paragraph/line is not cached",
    )
    args = parser.parse_args()
    global OFFLINE
    OFFLINE = args.offline

    if not EN_SCRIPT.is_dir():
        print(f"English pack missing: {EN_SCRIPT}", file=sys.stderr)
        return 1
    if not UA_SCRIPT.is_dir():
        print(f"Ukrainian workspace missing: {UA_SCRIPT}", file=sys.stderr)
        return 1

    file_map = collect_en_paragraphs()
    # Link-list scenes are translated line by line (string glossary), never
    # as joined paragraphs.
    all_paras = sorted(
        {
            body
            for path, segs in file_map.items()
            if not is_link_scene(path)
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
        if pending and args.offline:
            print(f"--offline: {len(pending)} paragraph(s) missing from the glossary:", flush=True)
            for para in pending[:10]:
                print(f"  - {para[:90]!r}", flush=True)
            return 1
        if pending:
            print("Translating paragraphs…", flush=True)
            translate_missing(pending, glossary, sleep=args.sleep)
        else:
            print("Paragraph glossary complete.", flush=True)

    problems = TR.audit_glossary(glossary)
    if problems:
        print(f"Paragraph glossary audit: {len(problems)} problem(s)", flush=True)
        for line in problems[:40]:
            print(f"  ! {line}", flush=True)
        if args.apply:
            print("Refusing to write XML until ukrainian-guide-paragraphs.json is fixed.", flush=True)
            return 1

    if args.apply:
        print("Writing Ukrainian guide XML…", flush=True)
        n = apply_to_ua(file_map, glossary, width=args.max_width)
        print(f"Updated {n} files.", flush=True)
        unused = sorted(set(glossary) - set(all_paras) - USED_PARAGRAPHS)
        if unused:
            print(f"Paragraph glossary: {len(unused)} unused entr(y/ies)", flush=True)
            if args.prune:
                for key in unused:
                    del glossary[key]
                save_para_glossary(glossary)
                print("  pruned.", flush=True)

    if args.rebuild:
        ver = TR.pack_version()
        for script in ("build-language-pak.sh", "build-bnupdate.sh"):
            cmd = [str(ROOT / "scripts" / "helper" / script), ver]
            print("+", " ".join(cmd), flush=True)
            subprocess.check_call(cmd)

    if not args.apply and not args.translate_only and not args.rebuild:
        print("Dry-run only. Re-run with --apply to write XML.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
