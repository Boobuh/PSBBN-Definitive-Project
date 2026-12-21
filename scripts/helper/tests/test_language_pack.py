"""
Regression tests for the Ukrainian PSBBN translation tooling.

Each test pins a bug CosmicScale found in review (issue #641, 2026-12-16)
so it cannot come back:
  * Ukrainian apostrophes / bare "&" breaking XML (25 files in v1.3.0)
  * guide link lists merged into prose (guide_B_3.xml lost its links)
  * fixed guide boxes overflowing their visible line count
  * fonts without Ukrainian letters, macOS ._* files in tarballs (lint)

Run: python3 -m unittest discover -s scripts/helper/tests -v
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

HELPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HELPER))

import psbbn_xmlutil as xu  # noqa: E402


def load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HELPER / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TR = load("translate_psbbn_xml", "translate-psbbn-xml.py")
POLISH = load("polish_guide_xml", "polish-guide-xml.py")
LINT = load("lint_language_pack", "lint-language-pack.py")

HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n<RESOURCE xmlns="http://www.scei.co.jp/bn/2002/">\n'
TAIL = "</RESOURCE>\n"


def parses(text: str) -> bool:
    masked, _ = xu.mask_custom_entities(text)
    try:
        ET.fromstring(masked.encode("utf-8"))
        return True
    except ET.ParseError:
        return False


class EscapingTests(unittest.TestCase):
    def test_apostrophe_switches_delimiter(self):
        self.assertEqual(xu.format_attr("value=", "Ім'я", "'"), 'value="Ім\'я"')

    def test_both_quotes_use_entities(self):
        out = xu.format_attr("value=", "Ім'я \"x\"", "'")
        self.assertTrue(parses(f"<a {out}/>"), out)

    def test_bare_ampersand_escaped_entities_kept(self):
        self.assertEqual(xu.escape_text("& Шульга &btn_enter; &amp;"), "&amp; Шульга &btn_enter; &amp;")

    def test_lt_escaped(self):
        self.assertEqual(xu.escape_text("a < b"), "a &lt; b")


class TranslatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bn = Path(self.tmp.name) / "bn"
        (self.bn / "script" / "utility").mkdir(parents=True)
        (self.bn / "script" / "guide" / "scene").mkdir(parents=True)
        self.old_root = TR.BN_ROOT
        TR.BN_ROOT = self.bn

    def tearDown(self):
        TR.BN_ROOT = self.old_root
        self.tmp.cleanup()

    def test_apply_keeps_xml_well_formed(self):
        f = self.bn / "script" / "utility" / "x.xml"
        f.write_text(
            HEAD
            + "<TEXT id=\"a\" value='Name' />\n"
            + '<TEXT id="b" value="Memory Card" />\n'
            + "<menu><item value=\"Lefty option\"/></menu>\n"
            + '<pad_help circle="Enter" cross="Back"/>\n'
            + '<TEXTAREA id="t"><LINE>Press here please</LINE></TEXTAREA>\n'
            + TAIL,
            encoding="utf-8",
        )
        glossary = {
            "Name": "Ім'я",
            "Memory Card": "Карта пам'яті",
            "Lefty option": "& Шульга",  # MT damage: must still not break XML
            "Enter": "Ввід",
            "Back": "Назад",
            "Press here please": "Натисніть <тут> & далі",
        }
        TR.apply_translations(glossary)
        out = f.read_text(encoding="utf-8")
        self.assertTrue(parses(out), out)
        self.assertIn('circle="Ввід"', out)
        self.assertIn("value=\"Ім'я\"", out)

    def test_guide_scene_lines_left_to_polish(self):
        f = self.bn / "script" / "guide" / "scene" / "g.xml"
        f.write_text(HEAD + '<TEXTAREA id="t"><LINE>Basic Operation</LINE></TEXTAREA>\n' + TAIL, encoding="utf-8")
        TR.apply_translations({"Basic Operation": "Основні операції"})
        self.assertIn("Basic Operation", f.read_text(encoding="utf-8"))

    def test_seed_overrides_cached_mt(self):
        self.assertEqual(TR.load_glossary()["Enter"], "Ввід")

    def test_short_words_and_hash_marked_messages_are_translated(self):
        # 'To', 'On', 'All' (under 4 letters) and '#Play' once stayed English.
        f = self.bn / "script" / "utility" / "s.xml"
        f.write_text(
            HEAD
            + "<TEXT id=\"to\" value='To' />\n<TEXT id=\"on\" value=\"On\" />\n"
            + "<TEXT id=\"kb\" value='%d KB' />\n<TEXT id=\"p\" value='#Play' />\n"
            + "<TEXT id=\"m\" value='#Cannot execute.' />\n<TEXT id=\"c\" value='#FFFFFF' />\n"
            + TAIL,
            encoding="utf-8",
        )
        glossary = TR.load_glossary()
        glossary["Cannot execute."] = "Неможливо запустити."
        self.assertNotIn("#Cannot execute.", TR.pending_strings(glossary))
        TR.apply_translations(glossary)
        out = f.read_text(encoding="utf-8")
        for want in ("value='Кому'", 'value="Увімк."', "value='%d КБ'", "value='#Грати'",
                     "value='#Неможливо запустити.'", "value='#FFFFFF'"):
            self.assertIn(want, out)

    def test_capitalised_labels_stay_capitalised(self):
        # MT lowercased one-word labels ('Play' -> 'грати', 'Start' -> 'старт').
        glossary = json.loads((HELPER / "ukrainian-psbbn-glossary.json").read_text(encoding="utf-8"))
        bad = [k for k, v in glossary.items()
               if k[:1].isupper() and len(k.split()) <= 2 and not k.rstrip().endswith((".", '"'))
               and re.match(r"[а-яіїєґ]", v)]
        self.assertEqual(bad, [])

    def test_hash_body_is_what_mt_sees(self):
        f = self.bn / "script" / "utility" / "h.xml"
        f.write_text(HEAD + "<TEXT id=\"m\" value='#Unknown problem here' />\n" + TAIL, encoding="utf-8")
        self.assertIn("Unknown problem here", TR.collect_strings())


class AuditTests(unittest.TestCase):
    def audit(self, src, dst):
        return TR.audit_glossary({src: dst})

    def test_lost_entity(self):
        self.assertTrue(self.audit("Press &btn_back; to exit.", "Натисніть, щоб вийти."))

    def test_swapped_entity(self):
        self.assertTrue(self.audit("Press &btn_back;.", "Натисніть &btn_enter;."))

    def test_printf_order(self):
        self.assertTrue(self.audit("%s of %d", "%d з %s"))

    def test_leaked_token(self):
        self.assertTrue(self.audit("feega Join", "XYZXYZFEEGATOKENXYZUPPERXYZ Приєднатися"))

    def test_stray_ampersand(self):
        self.assertTrue(self.audit("Left-Handed", "& Шульга"))

    def test_split_apostrophe(self):
        self.assertTrue(self.audit("Key Bindings", "Прив&apos; язки клавіш"))

    def test_partly_untranslated(self):
        self.assertTrue(self.audit(
            "Only one set can be saved on the card. Depending on content, use one.",
            "Only one set can be saved on the card. Залежно від вмісту використовуйте одну.",
        ))

    def test_clean_entry(self):
        self.assertEqual(self.audit("Press &btn_back; to exit.", "Натисніть &btn_back;, щоб вийти."), [])

    def test_committed_glossaries_are_clean(self):
        self.assertEqual(TR.audit_glossary(TR.load_glossary()), [])
        paragraphs = json.loads((HELPER / "ukrainian-guide-paragraphs.json").read_text(encoding="utf-8"))
        self.assertEqual(TR.audit_glossary(paragraphs), [])


class PolishTests(unittest.TestCase):
    MENU = (
        '<TEXTAREA id="textvalue" scrollbar="false" width="346.0" visible="3" fontsize="15">'
        "<LINE>Basic Operation</LINE><LINE>Game Collection</LINE><LINE>Music Channel</LINE></TEXTAREA>"
        '<LINK id="ln_1" href="a.xml"/><LINK id="ln_2" href="b.xml"/><LINK id="ln_3" href="c.xml"/>'
    )

    def test_link_list_keeps_line_structure(self):
        m = POLISH.TEXTAREA_RE.search(self.MENU)
        lines = POLISH.extract_line_bodies(m.group(2))
        segs = POLISH.segment_paragraphs(lines)
        strings = {"Basic Operation": "Основні операції", "Game Collection": "Колекція ігор",
                   "Music Channel": "Музичний канал"}
        inner, strategy = POLISH.build_inner(self.MENU, m.group(1), lines, segs, {}, strings,
                                             width=POLISH.MAX_WIDTH)
        self.assertEqual(strategy, "links:line-by-line")
        self.assertEqual(inner.count("<LINE>"), 3)
        self.assertIn("Колекція ігор", inner)

    def test_item_heights_preserved(self):
        tag = '<TEXTAREA id="t" scrollbar="true" value="4;3;">'
        lines = ['@@FONT r="1"@@ Q.01', "  The game installed on the unit cannot be", "  started", "",
                 '@@FONT r="1"@@ Q.02', "  Cannot connect to network", ""]
        content = tag + "".join(f"<LINE>{x}</LINE>" for x in lines) + '</TEXTAREA><LINK id="ln_1" href="a"/>'
        paras = {"The game installed on the unit cannot be started": "Гру, встановлену на пристрій, неможливо запустити",
                 "Cannot connect to network": "Не вдається під'єднатися до мережі"}
        inner, strategy = POLISH.build_inner(content, tag, lines, [], paras, {}, width=POLISH.MAX_WIDTH)
        self.assertEqual(strategy, "links:items")
        out = re.findall(r"<LINE>(.*?)</LINE>", inner)
        self.assertEqual(len(out), 7)
        self.assertEqual([LINT.line_shape(x) for x in out], [LINT.line_shape(x) for x in lines])
        self.assertIn("під&apos;" if "&apos;" in inner else "під'", inner)

    def test_fixed_box_never_overflows(self):
        tag = '<TEXTAREA id="t" scrollbar="false" visible="2" width="346.0">'
        lines = ["Short English text that fits in", "two lines."]
        segs = POLISH.segment_paragraphs(lines)
        long_ua = "Дуже довгий український переклад " * 6
        inner, strategy = POLISH.build_inner(tag, tag, lines, segs, {segs[0][2]: long_ua}, {},
                                             width=POLISH.MAX_WIDTH)
        self.assertTrue(inner.count("<LINE>") <= 2 or strategy == "fixed->scroll:wrap", strategy)


class LintTests(unittest.TestCase):
    BASE = {
        "guide/scene/menu.xml": (
            '<TEXTAREA id="textvalue" scrollbar="false" visible="2" width="346.0" fontsize="15">'
            "<LINE>Basic Operation</LINE><LINE>Game Collection</LINE></TEXTAREA>"
            '<LINK id="ln_1" href="a.xml"/><LINK id="ln_2" href="a.xml"/>'
        ),
        "guide/scene/a.xml": '<TEXT id="m" value="Press &btn_back; to exit."/>'
                             '<TEXTAREA id="t"><LINE>@@IMG src="../images/x.png" w="1"@@</LINE></TEXTAREA>',
        "utility/u.xml": '<TEXT id="n" value="Name"/>',
    }
    GOOD = {
        "guide/scene/menu.xml": (
            '<TEXTAREA id="textvalue" scrollbar="false" visible="2" width="346.0" fontsize="15">'
            "<LINE>Основні операції</LINE><LINE>Колекція ігор</LINE></TEXTAREA>"
            '<LINK id="ln_1" href="a.xml"/><LINK id="ln_2" href="a.xml"/>'
        ),
        "guide/scene/a.xml": '<TEXT id="m" value="Натисніть &btn_back;, щоб вийти."/>'
                             '<TEXTAREA id="t"><LINE>@@IMG src="../images/x.png" w="1"@@</LINE></TEXTAREA>',
        "utility/u.xml": "<TEXT id=\"n\" value=\"Ім'я\"/>",
    }

    def run_lint(self, pack_files: dict[str, str], extra=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for side, files in (("base", self.BASE), ("pack", pack_files)):
                for rel, body in files.items():
                    p = root / side / "script" / rel
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text(HEAD + body + "\n" + TAIL, encoding="utf-8")
                img = root / side / "script" / "guide" / "images" / "x.png"
                img.parent.mkdir(parents=True, exist_ok=True)
                if side == "base" or not (extra or {}).get("drop_image"):
                    img.write_bytes(b"png")
            if (extra or {}).get("junk"):
                (root / "pack" / "script" / "._menu.xml").write_bytes(b"\x00\x05")
            report = LINT.Report()
            LINT.lint(root / "base", root / "pack", report, check_font=False)
            return set(report.errors), report

    def test_clean_pack_passes(self):
        errors, report = self.run_lint(self.GOOD)
        self.assertEqual(errors, set(), report.errors)

    def test_apostrophe_breaks_xml(self):
        bad = dict(self.GOOD, **{"utility/u.xml": "<TEXT id=\"n\" value='Ім'я'/>"})
        self.assertIn("XML001", self.run_lint(bad)[0])

    def test_merged_link_list(self):
        bad = dict(self.GOOD, **{"guide/scene/menu.xml": self.GOOD["guide/scene/menu.xml"].replace(
            "<LINE>Основні операції</LINE><LINE>Колекція ігор</LINE>", "<LINE>Основні операції Колекція ігор</LINE>")})
        self.assertIn("LINK002", self.run_lint(bad)[0])

    def test_changed_href(self):
        bad = dict(self.GOOD, **{"guide/scene/menu.xml": self.GOOD["guide/scene/menu.xml"].replace(
            'id="ln_2" href="a.xml"', 'id="ln_2" href="b.xml"')})
        self.assertIn("ATTR001", self.run_lint(bad)[0])

    def test_missing_image(self):
        self.assertIn("LINK001", self.run_lint(self.GOOD, {"drop_image": True})[0])

    def test_lost_placeholder(self):
        bad = dict(self.GOOD, **{"guide/scene/a.xml": self.GOOD["guide/scene/a.xml"].replace("&btn_back;", "")})
        self.assertIn("PH001", self.run_lint(bad)[0])

    def test_leak(self):
        bad = dict(self.GOOD, **{"utility/u.xml": '<TEXT id="n" value="XYZXYZFEEGATOKENXYZUPPERXYZ"/>'})
        self.assertIn("LEAK001", self.run_lint(bad)[0])

    def test_overflow(self):
        bad = dict(self.GOOD, **{"guide/scene/menu.xml": self.GOOD["guide/scene/menu.xml"].replace(
            "<LINE>Колекція ігор</LINE>", "<LINE>Колекція</LINE><LINE>ігор</LINE>")})
        errors = self.run_lint(bad)[0]
        self.assertTrue({"FIT001", "LINK002"} <= errors, errors)

    def test_partly_untranslated(self):
        bad = dict(self.GOOD, **{"utility/u.xml": '<TEXT id="n" value="Ім&apos;я: please enter the name of you"/>'})
        self.assertIn("TR002", self.run_lint(bad)[0])

    def test_macos_junk(self):
        self.assertIn("FILE003", self.run_lint(self.GOOD, {"junk": True})[0])


class KeptEnglishLintTests(unittest.TestCase):
    def run_lint(self, ukr_value: str, eng_value: str = "To", rus_value: str = "Кому") -> set[str]:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for lang, value in (("eng", eng_value), ("rus", rus_value), ("ukr", ukr_value)):
                p = root / lang / "script" / "mailer" / "main.xml"
                p.parent.mkdir(parents=True)
                p.write_text(HEAD + f"<TEXT id=\"msgmailer_write_item_to\"\tvalue='{value}' />\n" + TAIL,
                             encoding="utf-8")
            report = LINT.Report()
            LINT.lint_kept_english(root / "eng", root / "ukr", report)
            return set(report.warnings)

    def test_word_russian_localises_is_flagged(self):
        self.assertIn("TR003", self.run_lint("To"))

    def test_localised_word_passes(self):
        self.assertEqual(self.run_lint("Кому"), set())

    def test_deliberate_keep_passes(self):
        self.assertEqual(self.run_lint("OK", "OK", "ОК"), set())


if __name__ == "__main__":
    unittest.main()
