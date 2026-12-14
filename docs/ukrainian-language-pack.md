# Ukrainian PSBBN Language Pack — Build & Host Guide

This fork adds full Ukrainian support to the **PSBBN Definitive Project installers**. The on-console PSBBN UI still needs a **`language-pak-ukr`** archive — the same kind of package used for English, French, German, and other languages.

## Overview

| Layer | What it is | Status in this fork |
|-------|------------|---------------------|
| Installer UI | `scripts/assets/lang/ukr.txt`, Windows launcher strings | Done |
| OPL / POPStarter / Extras | Localized launcher assets | Done |
| **PSBBN console UI** | `language-pak-ukr-vX.Y.Z.tar.gz` | **Auto-built and installed** |

Installers look for:

```
https://archive.org/download/psbbn-definitive-patch-v4.1/language-pak-ukr-vX.Y.Z.tar.gz
```

This fork **builds the pack automatically** when you run the patch toolkit with Ukrainian locale, install PSBBN in Ukrainian, or change language to Ukrainian in Extras. The tarball is copied to:

```
scripts/assets/language-pak-ukr-vX.Y.Z.tar.gz
```

The installer prefers a **local** tarball when it is equal to or newer than the remote version.

---

## Important: Ukrainian Cyrillic needs custom fonts

PSBBN `_SCE` fonts include basic Cyrillic (`U+0410–U+044F`) but spacing can look wrong, and some Ukrainian letters need a proper Cyrillic set.

### Preferred: CosmicScale custom Cyrillic (issue #641)

On **2026-09-08** CosmicScale posted a custom Cyrillic font pack for testing (same fonts used with the Russian work):

- [fonts.zip](https://github.com/user-attachments/files/31954773/fonts.zip) — `RM_SCE.PST`, `SGR_SCE.PST`, `SRGR_SCE.PST`

```bash
./scripts/helper/prepare-ukrainian-fonts.sh   # downloads CosmicScale zip + fills SE slots
./scripts/helper/build-language-pak.sh 1.2.0
./scripts/helper/build-bnupdate.sh 1.2.0
```

**Unblocked (2026-12-11):** CosmicScale shipped improved English + [Language-Packs](https://github.com/CosmicScale/PSBBN-Definitive-Project-Language-Packs) (`eng/`). Rebase Ukrainian XML on that base before the final `bnupdate` / slim PR.

### Automated font build

```bash
# Requires FontForge for SE merge path (optional); wget/unzip for CosmicScale fonts
sudo apt install fontforge unzip wget

./scripts/helper/prepare-ukrainian-fonts.sh
```

This script:

1. Downloads CosmicScale [custom Cyrillic SCE fonts](https://github.com/user-attachments/files/31954773/fonts.zip) from [#641](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/641)
2. Installs `RM_SCE.PST` / `SGR_SCE.PST` / `SRGR_SCE.PST` into the workspace
3. Fills SE1/SE2 slots via FontForge merge (if available) or Noto Sans fallback

Modern PSBBN accepts **unencrypted TTF data** with a `.PST` extension — no re-encryption needed.

### Manual workflow (FontForge GUI)

See [BeLANzO666’s font merge video](https://youtu.be/VuQ_pJyxTQA) and [NotALuckyPey’s font research](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/299#issuecomment-4070953125):

1. Decrypt original fonts with `scripts/helper/fonts/PSTDecrypt.c` if needed
2. Open an `_SCE.TTF` file in FontForge
3. Merge missing Ukrainian codepoints from Noto Sans
4. Export as `{NAME}.PST` into `opt0/bn/fonts/`

### Font files PSBBN uses

| Pattern | Role |
|---------|------|
| `*_SCE.PST` | Main menu fonts (required) — **use CosmicScale Cyrillic** |
| `*_SE1.PST`, `*_SE2.PST` | Secondary screens, extended Latin symbols |

Install path on the console: `__linux.4/bn/fonts/` (packaged automatically by `build-language-pak.sh`).

---

## Quick start

### Automatic (installers)

When you launch the patch toolkit with a Ukrainian locale (`uk_UA`, etc.), install PSBBN in Ukrainian, or pick **Ukrainian** in Extras → Change Language, the toolkit automatically:

1. Builds `language-pak-ukr` locally (via `ensure-ukrainian-language-pak.sh`) if needed
2. Installs the pack to `__linux.1`, `__linux.4`, and `__linux.5` on the drive — same path as French/German/etc.
3. Sets `LANG = ukr` and `LANG_VER` in `OPL/version.txt`
4. Applies OPL / wLaunchELF / POPSLoader Ukrainian settings (via `apply-launcher-language.sh`)

No manual Extras step is required after a fresh Ukrainian install.

### Manual workspace setup

```bash
# curl/wget + unzip; FontForge optional for SE font merge
./scripts/helper/setup-translation-workspace.sh
```

This also runs font prep and builds the language pack tarball.

This pulls:

- [PSBBN-Definitive-Project-Language-Packs](https://github.com/CosmicScale/PSBBN-Definitive-Project-Language-Packs) `eng/` — English XML/data base (v5.1 / open-bn)
- [PSBBN-translation-pack-v5.1.zip](https://github.com/user-attachments/files/36220544/PSBBN-translation-pack-v5.1.zip) — image templates + example `bnupdate`
- `language-pak-eng-v1.1.0.tar.gz` — reference `__linux.1` / `__linux.5` partition layout

And creates:

```
translations/
  PSBBN_Ukrainian/     ← edit opt0/bn/ here (from Language-Packs eng/)
  PSBBN-Definitive-Project-Language-Packs/
  image-templates/
  reference/           ← __linux.1, __linux.4, __linux.5 from English pack
  output/              ← built tarballs
```

### 2. Translate

Work inside `translations/PSBBN_Ukrainian/opt0/bn/`.

| Type | Location | Notes |
|------|----------|-------|
| XML UI strings | `script/**/*.xml` | Edit text in `label=`, `value=`, `< LINE >` blocks. Keep lines short — PSBBN shrinks long text. |
| Guide | `script/guide/`, `script/feegaguide/` | Many scene XML files + PNG screenshots. After XML MT, run `./scripts/helper/polish-guide-xml.py --apply` to join line-by-line MT into full paragraphs and rewrap (avoids PSBBN font shrink / cut-off). |
| Textures | `data/tex/`, `script/**/texture/` | `.tm2` via [TM2Toolkit](https://github.com/CosmicScale/TM2Toolkit) |
| Binaries | `bn`, `modules/player.so` | Hex-edit hardcoded strings (see upstream README) |
| Keyboard help | `data/skb/tex/help/` | Use `swkb` templates from translation pack |

**Encoding:** save XML as **UTF-8**. Test every file on real hardware — invalid XML will not load.

**On-console test (while translating)** — CosmicScale guide on [#299](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/299):

1. Build a PS2-compatible archive (this fork): `./scripts/helper/build-bnupdate.sh`  
   → `translations/output/bnupdate-ukr-vX.Y.Z.tar.gz`  
   Uses `tar --format=ustar … opt0` (same layout as [#509](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/509); prefer **ustar** over the issue-body `v7` example).
2. Copy to a **FAT32** USB as **`bnupdate.tar.gz`** (root of the drive).
3. On the PS2: Ethernet + telnet as `root` / `password`, plug in USB, run **`bnupdate`**.  
   (No network? Boot PS2 Linux with Circle, same command — see #299.)
4. In PSBBN: **SELECT** → **Top Menu** to refresh the UI and load the new strings.
5. Do **not** treat GitHub-hosted language packs as the official channel — CosmicScale hosts finished packs on Archive.org.

Also: [onboarding #603](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/603), [network bnupdate #515](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/515).

**Upstream process (#299):** auto-translate XML → native review → manual user-guide edit → UI spacing → images/textures → README (AI + native review). English v5.1 base is live; open-bn means binary `bn`/`player.so` hex edits are no longer required.

### 3. Build the language pack

```bash
./scripts/helper/build-language-pak.sh 1.0.0
```

This produces:

```
translations/output/language-pak-ukr-v1.0.0.tar.gz
scripts/assets/language-pak-ukr-v1.0.0.tar.gz   ← auto-copied for local installs
```

**Archive layout** (matches official language packs):

```
__linux.1/          locale / X11 (from reference unless you translate)
__linux.4/bn/       main PSBBN UI (from your opt0/bn translation)
__linux.5/          netfront prefs (from reference unless you translate)
```

The build script maps `opt0/bn/` → `__linux.4/bn/` automatically.

### 4. Test with this fork

1. Set system locale to Ukrainian (`uk_UA.UTF-8`) or pick **Ukrainian** in **Extras → Change Language**.
2. Run **Install PSBBN** or **Update PS2 System Software**.
3. Confirm the installer downloads or skips remote fetch and installs your local tarball.

---

## Version numbering

Use semver in the filename:

```
language-pak-ukr-vMAJOR.MINOR.PATCH.tar.gz
```

Bump **PATCH** for string fixes, **MINOR** for new channels/screens, **MAJOR** for PSBBN Definitive Patch baseline changes.

Keep roughly aligned with other packs on Archive.org (e.g. `language-pak-eng-v1.1.0`).

---

## Hosting on Archive.org

Official releases live in the [psbbn-definitive-patch-v4.1](https://archive.org/download/psbbn-definitive-patch-v4.1) item.

To publish `language-pak-ukr`:

1. Finish translation + font work and test on hardware.
2. Coordinate with [CosmicScale](https://github.com/CosmicScale) via a GitHub issue (see how [Hungarian #524](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/524) or [Russian #627](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/627) were handled).
3. Attach `language-pak-ukr-vX.Y.Z.tar.gz` — upstream typically uploads it to Archive.org for you.

**Self-hosting (fork only):** change `URL` in `PSBBN-Definitive-Patch.sh`, `PSBBN-Installer.sh`, and `Extras.sh` to your mirror, or rely on `scripts/assets/` for personal/testing use.

---

## Checklist before release

- [x] Custom Cyrillic fonts (CosmicScale #641 `fonts.zip` SCE set) installed in workspace / pack v1.3.0 — **verify spacing on PS2**
- [ ] All primary channels translated (Game Collection, Music, Photo, Movie, Internet)
- [ ] Guide + troubleshooting scenes checked for text overflow
- [ ] `sysconf.xml` screen-size strings tested (`Повний екран` for full-screen mode)
- [x] POPStarter / OPL Ukrainian assets present in this repo (`lang_Ukrainian.lng` + `font_Ukrainian.ttf`)
- [x] Rebase workspace on CosmicScale English v5.1 / Language-Packs `eng/` (2026-12-11)
- [x] User-guide / feega-guide paragraph polish (`polish-guide-xml.py` — join MT lines → wrap) — **still needs PS2 hardware check**
- [ ] Native review of remaining channel XML (non-guide) + hardware overflow pass
- [ ] `language-pak-ukr-v1.3.0.tar.gz` installs cleanly via installer **and** Extras language change
- [ ] Version recorded in `OPL/version.txt` as `LANG = ukr` after install
- [x] `README-UKR.md` for CosmicScale slim PR list
- [ ] Send CosmicScale a fresh `bnupdate.tar.gz` for Archive.org review when fonts + EN rebase look good on hardware

---

## Useful upstream links

- [Translation Pack + README (issue #299)](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/299)
- [Language packs repo](https://github.com/CosmicScale/PSBBN-Definitive-Project-Language-Packs)
- [bnupdate.tar.gz creation (#509)](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/509)
- [Network-based translation testing (#515)](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/515)
- [Translation onboarding (#603)](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/603)
- [Ukrainian translation (#641)](https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/641)
