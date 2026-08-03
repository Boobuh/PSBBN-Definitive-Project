#!/usr/bin/env python3
"""
Translate PSBBN console UI XML strings (English → Ukrainian).

Usage:
  ./scripts/helper/translate-psbbn-xml.py [--apply] [--rebuild]

  --apply     Write translated strings into translations/PSBBN_Ukrainian/
  --rebuild   Run build-language-pak.sh after applying
  --include-japanese  Also translate Japanese UI (feega/edclient, guide LINE blocks)

Reads/writes cache: scripts/helper/ukrainian-psbbn-glossary.json
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BN_ROOT = ROOT / "translations" / "PSBBN_Ukrainian" / "opt0" / "bn"
GLOSSARY_PATH = ROOT / "scripts" / "helper" / "ukrainian-psbbn-glossary.json"

ATTR_PATTERNS = [
    re.compile(r'(\bvalue\s*=\s*")([^"]*)(")'),
    re.compile(r"(\bvalue\s*=\s*')([^']*)(')"),
    re.compile(r'(\blabel\s*=\s*")([^"]*)(")'),
    re.compile(r"(\blabel\s*=\s*')([^']*)(')"),
]
LINE_PATTERN = re.compile(r"(<LINE[^>]*>)([^<]+)(</LINE>)")

JP_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
CY_RE = re.compile(r"[\u0400-\u04FF]")
LATIN_RE = re.compile(r"[A-Za-z]")
URL_RE = re.compile(r"^(file:|https?://|\./|/opt0/)")

# Manual seeds for consistent PSBBN terminology (match installer ukr.txt tone).
SEED: dict[str, str] = {
    "Yes": "Так",
    "No": "Ні",
    "OK": "OK",
    "Ok": "OK",
    "Cancel": "Скасувати",
    "Abort": "Перервати",
    "Back": "Назад",
    "Enter": "Enter",
    "Options": "Параметри",
    "Option": "Параметри",
    "Delete": "Видалити",
    "Copy": "Копіювати",
    "Move": "Перемістити",
    "Rename": "Перейменувати",
    "Information": "Інформація",
    "Info": "Інформація",
    "Title": "Назва",
    "Publisher": "Видавець",
    "Type": "Тип",
    "Size": "Розмір",
    "Unknown": "Невідомо",
    "Folder": "Тека",
    "Collection": "Колекція",
    "Favorites": "Обране",
    "Favorite": "Обране",
    "Disc": "Диск",
    "Update": "Оновлення",
    "Manual": "Посібник",
    "Loading...": "Завантаження...",
    "Loading data...": "Завантаження даних...",
    "Loading Data...": "Завантаження даних...",
    "Please wait.": "Зачекайте.",
    "Please wait": "Зачекайте",
    "Top Menu": "Головне меню",
    "Game Collection": "Колекція ігор",
    "Channels": "Канали",
    "System Configuration": "Налаштування системи",
    "System Settings": "Налаштування системи",
    "Network Settings": "Мережеві налаштування",
    "Save Data Management": "Керування збереженнями",
    "Save Data Utility": "Керування збереженнями",
    "Payment Settings": "Налаштування оплати",
    "Connection Test": "Перевірка з'єднання",
    "Confirm/Change": "Переглянути/Змінити",
    "Music Channel": "Музичний канал",
    "Movie Channel": "Відеоканал",
    "Photo Channel": "Фото канал",
    "Internet Channel": "Інтернет-канал",
    "Internet Service Provider": "Провайдер інтернет-послуг",
    "PlayStation®BB Guide": "Посібник PlayStation®BB",
    "Memory Card": "Карта пам'яті",
    "Virtual Memory Card": "Віртуальна карта пам'яті",
    "Virtual memory card": "Віртуальна карта пам'яті",
    "Create New Folder": "Створити теку",
    "Create new Folder": "Створити теку",
    "Change Name": "Змінити назву",
    "Display": "Екран",
    "Channel": "Канал",
    "Product Number": "Каталожний номер",
    "Install Date": "Дата встановлення",
    "File Type": "Тип файлу",
    "File Size": "Розмір файлу",
    "Corrupt Data": "Пошкоджені дані",
    "No data.": "Немає даних.",
    "Full": "Повний екран",
}

PLACEHOLDER_RE = re.compile(
    r"(%[-+0 #]*\d*(?:\.\d+)?[sdioxXuc]|%%,|\\n|PlayStation®|PlayStation ®|PocketStation®|feega|feega-ID|DNAS|PS2|PS1|DVD|HTML|BMP|PCM|MB|KB|Cc:|Fw:)"
)


def should_translate(text: str, *, include_japanese: bool = False) -> bool:
    if not text or not text.strip():
        return False
    if text.startswith("#"):
        return False
    if URL_RE.search(text):
        return False
    if CY_RE.search(text) and not LATIN_RE.search(text) and not JP_RE.search(text):
        return False
    if JP_RE.search(text):
        return include_japanese
    if not LATIN_RE.search(text):
        return False
    return True


def source_lang(text: str) -> str:
    return "ja" if JP_RE.search(text) else "en"


def protect_placeholders(text: str) -> tuple[str, list[str]]:
    tokens: list[str] = []

    def repl(match: re.Match[str]) -> str:
        tokens.append(match.group(0))
        return f"__PH{len(tokens)-1}__"

    return PLACEHOLDER_RE.sub(repl, text), tokens


def restore_placeholders(text: str, tokens: list[str]) -> str:
    for i, tok in enumerate(tokens):
        text = text.replace(f"__PH{i}__", tok)
    return text


BATCH_SEP = "\n\u241e\n"


def google_translate_batch(texts: list[str], src: str = "en", dest: str = "uk") -> list[str]:
    if not texts:
        return []
    if len(texts) == 1:
        return [google_translate(texts[0], src, dest)]

    payload_text = BATCH_SEP.join(texts)
    params = urllib.parse.urlencode(
        {
            "client": "gtx",
            "sl": src,
            "tl": dest,
            "dt": "t",
            "q": payload_text,
        }
    )
    url = f"https://translate.googleapis.com/translate_a/single?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    translated = "".join(chunk[0] for chunk in payload[0] if chunk[0])
    parts = translated.split(BATCH_SEP)
    if len(parts) != len(texts):
        # Fallback per string if batch split fails.
        return [google_translate(t, src, dest) for t in texts]
    return parts


def google_translate(text: str, src: str = "en", dest: str = "uk") -> str:
    params = urllib.parse.urlencode(
        {
            "client": "gtx",
            "sl": src,
            "tl": dest,
            "dt": "t",
            "q": text,
        }
    )
    url = f"https://translate.googleapis.com/translate_a/single?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    parts = payload[0]
    return "".join(chunk[0] for chunk in parts if chunk[0])


def load_glossary() -> dict[str, str]:
    glossary = dict(SEED)
    if GLOSSARY_PATH.exists():
        glossary.update(json.loads(GLOSSARY_PATH.read_text(encoding="utf-8")))
    return glossary


def save_glossary(glossary: dict[str, str]) -> None:
    GLOSSARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    ordered = dict(sorted(glossary.items(), key=lambda kv: kv[0].lower()))
    GLOSSARY_PATH.write_text(
        json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def translate_batch(texts: list[str], glossary: dict[str, str], sleep: float) -> None:
    todo = [t for t in texts if t not in glossary]
    batch_size = 40
    total = len(todo)
    if total == 0:
        print("  nothing pending", flush=True)
        return
    started = time.monotonic()
    done = 0
    by_lang: dict[str, list[str]] = {}
    for text in todo:
        by_lang.setdefault(source_lang(text), []).append(text)
    for lang, lang_todo in sorted(by_lang.items()):
        if len(by_lang) > 1:
            print(f"  {lang}: {len(lang_todo)} strings", flush=True)
        for i in range(0, len(lang_todo), batch_size):
            batch = lang_todo[i : i + batch_size]
            protected_batches: list[tuple[str, list[str]]] = [
                protect_placeholders(t) for t in batch
            ]
            try:
                translated = google_translate_batch(
                    [p[0] for p in protected_batches], src=lang, dest="uk"
                )
            except Exception as exc:  # noqa: BLE001
                print(
                    f"[!] batch translate failed ({lang}) at {i}: {exc}",
                    file=sys.stderr,
                    flush=True,
                )
                translated = batch
            for src, dst, (_, tokens) in zip(batch, translated, protected_batches):
                glossary[src] = restore_placeholders(dst, tokens)
            save_glossary(glossary)
            done += len(batch)
            elapsed = time.monotonic() - started
            rate = done / elapsed if elapsed > 0 else 0
            remaining = total - done
            eta_s = int(remaining / rate) if rate > 0 else 0
            eta_m, eta_s = divmod(eta_s, 60)
            print(
                f"  [{done}/{total}] {100 * done / total:.1f}%"
                f" | elapsed {int(elapsed // 60)}m{int(elapsed % 60):02d}s"
                f" | ETA ~{eta_m}m{eta_s:02d}s",
                flush=True,
            )
            time.sleep(sleep)


def translate_string(text: str, glossary: dict[str, str]) -> str:
    if text in glossary:
        return glossary[text]
    protected, tokens = protect_placeholders(text)
    try:
        translated = google_translate(protected)
    except Exception as exc:  # noqa: BLE001
        print(f"[!] translate failed: {text[:60]!r} ({exc})", file=sys.stderr)
        return text
    result = restore_placeholders(translated, tokens)
    glossary[text] = result
    return result


def collect_strings(*, include_japanese: bool = False) -> set[str]:
    found: set[str] = set()
    for path in BN_ROOT.rglob("*.xml"):
        content = path.read_text(encoding="utf-8", errors="replace")
        for pat in ATTR_PATTERNS:
            for m in pat.finditer(content):
                if should_translate(m.group(2), include_japanese=include_japanese):
                    found.add(m.group(2))
        for m in LINE_PATTERN.finditer(content):
            if should_translate(m.group(2), include_japanese=include_japanese):
                found.add(m.group(2))
    return found


def apply_translations(glossary: dict[str, str], *, include_japanese: bool = False) -> int:
    changed_files = 0
    for path in sorted(BN_ROOT.rglob("*.xml")):
        original = path.read_text(encoding="utf-8", errors="replace")
        content = original

        def attr_repl(match: re.Match[str]) -> str:
            prefix, value, suffix = match.group(1), match.group(2), match.group(3)
            if not should_translate(value, include_japanese=include_japanese):
                return match.group(0)
            return prefix + glossary.get(value, value) + suffix

        for pat in ATTR_PATTERNS:
            content = pat.sub(attr_repl, content)

        def line_repl(match: re.Match[str]) -> str:
            open_tag, value, close_tag = match.group(1), match.group(2), match.group(3)
            if not should_translate(value, include_japanese=include_japanese):
                return match.group(0)
            return open_tag + glossary.get(value, value) + close_tag

        content = LINE_PATTERN.sub(line_repl, content)

        if content != original:
            path.write_text(content, encoding="utf-8")
            changed_files += 1
    return changed_files


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Write translations to XML files")
    parser.add_argument(
        "--apply-only",
        action="store_true",
        help="Only apply existing glossary to XML (skip API calls)",
    )
    parser.add_argument("--rebuild", action="store_true", help="Rebuild language pack tarball")
    parser.add_argument("--sleep", type=float, default=0.05, help="Delay between API batches")
    parser.add_argument("--limit", type=int, default=0, help="Max pending strings to translate (0=all)")
    parser.add_argument(
        "--include-japanese",
        action="store_true",
        help="Also translate Japanese strings (feega/edclient, guide LINE blocks)",
    )
    args = parser.parse_args()

    glossary = load_glossary()
    pending = sorted(
        s
        for s in collect_strings(include_japanese=args.include_japanese)
        if s not in glossary
    )
    print(f"Glossary: {len(glossary)} entries; pending: {len(pending)}", flush=True)

    if not args.apply_only:
        if args.limit > 0:
            pending = pending[: args.limit]
        if pending:
            print(
                f"Translating {len(pending)} strings in batches of 40..."
                f" (~{max(1, (len(pending) + 39) // 40)} API calls)",
                flush=True,
            )
            translate_batch(pending, glossary, args.sleep)
        save_glossary(glossary)
        print(f"Glossary saved: {GLOSSARY_PATH} ({len(glossary)} entries)", flush=True)

    if args.apply or args.apply_only:
        n = apply_translations(glossary, include_japanese=args.include_japanese)
        print(f"Updated {n} XML files under {BN_ROOT}")

    if args.rebuild:
        pack_version = "1.1.0" if args.include_japanese else "1.0.0"
        subprocess.run(
            [str(ROOT / "scripts/helper/build-language-pak.sh"), pack_version],
            cwd=ROOT,
            check=True,
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
