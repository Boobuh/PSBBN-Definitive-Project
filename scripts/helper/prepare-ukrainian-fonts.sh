#!/usr/bin/env bash
#
# Prepare PSBBN fonts with Ukrainian Cyrillic support.
# Writes .PST files into the translation workspace using Noto Sans.
#
# Modern PSBBN accepts unencrypted TrueType data with a .PST extension.
# If FontForge can open the stock PSBBN fonts, glyphs are merged; otherwise
# Noto Sans is copied for each required PSBBN font slot.
#
# Usage: ./scripts/helper/prepare-ukrainian-fonts.sh

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FONTS_DIR="${ROOT}/scripts/helper/fonts"
WORKSPACE="${ROOT}/translations"
WORK="${WORKSPACE}/fonts-work"
OUTPUT="${WORKSPACE}/PSBBN_Ukrainian/opt0/bn/fonts"
DECRYPTED_URL="https://github.com/user-attachments/files/26038234/decryptedFonts.tar.gz"
NOTO_URL="https://raw.githubusercontent.com/notofonts/noto-fonts/main/hinted/ttf/NotoSans/NotoSans-Regular.ttf"

PST_NAMES=(
    MBDB_SE1 MBDB_SE2 MBR_SE1 MBR_SE2 REB_SE1 REB_SE2
    RM_SCE RM_SE1 RM_SE2 SGB_SE1 SGB_SE2
    SGR_SCE SGR_SE1 SGR_SE2 SRGB_SE1 SRGB_SE2 SRGR_SCE SRGR_SE1 SRGR_SE2
)

mkdir -p "${WORK}" "${OUTPUT}"

resolve_donor_font() {
    local dest="${WORK}/NotoSans-Regular.ttf"

    if [[ -f "${dest}" && -s "${dest}" ]]; then
        echo "${dest}"
        return 0
    fi

    rm -f "${dest}"

    if command -v fc-match >/dev/null 2>&1; then
        local system_font
        system_font="$(fc-match -f '%{file}\n' 'Noto Sans:style=Regular' 2>/dev/null || true)"
        if [[ -n "${system_font}" && -f "${system_font}" ]]; then
            cp -f "${system_font}" "${dest}"
            echo "${dest}"
            return 0
        fi
    fi

    echo "==> Downloading Noto Sans donor font (OFL license)..." >&2
    if wget -4 -O "${dest}" "${NOTO_URL}" && [[ -s "${dest}" ]]; then
        echo "${dest}"
        return 0
    fi

    echo "[X] Could not obtain Noto Sans." >&2
    echo "    Install a system font package, then retry:" >&2
    echo "      sudo apt install fonts-noto-core" >&2
    return 1
}

can_merge_fonts() {
    local probe="${WORK}/MBDB_SE1.TTF"
    [[ -f "${probe}" ]] || return 1
    command -v fontforge >/dev/null 2>&1 || return 1
    fontforge -lang=ff -c "Open(\"${probe}\"); Close();" >/dev/null 2>&1
}

echo "==> Downloading decrypted PSBBN fonts..."
if [[ ! -f "${WORK}/decryptedFonts.tar.gz" ]]; then
    wget -O "${WORK}/decryptedFonts.tar.gz" "${DECRYPTED_URL}"
fi
tar xzf "${WORK}/decryptedFonts.tar.gz" -C "${WORK}"

DONOR_FONT="$(resolve_donor_font)" || exit 1

if can_merge_fonts; then
    echo "==> Merging Cyrillic glyphs into PSBBN fonts (FontForge)..."
    for src in "${WORK}"/*.TTF; do
        base="$(basename "${src}" .TTF)"
        out="${OUTPUT}/${base}.PST"
        echo "    ${base}.PST"
        fontforge -quiet -script "${FONTS_DIR}/merge-ukrainian-glyphs.pe" \
            "${src}" "${DONOR_FONT}" "${out}"
    done
else
    echo "==> FontForge cannot open stock PSBBN fonts on this system."
    echo "    Using Noto Sans as .PST replacements (supported on PSBBN 4.0.1+)."
    for name in "${PST_NAMES[@]}"; do
        out="${OUTPUT}/${name}.PST"
        cp -f "${DONOR_FONT}" "${out}"
        echo "    ${name}.PST"
    done
fi

cat <<EOF

[✓] Font files written to:
    ${OUTPUT}/

PSBBN loads *_SCE.PST fonts in the main menu. Test on hardware after installing
your language pack.

Next:
  1. Translate XML/text under translations/PSBBN_Ukrainian/opt0/bn/
  2. ./scripts/helper/build-language-pak.sh 1.0.0

EOF
