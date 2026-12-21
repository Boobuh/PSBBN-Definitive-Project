"""
Regression tests for the installer-side Ukrainian files (PR #755 review):
  * README-UKR in-page links must reach English section anchors
  * "] (" machine-translation spacing breaks Markdown links
  * a language must be wired into every installer script, as Russian is
  * lang_Ukrainian.lng must follow RiptOPL's label order with intact placeholders

Run: python3 -m unittest discover -s scripts/helper/tests -v
"""

from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

HELPER = Path(__file__).resolve().parents[1]
ROOT = HELPER.parents[1]


def load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HELPER / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


INST = load("lint_installer_lang", "lint-installer-lang.py")
SYNC = load("sync_readme_anchors", "sync-readme-anchors.py")
try:
    OPL = load("build_opl_lng", "build-opl-lng.py")
except SystemExit:  # PyYAML missing
    OPL = None


ENG_MD = """# Project

- [Music Installer](#install-music) and [Photo Channel](#photo-channel)

## Install Music

Text.

## Photo Channel

More text.
"""


class ReadmeTests(unittest.TestCase):
    def lint(self, text: str) -> list[str]:
        with tempfile.TemporaryDirectory() as d:
            readme = Path(d) / "README-UKR.md"
            readme.write_text(text, encoding="utf-8")
            report = INST.Report()
            orig = INST.ROOT
            eng = Path(d) / "README.md"
            eng.write_text(ENG_MD, encoding="utf-8")
            INST.ROOT = Path(d)
            try:
                INST.lint_readme(readme, report)
            finally:
                INST.ROOT = orig
            return report.errors

    def test_translated_slugs_are_rewritten_to_english(self):
        ukr = ENG_MD.replace("[Music Installer](#install-music)", "[Музика](#встановити-музику)")
        ukr = ukr.replace("## Install Music", "## Встановити музику").replace("## Photo Channel", "## Фотоканал")
        ukr = ukr.replace("(#photo-channel)", "(#фотоканал)")
        fixed, problems = SYNC.sync(ukr, ENG_MD)
        self.assertEqual(problems, [])
        self.assertIn("(#install-music)", fixed)
        self.assertIn('<a name="photo-channel"></a>', fixed)
        self.assertEqual(self.lint(fixed), [])

    def test_unsynced_translation_is_reported(self):
        ukr = ENG_MD.replace("## Install Music", "## Встановити музику").replace("## Photo Channel", "## Фотоканал")
        errors = self.lint(ukr)
        self.assertTrue(any("install-music" in e for e in errors), errors)

    def test_space_before_link_target_is_an_error(self):
        errors = self.lint(ENG_MD.replace("](#photo-channel)", "] (#photo-channel)"))
        self.assertTrue(any("'] ('" in e for e in errors), errors)

    def test_external_link_not_in_english_is_an_error(self):
        errors = self.lint(ENG_MD + "\n[x](https://u0.link)\n")
        self.assertTrue(any("u0.link" in e for e in errors), errors)


class WiringTests(unittest.TestCase):
    def test_ukrainian_is_wired_like_russian(self):
        for lang in ("rus", "ukr"):
            report = INST.Report()
            INST.lint_wiring(lang, report)
            self.assertEqual(report.errors, [], lang)

    def test_unwired_language_is_reported(self):
        report = INST.Report()
        INST.lint_wiring("zzz", report)
        joined = "\n".join(report.errors)
        for where in ("PSBBN-Definitive-Patch.sh", "PSBBN-Installer.sh", "Game-Installer.sh",
                      "HOSDMenu-Installer.sh", "Extras.sh"):
            self.assertIn(where, joined)


@unittest.skipIf(OPL is None, "PyYAML not installed")
class OplLngTests(unittest.TestCase):
    BASE = [
        {"label": "LOCALE", "string": "English (internal)"},
        {"label": "SAVED", "string": "Saved %d of %s"},
        {"label": "SUB", "string": "      Internal HDD"},
        {"label": "PCT", "string": "Copying %s... %d%%"},
    ]

    def test_clean_translation(self):
        tr = {"LOCALE": "Ukrainian", "SAVED": "Збережено %d з %s", "SUB": "      Внутрішній HDD",
              "PCT": "Копіювання %s... %d%%"}
        self.assertEqual(OPL.problems(self.BASE, tr), [])

    def test_placeholder_order_and_percent(self):
        bad = OPL.problems(self.BASE, {"SAVED": "%s: %d", "PCT": "Копіювання %s... %d%"})
        self.assertEqual(len(bad), 2, bad)

    def test_indentation_and_unknown_label(self):
        bad = OPL.problems(self.BASE, {"SUB": "Внутрішній HDD", "GONE": "x"})
        self.assertTrue(any("indentation" in b for b in bad))
        self.assertTrue(any("GONE" in b for b in bad))

    def test_render_keeps_line_per_label(self):
        text = OPL.render(self.BASE, {"comments": "a\nb", "translations": {"SAVED": "Збережено %d з %s"}})
        lines = text.splitlines()
        self.assertEqual(lines[:2], ["# a", "# b"])
        self.assertEqual(lines[2:], ["English (internal)", "Збережено %d з %s", "      Internal HDD",
                                     "Copying %s... %d%%"])

    def test_committed_file_matches_source(self):
        cache = OPL.BASE_CACHE
        if not cache.exists():
            self.skipTest("RiptOPL base not cached (run build-opl-lng.py once)")
        base = OPL.load_base(None)
        src = OPL.yaml.safe_load(OPL.SOURCE.read_text(encoding="utf-8"))
        self.assertEqual(OPL.problems(base, src["translations"]), [])
        self.assertEqual(OPL.OUTPUT.read_text(encoding="utf-8"), OPL.render(base, src))


class BuildScriptTests(unittest.TestCase):
    def test_builds_default_to_the_pinned_pack_version(self):
        # build-language-pak.sh without an argument once built v1.0.0, which the
        # installers then ignored in favour of an older local pack.
        for script in ("build-language-pak.sh", "build-bnupdate.sh"):
            text = (HELPER / script).read_text(encoding="utf-8")
            line = next(ln for ln in text.splitlines() if ln.startswith("VERSION="))
            self.assertIn("UKR_PACK_VERSION", line, script)

    def test_tooling_json_is_not_gitignored(self):
        import subprocess

        for name in ("ukrainian-psbbn-glossary.json", "ukrainian-guide-paragraphs.json",
                     "ukrainian-image-text.json"):
            res = subprocess.run(["git", "check-ignore", "-q", str(HELPER / name)], cwd=ROOT)
            self.assertNotEqual(res.returncode, 0, f"{name} is gitignored")


if __name__ == "__main__":
    unittest.main()
