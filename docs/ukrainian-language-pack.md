# Ukrainian PSBBN Language Pack — Build, Check & Host Guide

This fork adds Ukrainian to the **PSBBN Definitive Project installers** and builds the on-console
**`language-pak-ukr`** archive, the same kind of package used for English, Russian and the other languages.

## Overview

| Layer | Files | Status |
|-------|-------|--------|
| Installer UI | `scripts/assets/lang/ukr.txt`, `changelog_{main,patch}_ukr.txt` | Done; follows the latest English key order and layout |
| Windows launcher | `scripts/PSBBN-Launcher-For-Windows.ps1` (`uk*` → `ukr`, `ukr` string block) | Done |
| Installer wiring | `PSBBN-Definitive-Patch.sh`, `scripts/{PSBBN,Game,HOSDMenu}-Installer.sh`, `scripts/Extras.sh`, `CHANGE_LANGUAGE_19` in every `lang/*.txt` | Done, same places as Russian (`bb31904`) |
| README | `README-UKR.md` | Done; every English section anchor works |
| OPL | `scripts/assets/OPL/LNG/lang_Ukrainian.lng` + `font_Ukrainian.ttf` | Built from RiptOPL v1.0.8 labels (`build-opl-lng.py`) |
| POPStarter | `scripts/assets/POPStarter/ukr/{man.xml,1.png,2.png}` | Done (IGR `.TM2` removed, as upstream did in `336c162`) |
| **PSBBN console UI** | `language-pak-ukr-vX.Y.Z.tar.gz`, `bnupdate-ukr-vX.Y.Z.tar.gz` | Built locally; **not committed**, hosted on Archive.org by CosmicScale |
| Console images / textures | 31 of 32 PNG/TM2 files (guide, mailer, keyboard help) | Rendered from the v5.1 templates by `render-ukrainian-images.py`; `about.png` stays English, as in Russian |

The installers look for `language-pak-ukr-vX.Y.Z.tar.gz` on Archive.org and **prefer a local copy in
`scripts/assets/`** when it is the same version or newer. That is how this fork installs Ukrainian until
CosmicScale hosts the pack.

The pack version lives in [`scripts/helper/UKR_PACK_VERSION`](../scripts/helper/UKR_PACK_VERSION).

---

## Fonts

PSBBN packs ship only `fonts/SGR_SCE.PST`. The Ukrainian pack uses the
[fixed `SGR_SCE.PST`](https://github.com/user-attachments/files/36454054/SGR_SCE.PST.zip) CosmicScale posted
in [#641](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/641) on 2026-12-16 (it adds the
Ukrainian letters `Ґ ґ Є є І і Ї ї` and `’`). `prepare-ukrainian-fonts.sh` downloads it, checks its sha256 and
installs only that file. Modern PSBBN reads unencrypted TTF data with a `.PST` extension.

The pack lint checks every character used in the XML against this font (`FONT001`).

---

## Quick start

```bash
./scripts/helper/setup-translation-workspace.sh   # clone Language-Packs eng/, fonts, apply glossaries, build
./scripts/helper/ci-check.sh --pack               # every check below, ~3 s once the workspace exists
```

`setup-translation-workspace.sh` pulls:

- [PSBBN-Definitive-Project-Language-Packs](https://github.com/CosmicScale/PSBBN-Definitive-Project-Language-Packs) `eng/`: the English XML base
- [PSBBN-translation-pack-v5.1.zip](https://github.com/user-attachments/files/36220544/PSBBN-translation-pack-v5.1.zip): image templates and the example `bnupdate`
- `language-pak-eng-v1.1.0.tar.gz`: reference `__linux.1` / `__linux.5` layout

and creates (all gitignored):

```
translations/
  PSBBN_Ukrainian/opt0/bn/   ← generated from eng/ + committed glossaries
  PSBBN-Definitive-Project-Language-Packs/
  image-templates/
  reference/
  riptopl/                   ← cached RiptOPL _base.yml for build-opl-lng.py
  output/                    ← built tarballs
```

### Translation pipeline

Translations live in committed glossaries, never in the generated XML:

| Step | Script | Source of truth |
|------|--------|-----------------|
| UI strings (`value`, `label`, `close`, pad-help attributes, `<LINE>`) | `translate-psbbn-xml.py --apply-only --include-japanese` | `ukrainian-psbbn-glossary.json` |
| Guide / feega-guide paragraphs | `polish-guide-xml.py --apply --offline` | `ukrainian-guide-paragraphs.json` |
| OPL language file | `build-opl-lng.py` | `opl/Ukrainian.yml` (RiptOPL format) |
| README anchors | `sync-readme-anchors.py README-UKR.md` | `README.md` headings |
| Guide pictures and textures | `render-ukrainian-images.py` | `ukrainian-image-text.json` |

Words under four letters are never machine-translated: pin them in `SEED` at the top of `translate-psbbn-xml.py` (the `TR003` lint lists any that Russian localises). Messages PSBBN marks with a leading `#` are translated without the mark, which is kept.

`translate-psbbn-xml.py` without `--apply-only` machine-translates new strings into the glossary; its
audit refuses to write a glossary with broken placeholders, MT debris (`XYZ…XYZ`, `__PH0__`), split
apostrophes or half-English text unless you pass `--force`.

`polish-guide-xml.py` keeps guide layouts intact:

- link lists (`<LINK id="ln_N">` → N-th `<LINE>`) are translated line by line, so every link still opens the right line
- lists with per-item heights (`TEXTAREA value="4;3;3;…"`) keep each item's line count
- fixed boxes (`scrollbar="false"`) are wrapped to the English width; if Ukrainian still does not fit, the box gets a scrollbar (the fix Russian uses)

### Pictures and textures

`render-ukrainian-images.py` writes the 31 language-specific pictures into the pack (it needs
`translations/image-templates/` from the v5.1 translation pack; setup and `ci-check.sh --pack` run it
when the templates are there). For each picture it:

- starts from the English picture, so icons, borders and the circle/cross variants stay exactly as shipped
- erases each English text layer (template background for guide PNGs; the bar's own colour for textures)
- draws the Ukrainian text with the template layer's font, size, colour, spacing and alignment.
  Labels that English centred by hand in a table cell are centred again. Text shrinks (to 75 % at most)
  only where a border, a leader line or another label is in the way, and multi-line legends are re-wrapped
- saves a 256-colour PNG, or a `.tm2` that keeps the English headers and palette

Text is in `ukrainian-image-text.json` (English → Ukrainian, `\n` = line break, leading spaces leave room
for a button glyph). Per-picture fixes (variants, colours, one-off wording) are the `JOBS` options at the top
of the script. A missing translation, or text that still does not fit, fails the run.

```bash
./scripts/helper/render-ukrainian-images.py --list            # every English string, its room, centred or not
./scripts/helper/render-ukrainian-images.py --preview /tmp/p  # English|Ukrainian side by side per picture
```

Fonts: Arial (macOS) or Liberation Sans (`fonts-liberation`), which has the same metrics.

### Build the console pack

```bash
./scripts/helper/build-language-pak.sh      # → translations/output/language-pak-ukr-v$(cat scripts/helper/UKR_PACK_VERSION).tar.gz
./scripts/helper/build-bnupdate.sh          # → translations/output/bnupdate-ukr-v….tar.gz (on-console test)
```

Both run the pack lint first and refuse to build on errors (`PSBBN_SKIP_LINT=1` overrides, for
experiments only). Archives are made with `COPYFILE_DISABLE=1` and exclude `._*` / `.DS_Store`.
`build-bnupdate.sh` lints the finished archive again and deletes it if it fails.

Archive layout (matches official packs):

```
__linux.1/          locale / X11 (from reference)
__linux.4/bn/       PSBBN UI (from opt0/bn)
__linux.5/          netfront prefs (from reference)
```

### On-console test

1. Copy `bnupdate-ukr-vX.Y.Z.tar.gz` to a **FAT32** USB as **`bnupdate.tar.gz`**.
2. On the PS2 (telnet `root` / `password`, or PS2 Linux): plug in the USB and run **`bnupdate`**.
3. In PSBBN: **SELECT** → **Top Menu** to reload the UI.

See [#299](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/299),
[#509](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/509) and
[#515](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/515).

### Install through the installers

1. Copy `language-pak-ukr-vX.Y.Z.tar.gz` to `scripts/assets/` (gitignored), or run
   `./scripts/helper/ensure-ukrainian-language-pak.sh`, which builds it there if it is missing.
2. Use a Ukrainian system locale (`uk_UA.UTF-8`; the Windows launcher maps `uk*` too), or pick
   **Extras → Change Language → Українська**.
3. The installer finds no remote Ukrainian pack, installs the local one and writes `LANG = ukr` to
   `OPL/version.txt`. OPL is set to `Ukrainian`; OSDMenu has no Ukrainian and stays English.

---

## Checks and lints

Run them all with `scripts/helper/ci-check.sh [--pack]`; CI runs the same script
(`.github/workflows/ukrainian-checks.yml`).

| Tool | What it catches |
|------|-----------------|
| `lint-language-pack.py <dir or tarball>` | XML that does not parse (Ukrainian `'` inside `value='…'`, bare `&`), changed hrefs/ids/structure vs English, missing link targets, link lists whose line count or shape differs from English, fixed boxes that overflow, lost placeholders (`%s`, `&btn_enter;`, `@@FONT@@`), MT debris, untranslated or half-English text, values still English that Russian localises (`TR003`: short words like To/On/All and `#`-marked messages), glyphs missing from `SGR_SCE.PST`, macOS `._*` files, pictures that other packs localise but are still English (`IMG001`) or have changed format/size (`IMG002`) |
| `lint-installer-lang.py --lang ukr` | `ukr.txt` keys/order/variables/URLs vs `eng.txt`, changelog layout, launcher block and locale switch, README anchors and images, `] (` broken links, links that exist only in the translation, installer wiring (every script Russian touches) |
| `build-opl-lng.py --check` | `lang_Ukrainian.lng` out of date with `opl/Ukrainian.yml`, labels missing from RiptOPL v1.0.8, printf placeholders, indentation, font coverage |
| `sync-readme-anchors.py README-UKR.md --check` | README sections without an English anchor |
| `render-ukrainian-images.py` | a picture string without a translation, or Ukrainian text that does not fit its table cell or runs into a border or label |
| `python3 -m unittest discover -s scripts/helper/tests` | 40 regression tests, one per bug found in review |

Broken links inherited from `README.md` itself are reported as warnings, not errors.

---

## Version numbering

`language-pak-ukr-vMAJOR.MINOR.PATCH.tar.gz`: bump **PATCH** for string fixes, **MINOR** for new
screens or fonts, **MAJOR** for a new PSBBN Definitive Patch baseline. Change `UKR_PACK_VERSION` only.

---

## Hosting on Archive.org

Official packs live in the [psbbn-definitive-patch-v4.1](https://archive.org/download/psbbn-definitive-patch-v4.1)
item. Language packs and `bnupdate` are **not committed to GitHub**: send CosmicScale a fresh
`bnupdate.tar.gz` in [#641](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/641) for review,
as was done for [Hungarian #524](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/524) and
[Russian #627](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/627).

The slim PR ([#755](https://github.com/CosmicScale/PSBBN-Definitive-Project/pull/755)) carries only:
`ukr.txt`, the two changelogs, the launcher, `README-UKR.md`, `POPStarter/ukr/`, `OPL/LNG/lang_Ukrainian.lng`
+ `font_Ukrainian.ttf`, and the installer wiring.

---

## Checklist before release

- [x] Fixed `SGR_SCE.PST` from #641 (2026-12-16) is the only font in the pack; lint checks glyph coverage
- [x] All 214 scene XML files parse (13 xmllint failures are runtime entities, same as English)
- [x] Guide link lists keep English line counts and every link target exists
- [x] Fixed guide boxes fit or scroll; no overflow errors
- [x] Installer files follow the latest English (`ukr.txt`, changelogs, launcher, README-UKR)
- [x] `lang_Ukrainian.lng` built from RiptOPL v1.0.8 labels (1153/1346 translated; 109 of the rest are RetroAchievements-only)
- [x] POPStarter IGR `.TM2` removed
- [x] Installer wiring for `ukr` (patch locale, installers, Extras menu, `CHANGE_LANGUAGE_19`)
- [x] Console images / textures translated (31 files: guide PNGs, `feegaicon.png`, mailer and keyboard-help `.tm2`; `about.png` keeps its English trademark notices, as Russian does)
- [ ] Native review of channel XML and the 193 English-fallback OPL strings
- [ ] Hardware pass: spacing with the new font, guide boxes, `sysconf.xml` "Повний екран", mailer and on-screen keyboard textures
- [ ] Installs cleanly via installer **and** Extras language change; `LANG = ukr` in `OPL/version.txt`
- [ ] Send CosmicScale `bnupdate-ukr-v1.4.0.tar.gz` for Archive.org review

---

## Useful upstream links

- [Translation Pack + README (#299)](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/299)
- [Language packs repo](https://github.com/CosmicScale/PSBBN-Definitive-Project-Language-Packs)
- [RiptOPL languages](https://github.com/NathanNeurotic/RiptOPL/releases/tag/v1.0.8)
- [bnupdate.tar.gz creation (#509)](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/509)
- [Network-based translation testing (#515)](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/515)
- [Translation onboarding (#603)](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/603)
- [Ukrainian translation (#641)](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/641)
