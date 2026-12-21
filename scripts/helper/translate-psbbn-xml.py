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
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from psbbn_xmlutil import (  # noqa: E402
    CJK_RE,
    LEAK_RE,
    english_run,
    escape_text,
    format_attr,
    placeholder_problem,
)

ROOT = Path(__file__).resolve().parents[2]
BN_ROOT = ROOT / "translations" / "PSBBN_Ukrainian" / "opt0" / "bn"
GLOSSARY_PATH = ROOT / "scripts" / "helper" / "ukrainian-psbbn-glossary.json"

# User-visible text attributes (see psbbn_xmlutil.TEXT_ATTRS): value/label,
# <ACTION close=…> and <pad_help circle/cross/triangle/square=…> button hints.
# Group 2 = double-quoted body, group 3 = single-quoted body.
ATTR_RE = re.compile(
    r"""(\b(?:value|label|close|circle|cross|triangle|square)\s*=\s*)"""
    r"""(?:"([^"]*)"|'([^']*)')"""
)
LINE_PATTERN = re.compile(r"(<LINE[^>]*>)([^<]+)(</LINE>)")
# Guide scene textareas are rebuilt from English by polish-guide-xml.py
# (paragraph flow + link-safe layout). Translating their <LINE>s here would
# re-translate polished Ukrainian wrap fragments, so leave them alone.
POLISH_OWNED = ("guide/scene/", "feegaguide/scene/")


def polish_owned(path: Path) -> bool:
    rel = path.relative_to(BN_ROOT / "script").as_posix() if (BN_ROOT / "script") in path.parents else ""
    return rel.startswith(POLISH_OWNED)

JP_RE = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
CY_RE = re.compile(r"[\u0400-\u04FF]")
LATIN_RE = re.compile(r"[A-Za-z]")
URL_RE = re.compile(r"^(file:|https?://|\./|/opt0/)")
URL_ANY_RE = re.compile(r"https?://|www\.", re.I)
ENTITY_ONLY_RE = re.compile(r"^(\s*&[A-Za-z][A-Za-z0-9_]*;\s*)+$")
TECH_TOKEN_RE = re.compile(
    r"^[\s\"'(]*("
    r"\d+\s*MB"
    r"|DUALSHOCK(?:\s*\d+)?"
    r"|PlayStation(?:\s*®)?(?:\s*2|\s*BB(?:\s*(?:Navigator|Unit))?)?"
    r"|Q\.\d+"
    r")[\s\"').]*$",
    re.I,
)

# Manual seeds for consistent PSBBN terminology (match installer ukr.txt tone).
SEED: dict[str, str] = {
    "Yes": "Так",
    "No": "Ні",
    "OK": "OK",
    "Ok": "OK",
    "Cancel": "Скасувати",
    "Abort": "Перервати",
    "Back": "Назад",
    # Button hints: mirror the shipped Russian pack (Ввод/Назад/Закрыть).
    "Enter": "Ввід",
    "Close": "Закрити",
    "Details": "Подробиці",
    "Left-Handed": "Для лівої руки",
    # Company names stay English (also protects them from the EN→EN scrub).
    "Sony Computer Entertainment Inc.": "Sony Computer Entertainment Inc.",
    "Right-Handed": "Для правої руки",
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
    "Photo Channel": "Фотоканал",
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
    # Short words are never machine-translated (under 4 letters), so every one the
    # Russian pack localises is pinned here (music player, mailer, netconf, feega).
    "On": "Увімк.",
    "Off": "Вимк.",
    "All": "Усі",
    "Red": "Червоний",
    "To": "Кому",
    "To:": "Кому:",
    "Cc:": "Копія:",
    "Use": "Використовувати",
    "Play": "Грати",
    "Don&apos;t Play": "Не грати",
    "Repeat": "Повтор",
    "Shuffle": "Випадково",
    "MEMORY CARD Slot 1": "Карта пам'яті, слот 1",
    "MEMORY CARD Slot 2": "Карта пам'яті, слот 2",
    "MEMORY CARD差込口1": "Карта пам'яті, слот 1",
    "MEMORY CARD差込口2": "Карта пам'яті, слот 2",
    # Size units, as Russian localises them and as ukr.txt writes them (ГБ, МБ).
    "KB": "КБ",
    "MB": "МБ",
    "%d KB": "%d КБ",
    "%d MB": "%d МБ",
    "%d,%03d KB": "%d,%03d КБ",
    "%d,%03d MB": "%d,%03d МБ",
    "%MAILSIZE B": "%MAILSIZE Б",
    "%MAILSIZE KB": "%MAILSIZE КБ",
    "%d B": "%d Б",
}

PLACEHOLDER_RE = re.compile(
    r"("
    r"%[-+0 #]*\d*(?:\.\d+)?[sdioxXuc]|%%,"
    r"|%[A-Z][A-Z0-9_]+"  # %MAILSIZE etc.
    r"|@@(?:FONT|IMG)\b[^@]*@@"
    r"|\\n"
    r"|PlayStation®|PlayStation ®|PocketStation®"
    r"|feega|feega-ID|DNAS|PS2|PS1|DVD|HTML|BMP|PCM|MB|KB|Cc:|Fw:"
    r"|&[A-Za-z][A-Za-z0-9_]*;"  # XML entities e.g. &btn_back;
    r")"
)


def is_brand_or_abbrev(text: str) -> bool:
    """Publisher/channel codes that must stay English (e.g. 'SCEJ Ch.', 'SCEA')."""
    stripped = text.strip()
    if not stripped:
        return False
    if re.match(r"^SCE[AJKP]\b", stripped, re.I):
        return True
    if re.search(r"\bCh\.?$", stripped, re.I) and len(stripped) <= 16:
        return True
    words = re.findall(r"[A-Za-z0-9]+", stripped)
    if not words:
        return False
    # Short abbreviation phrases (≤3 tokens of ≤5 chars) only if every token
    # looks like an abbreviation: "PS2", "DVD", "SCEJ". Ordinary short words
    # ("Back", "Enter", "Close", "Name") are UI text and must be translated.
    if len(words) <= 3 and all(
        len(w) <= 5 and (w.isupper() or any(c.isdigit() for c in w)) for w in words
    ):
        return True
    letters = [c for c in stripped if c.isalpha()]
    if letters and sum(1 for c in letters if c.isupper()) >= 0.7 * len(letters):
        return True
    return False


def is_acceptable_identity(src: str, dst: str) -> bool:
    """True if src==dst is an OK 'translation' (brand/short token), else False."""
    if src != dst:
        return True
    if src in SEED and SEED.get(src) == src:
        return True
    stripped = src.strip()
    if len(stripped) <= 3:
        return True
    if is_brand_or_abbrev(stripped):
        return True
    # Pure product tokens without spaces often stay English on purpose.
    if " " not in stripped and not stripped.endswith((".", "!", "?")):
        return True
    return False


def glossary_has_translation(glossary: dict[str, str], text: str) -> bool:
    # Presence means resolved (Ukrainian or intentional English keep).
    return text in glossary or (split_hash(text)[0] != "" and split_hash(text)[1] in glossary)


def glossary_lookup(glossary: dict[str, str], text: str) -> str:
    if text in glossary:
        return glossary[text]
    mark, body = split_hash(text)
    return mark + glossary[body]


def scrub_identity_poison(glossary: dict[str, str]) -> int:
    """Drop EN→EN rows only for real sentences wrongly left untranslated."""
    removed = 0
    for key, value in list(glossary.items()):
        if key != value:
            continue
        if is_brand_or_abbrev(key) or is_acceptable_identity(key, value):
            continue
        words = re.findall(r"[A-Za-z]{4,}", key)
        # Only rescrub multi-word sentences, never brands/abbreviations.
        if len(words) >= 3 and should_translate(key, include_japanese=True):
            del glossary[key]
            removed += 1
    return removed


def split_hash(text: str) -> tuple[str, str]:
    """PSBBN marks some messages with a leading "#" ('#Cannot execute.'); the
    Russian and German packs translate them and keep the mark. Returns
    ("#", body) for those and ("", text) for everything else."""
    if text.startswith("#") and len(text) > 1 and (text[1].isalpha() or text[1:2] == " "):
        return "#", text[1:]
    return "", text


def should_translate(text: str, *, include_japanese: bool = False) -> bool:
    if not text or not text.strip():
        return False
    mark, body = split_hash(text)
    if mark:
        return should_translate(body, include_japanese=include_japanese)
    if text.startswith("#"):
        return False
    stripped = text.strip()
    # Reviewed terminology always applies (covers short words like Yes/No).
    if stripped in SEED and SEED[stripped] != stripped:
        return True
    if URL_RE.search(stripped):
        return False
    # Parenthetical / padded URLs, or strings that are mostly a URL.
    if URL_ANY_RE.search(stripped) and len(LATIN_RE.findall(re.sub(r"https?://\S+|www\.\S+", "", stripped, flags=re.I))) < 4:
        return False
    if ENTITY_ONLY_RE.match(stripped):
        return False
    # Printf / numeric skeletons like %02d/%02d/%02d %s
    if "%" in stripped and not re.search(r"[A-Za-z]{3,}", stripped):
        return False
    # Brand / size / FAQ markers that must stay as-is.
    if TECH_TOKEN_RE.match(stripped):
        return False
    # Channel publisher titles like "KOEI / GAMECITY", "NAMCO CHANNEL", "SCEJ Ch.".
    if stripped.isupper() and any(ch.isalpha() for ch in stripped):
        return False
    if is_brand_or_abbrev(stripped):
        return False
    # FONT markup + short marker only (e.g. @@FONT…@@ Q.01)
    without_font = re.sub(r"@@FONT\b[^@]*@@", "", stripped).strip()
    if without_font != stripped and (
        not without_font or TECH_TOKEN_RE.match(without_font) or len(without_font) <= 4
    ):
        return False
    # Already Cyrillic (Ukrainian/Russian) — skip, including mixed brand+Cyrillic strings.
    if CY_RE.search(text):
        return False
    if JP_RE.search(text):
        return include_japanese
    if not LATIN_RE.search(text):
        return False
    # After stripping markup/placeholders, require real words (avoid @@IMG@@, %MAILSIZE KB).
    protected, _tokens = protect_placeholders(stripped)
    residual = re.sub(r"__PH\d+__", " ", protected)
    residual = re.sub(r"\s+", " ", residual).strip(" \"'()[].,;:")
    letters = "".join(LATIN_RE.findall(residual))
    if len(letters) < 4:
        return False
    if TECH_TOKEN_RE.match(residual):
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

# google | mymemory | auto (google-first; never permanently stick on a dead backend)
_BACKEND = os.environ.get("PSBBN_TRANSLATE_BACKEND", "google").lower()
_RATE_LIMIT_NOTICES = 0
_GOOGLE_COOLDOWN_UNTIL = 0.0


def _status(msg: str) -> None:
    """Progress / throttle notices on stdout (not treated as failures)."""
    print(msg, flush=True)


def _is_rate_limited(exc: BaseException) -> bool:
    msg = str(exc).upper()
    return (
        "429" in msg
        or "TOO MANY REQUESTS" in msg
        or "RATE" in msg and "LIMIT" in msg
        or "MYMEMORY WARNING" in msg
        or "QUOTA" in msg
    )


def _is_transient(exc: BaseException) -> bool:
    if _is_rate_limited(exc):
        return True
    msg = str(exc).lower()
    return (
        "timed out" in msg
        or "timeout" in msg
        or "temporarily" in msg
        or "503" in msg
        or "502" in msg
        or "500" in msg
        or "connection reset" in msg
        or "connection aborted" in msg
    )


def _wait_for_quota(delay: float, *, reason: str) -> float:
    """Sleep after a throttle; return the next backoff delay (capped)."""
    global _RATE_LIMIT_NOTICES
    _RATE_LIMIT_NOTICES += 1
    # First few notices are explicit; then quiet periodic updates.
    if _RATE_LIMIT_NOTICES <= 3 or _RATE_LIMIT_NOTICES % 5 == 0:
        _status(f"  rate-limited ({reason}) — waiting {delay:.0f}s before retry")
    time.sleep(delay)
    # Keep backoff modest so we recover when Google opens up again.
    return min(delay * 1.5, 20.0)


def _http_get_json_once(url: str, *, timeout: float = 45) -> object:
    """Single GET attempt — raises so the caller can switch backends / back off."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _google_once(text: str, src: str, dest: str) -> str:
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
    payload = _http_get_json_once(url, timeout=45)
    parts = payload[0]
    return "".join(chunk[0] for chunk in parts if chunk[0])


def _mymemory_once(text: str, src: str, dest: str) -> str:
    params = urllib.parse.urlencode({"q": text, "langpair": f"{src}|{dest}"})
    url = f"https://api.mymemory.translated.net/get?{params}"
    payload = _http_get_json_once(url, timeout=45)
    if not isinstance(payload, dict):
        raise RuntimeError(f"unexpected MyMemory payload: {type(payload)}")
    translated = (payload.get("responseData") or {}).get("translatedText")
    if not translated:
        raise RuntimeError("MyMemory returned an empty translation")
    if "MYMEMORY WARNING" in translated.upper():
        # Treat quota banners as rate-limits so we wait and retry.
        raise RuntimeError(translated)
    return translated


def google_translate_batch(texts: list[str], src: str = "en", dest: str = "uk") -> list[str]:
    """Always one-string-at-a-time — batching trips Google 429s hard."""
    if not texts:
        return []
    return [translate_remote(t, src=src, dest=dest) for t in texts]


def translate_remote(text: str, src: str = "en", dest: str = "uk") -> str:
    """Translate one string via Google-first. Never permanently abandons Google."""
    global _BACKEND, _GOOGLE_COOLDOWN_UNTIL
    delay = 2.0
    while True:
        now = time.monotonic()
        backends: list[str]
        if _BACKEND == "mymemory":
            backends = ["mymemory", "google"]
        elif now < _GOOGLE_COOLDOWN_UNTIL:
            # Brief cooldown after Google 429 — try MyMemory once, then Google again.
            backends = ["mymemory", "google"]
        else:
            backends = ["google", "mymemory"]

        last_exc: Exception | None = None
        identity_hits = 0
        for name in backends:
            if name == "google" and time.monotonic() < _GOOGLE_COOLDOWN_UNTIL and name == backends[0]:
                continue
            try:
                if name == "google":
                    result = _google_once(text, src, dest)
                else:
                    result = _mymemory_once(text, src, dest)
                if not is_acceptable_identity(text, result):
                    identity_hits += 1
                    _status(
                        f"  {name} returned English unchanged for "
                        f"{text[:50]!r} — trying next backend"
                    )
                    continue
                # Success — clear sticky mymemory preference.
                if name == "google":
                    _BACKEND = "google"
                    _GOOGLE_COOLDOWN_UNTIL = 0.0
                return result
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if _is_rate_limited(exc):
                    if name == "google":
                        _GOOGLE_COOLDOWN_UNTIL = time.monotonic() + min(delay, 15.0)
                        _status(
                            f"  Google throttled — cooling {min(delay, 15.0):.0f}s "
                            f"then retrying Google (MyMemory is backup only)"
                        )
                    continue
                if _is_transient(exc):
                    continue
                _status(f"  {name} error ({exc}); trying next backend")
                continue

        if identity_hits:
            # Never spin forever: Google leaving English is often correct for brands.
            _status(f"  keeping English as-is for {text[:60]!r}")
            return text
        reason = str(last_exc)[:80] if last_exc else "retry"
        delay = _wait_for_quota(delay, reason=reason)


def pack_version() -> str:
    """Pack semver: $PSBBN_UKR_LANG_PACK_VERSION or scripts/helper/UKR_PACK_VERSION."""
    return os.environ.get("PSBBN_UKR_LANG_PACK_VERSION") or (
        ROOT / "scripts" / "helper" / "UKR_PACK_VERSION"
    ).read_text(encoding="utf-8").strip()


pack_version_default = pack_version


def load_glossary() -> dict[str, str]:
    glossary: dict[str, str] = {}
    if GLOSSARY_PATH.exists():
        glossary.update(json.loads(GLOSSARY_PATH.read_text(encoding="utf-8")))
    # SEED is reviewed terminology: it always wins over cached MT output.
    glossary.update(SEED)
    return glossary


def save_glossary(glossary: dict[str, str]) -> None:
    GLOSSARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    ordered = dict(sorted(glossary.items(), key=lambda kv: kv[0].lower()))
    GLOSSARY_PATH.write_text(
        json.dumps(ordered, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def translate_batch(texts: list[str], glossary: dict[str, str], sleep: float) -> None:
    todo = [t for t in texts if not glossary_has_translation(glossary, t)]
    # Singles only — reliable against Google free-tier throttling.
    batch_size = 1
    total = len(todo)
    if total == 0:
        _status("  nothing pending")
        return
    started = time.monotonic()
    done = 0
    by_lang: dict[str, list[str]] = {}
    for text in todo:
        by_lang.setdefault(source_lang(text), []).append(text)
    for lang, lang_todo in sorted(by_lang.items()):
        if len(by_lang) > 1:
            _status(f"  {lang}: {len(lang_todo)} strings")
        for i in range(0, len(lang_todo), batch_size):
            batch = lang_todo[i : i + batch_size]
            protected_batches = [protect_placeholders(t) for t in batch]
            translated = google_translate_batch(
                [p[0] for p in protected_batches], src=lang, dest="uk"
            )
            for src, dst, (_, tokens) in zip(batch, translated, protected_batches):
                restored = restore_placeholders(dst, tokens)
                glossary[src] = restored
            save_glossary(glossary)
            done += len(batch)
            elapsed = time.monotonic() - started
            rate = done / elapsed if elapsed > 0 else 0
            remaining = total - done
            eta_s = int(remaining / rate) if rate > 0 else 0
            eta_m, eta_s = divmod(eta_s, 60)
            _status(
                f"  [{done}/{total}] {100 * done / total:.1f}%"
                f" | elapsed {int(elapsed // 60)}m{int(elapsed % 60):02d}s"
                f" | ETA ~{eta_m}m{eta_s:02d}s"
            )
            time.sleep(max(sleep, 0.2))


def translate_string(text: str, glossary: dict[str, str]) -> str:
    if text in glossary:
        return glossary[text]
    protected, tokens = protect_placeholders(text)
    translated = translate_remote(protected)
    result = restore_placeholders(translated, tokens)
    glossary[text] = result
    return result


def collect_strings(*, include_japanese: bool = False) -> set[str]:
    found: set[str] = set()
    for path in BN_ROOT.rglob("*.xml"):
        content = path.read_text(encoding="utf-8", errors="replace")
        for m in ATTR_RE.finditer(content):
            value = m.group(2) if m.group(2) is not None else m.group(3)
            if should_translate(value, include_japanese=include_japanese):
                found.add(split_hash(value)[1])
        if polish_owned(path):
            continue
        for m in LINE_PATTERN.finditer(content):
            if should_translate(m.group(2), include_japanese=include_japanese):
                found.add(m.group(2))
    return found


def pending_strings(
    glossary: dict[str, str], *, include_japanese: bool = False
) -> list[str]:
    return sorted(
        s
        for s in collect_strings(include_japanese=include_japanese)
        if not glossary_has_translation(glossary, s)
    )


def apply_translations(glossary: dict[str, str], *, include_japanese: bool = False) -> int:
    changed_files = 0
    for path in sorted(BN_ROOT.rglob("*.xml")):
        original = path.read_text(encoding="utf-8", errors="replace")
        content = original

        def attr_repl(match: re.Match[str]) -> str:
            prefix = match.group(1)
            dq = match.group(2) is not None
            value = match.group(2) if dq else match.group(3)
            if not should_translate(value, include_japanese=include_japanese):
                return match.group(0)
            if not glossary_has_translation(glossary, value):
                return match.group(0)
            # Escape for the delimiter: Ukrainian apostrophes (Ім'я) and bare
            # "&" used to break 25 files (CosmicScale review, #641).
            return format_attr(prefix, glossary_lookup(glossary, value), '"' if dq else "'")

        content = ATTR_RE.sub(attr_repl, content)

        def line_repl(match: re.Match[str]) -> str:
            open_tag, value, close_tag = match.group(1), match.group(2), match.group(3)
            if not should_translate(value, include_japanese=include_japanese):
                return match.group(0)
            if not glossary_has_translation(glossary, value):
                return match.group(0)
            return open_tag + escape_text(glossary_lookup(glossary, value)) + close_tag

        if not polish_owned(path):
            content = LINE_PATTERN.sub(line_repl, content)

        if content != original:
            path.write_text(content, encoding="utf-8")
            changed_files += 1
    return changed_files


# "з’ єднатися", "Прив&apos; язки": MT split a word at the apostrophe.
SPLIT_APOSTROPHE_RE = re.compile(r"[а-яіїєґА-ЯІЇЄҐ](?:'|’|ʼ|&apos;)\s+[а-яіїєґ]")


def audit_glossary(glossary: dict[str, str]) -> list[str]:
    """Return human-readable problems with glossary entries.

    Catches machine-translation damage before it is written to XML:
    lost/added placeholders (%s, &btn_enter;, @@IMG…@@), leaked masking
    tokens, a stray "&" the source never had, empty results, and English
    sources that came back with CJK text.
    """
    problems: list[str] = []
    for src, dst in glossary.items():
        if src == dst:
            continue
        if src.strip() and not dst.strip():
            problems.append(f"empty translation: {src[:70]!r}")
            continue
        problem = placeholder_problem(src, dst)
        if problem:
            problems.append(f"placeholder {problem}: {src[:60]!r} -> {dst[:60]!r}")
        if LEAK_RE.search(dst):
            problems.append(f"leaked token: {src[:60]!r} -> {dst[:60]!r}")
        if "&" in dst and "&" not in src:
            problems.append(f"stray '&': {src[:60]!r} -> {dst[:60]!r}")
        run = english_run(dst) if CY_RE.search(dst) else None
        if run:
            problems.append(f"partly untranslated ({run[:40]!r}): {src[:50]!r}")
        if SPLIT_APOSTROPHE_RE.search(dst):
            problems.append(f"word split at apostrophe: {src[:60]!r} -> {dst[:60]!r}")
        if CJK_RE.search(dst) and not CJK_RE.search(src):
            problems.append(f"CJK in translation: {src[:60]!r} -> {dst[:60]!r}")
    return problems


def verify_translations(*, include_japanese: bool = False) -> list[str]:
    """Return English/Japanese UI strings still present in the workspace XML."""
    return pending_strings(load_glossary(), include_japanese=include_japanese)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Write translations to XML files")
    parser.add_argument(
        "--apply-only",
        action="store_true",
        help="Only apply existing glossary to XML (skip API calls)",
    )
    parser.add_argument("--rebuild", action="store_true", help="Rebuild language pack tarball")
    parser.add_argument(
        "--sleep",
        type=float,
        default=0.5,
        help="Delay between API batches/strings (default 0.5s)",
    )
    parser.add_argument("--limit", type=int, default=0, help="Max pending strings to translate (0=all)")
    parser.add_argument(
        "--include-japanese",
        action="store_true",
        help="Also translate Japanese strings (feega/edclient, guide LINE blocks)",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="After work, require zero pending translatable strings (exit 1 if any remain)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Write XML even if the glossary audit finds problems",
    )
    args = parser.parse_args()

    glossary = load_glossary()
    scrubbed = scrub_identity_poison(glossary)
    if scrubbed:
        save_glossary(glossary)
        print(
            f"Removed {scrubbed} EN→EN glossary stubs that still need translation",
            flush=True,
        )

    pending = pending_strings(glossary, include_japanese=args.include_japanese)
    print(f"Glossary: {len(glossary)} entries; pending: {len(pending)}", flush=True)

    if not args.apply_only:
        if args.limit > 0:
            pending = pending[: args.limit]
        if pending:
            print(
                f"Translating {len(pending)} strings "
                f"(rate limits are waited out; nothing is skipped)…",
                flush=True,
            )
            translate_batch(pending, glossary, args.sleep)
            # Second pass: anything still missing after the first wave.
            leftover = pending_strings(glossary, include_japanese=args.include_japanese)
            if leftover and args.limit == 0:
                print(
                    f"Second pass for {len(leftover)} remaining strings…",
                    flush=True,
                )
                translate_batch(leftover, glossary, max(args.sleep, 1.0))
        save_glossary(glossary)
        print(f"Glossary saved: {GLOSSARY_PATH} ({len(glossary)} entries)", flush=True)

    problems = audit_glossary(glossary)
    if problems:
        print(f"Glossary audit: {len(problems)} problem(s)", flush=True)
        for line in problems[:40]:
            print(f"  ! {line}", flush=True)
        if (args.apply or args.apply_only) and not args.force:
            print("Refusing to write XML. Fix the glossary (or pass --force).", flush=True)
            return 1

    if args.apply or args.apply_only:
        n = apply_translations(glossary, include_japanese=args.include_japanese)
        print(f"Updated {n} XML files under {BN_ROOT}")

    remaining = pending_strings(glossary, include_japanese=args.include_japanese)
    if remaining:
        print(f"Still pending after run: {len(remaining)}", flush=True)
        for sample in remaining[:15]:
            print(f"  - {sample[:100]!r}", flush=True)
        if len(remaining) > 15:
            print(f"  … and {len(remaining) - 15} more", flush=True)
    else:
        print("Verify: all collectable UI strings have Ukrainian glossary entries.", flush=True)

    if args.rebuild:
        pack_version = pack_version_default()
        subprocess.run(
            [str(ROOT / "scripts/helper/build-language-pak.sh"), pack_version],
            cwd=ROOT,
            check=True,
        )
        subprocess.run(
            [str(ROOT / "scripts/helper/build-bnupdate.sh"), pack_version],
            cwd=ROOT,
            check=True,
        )

    if args.verify and remaining:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
