"""
Shared helpers for PSBBN console XML (translation tooling + lint).

PSBBN scene XML is ordinary XML except for a few runtime entities that the
console substitutes itself (``&btn_enter;``, ``&btn_back;``,
``&btn_enter_name;``). Stock XML parsers reject those, so ``parse_psbbn_xml``
masks them first. Everything that writes translated text into XML must go
through ``escape_attr`` / ``escape_text`` so a Ukrainian apostrophe (Ім'я) or
a stray ``&`` can never break a file again.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

# Attributes that hold user-visible text (everything else is structure and
# must stay byte-identical to English). Derived from the shipped Russian pack.
TEXT_ATTRS = {
    "value",
    "label",
    "close",  # <ACTION close="Close">
    "circle",  # <pad_help circle="Enter" cross="Back" triangle="Details">
    "cross",
    "triangle",
    "square",
}
# Layout attributes a translation may tune for longer text (lint warns only).
# scrollbar="true" is a legitimate fix for text that no longer fits.
LAYOUT_ATTRS = {"x", "y", "w", "h", "width", "height", "visible", "line_width",
                "item_x", "order_x", "key_x", "info_x", "fontsize", "scrollbar"}

XML_STD_ENTITIES = {"amp", "lt", "gt", "quot", "apos"}
# Any entity reference, standard or PSBBN runtime.
ENTITY_REF_RE = re.compile(r"&(?:[A-Za-z_][\w.-]*|#\d+|#x[0-9A-Fa-f]+);")
CUSTOM_ENTITY_RE = re.compile(r"&([A-Za-z_][\w.-]*);")
BARE_AMP_RE = re.compile(r"&(?!(?:[A-Za-z_][\w.-]*|#\d+|#x[0-9A-Fa-f]+);)")

# Tokens that must survive translation unchanged (count per string).
PLACEHOLDER_RE = re.compile(
    r"%[-+0 #]*\d*(?:\.\d+)?[sdioxXuc]"  # printf
    r"|%[A-Z][A-Z0-9_]+"  # %MAILSIZE
    r"|@@(?:FONT|IMG)\b[^@]*@@"  # inline markup
    r"|&(?!(?:amp|lt|gt|quot|apos);)[A-Za-z_][\w.-]*;"  # PSBBN runtime entities
)
# Machine-translation debris that must never reach the console.
LEAK_RE = re.compile(
    r"__PH\d+__|XYZ[A-Z]*XYZ|\ufffd|MYMEMORY WARNING|QUERY LENGTH LIMIT",
    re.I,
)
CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]")


# A run of English words containing a function word = an untranslated sentence
# (brand names like "Sony Computer Entertainment Inc." contain none).
_FUNCTION_WORDS = {
    "the", "and", "of", "on", "to", "can", "be", "is", "are", "you", "your",
    "for", "with", "in", "from", "this", "that", "not", "will", "may", "or",
    "it", "a", "an", "if", "when", "please", "only",
}
_LATIN_RUN_RE = re.compile(r"[A-Za-z][A-Za-z'’-]*(?:[ ,]+[A-Za-z][A-Za-z'’-]*){4,}")


def english_run(text: str) -> str | None:
    """Return an untranslated English sentence fragment inside text, if any."""
    stripped = re.sub(r"@@[^@]*@@|https?://\S+|www\.\S+|&[A-Za-z_]\w*;", " ", text)
    stripped = re.sub(r'"[^"]*"|«[^»]*»|“[^”]*”', " ", stripped)
    for m in _LATIN_RUN_RE.finditer(stripped):
        words = {w.lower().strip("',’-") for w in re.split(r"[ ,]+", m.group(0))}
        if words & _FUNCTION_WORDS:
            return m.group(0)
    return None


def escape_text(text: str) -> str:
    """Escape element text (e.g. <LINE>) without touching valid entity refs."""
    return BARE_AMP_RE.sub("&amp;", text).replace("<", "&lt;")


def escape_attr(text: str, quote: str) -> str:
    """Escape an attribute value for the given delimiter (' or ")."""
    out = escape_text(text)
    if quote == "'":
        return out.replace("'", "&apos;")
    return out.replace('"', "&quot;")


def format_attr(prefix: str, text: str, quote: str) -> str:
    """Return ``name=<q>text<q>`` keeping the file readable.

    ``prefix`` is the ``name=`` part (without the quote). If the text contains
    the current delimiter but not the other one, switch delimiters
    (``value='Ім'я'`` → ``value="Ім'я"``) instead of emitting entities.
    """
    other = '"' if quote == "'" else "'"
    if quote in text and other not in text:
        quote = other
    return f"{prefix}{quote}{escape_attr(text, quote)}{quote}"


PRINTF_RE = re.compile(r"%[-+0 #]*\d*(?:\.\d+)?[sdioxXuc]")


def placeholders(text: str) -> Counter:
    return Counter(PLACEHOLDER_RE.findall(text or ""))


def placeholder_problem(src: str, dst: str) -> str | None:
    """Describe a placeholder change that would break the console, else None.

    printf tokens are positional: same tokens, same order. Named tokens
    (%ALBUM, &btn_back;, @@IMG…@@, @@FONT…@@) may repeat but none may be lost
    or swapped for another (&btn_back; → &btn_enter; changes which button the
    text tells the player to press).
    """
    pa = PRINTF_RE.findall(src or "")
    pb = PRINTF_RE.findall(dst or "")
    if pa != pb:  # order matters: "%s of %d" -> "%d з %s" crashes/garbles
        return f"printf {pa} -> {pb}"
    a, b = placeholders(src), placeholders(dst)
    if a == b:
        return None
    lost = sorted(set(a) - set(b))
    added = sorted(set(b) - set(a))
    if lost or added:
        parts = []
        if lost:
            parts.append(f"lost {lost}")
        if added:
            parts.append(f"added {added}")
        return ", ".join(parts)
    return None


def mask_custom_entities(text: str, allowed: set[str] | None = None) -> tuple[str, set[str]]:
    """Replace PSBBN runtime entities with a parseable marker.

    Returns (masked_text, names_seen). ``allowed`` limits which names are
    masked; unknown names are left alone so the parser reports them.
    """
    seen: set[str] = set()

    def repl(m: re.Match[str]) -> str:
        name = m.group(1)
        if name in XML_STD_ENTITIES:
            return m.group(0)
        if allowed is not None and name not in allowed:
            return m.group(0)
        seen.add(name)
        return f"__ENT_{name}__"

    return CUSTOM_ENTITY_RE.sub(repl, text), seen


def unmask(text: str | None) -> str | None:
    if text is None:
        return None
    return re.sub(r"__ENT_([A-Za-z_][\w.-]*)__", r"&\1;", text)


def parse_psbbn_xml(path: Path, allowed_entities: set[str] | None = None) -> ET.Element:
    raw = path.read_bytes().decode("utf-8")  # raises on invalid UTF-8
    masked, _ = mask_custom_entities(raw, allowed_entities)
    return ET.fromstring(masked.encode("utf-8"))


def local(tag: str) -> str:
    return tag.split("}", 1)[-1]
