#!/usr/bin/env bash
#
# Prepare PSBBN fonts with Ukrainian Cyrillic support.
# Writes .PST files into the translation workspace.
#
# Preferred (CosmicScale #641, 2026-09-08): official custom Cyrillic SCE fonts
#   https://github.com/user-attachments/files/31954773/fonts.zip
#   → RM_SCE.PST, SGR_SCE.PST, SRGR_SCE.PST
#
# Fallback for SE1/SE2 slots: Noto Sans (OFL) as .PST, or FontForge merge
# into decrypted stock fonts when available.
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
# CosmicScale custom Cyrillic (issue #641) — shared with Russian translation work
COSMIC_CYRILLIC_URL="https://github.com/user-attachments/files/31954773/fonts.zip"

SCE_NAMES=(RM_SCE SGR_SCE SRGR_SCE)
SE_NAMES=(
    MBDB_SE1 MBDB_SE2 MBR_SE1 MBR_SE2 REB_SE1 REB_SE2
    RM_SE1 RM_SE2 SGB_SE1 SGB_SE2
    SGR_SE1 SGR_SE2 SRGB_SE1 SRGB_SE2 SRGR_SE1 SRGR_SE2
)

mkdir -p "${WORK}" "${OUTPUT}"

download() {
    local url="$1" dest="$2"
    if command -v curl >/dev/null 2>&1; then
        curl -L --fail --progress-bar -o "${dest}" "${url}"
    elif command -v wget >/dev/null 2>&1; then
        wget -O "${dest}" "${url}"
    else
        echo "[X] Need curl or wget to download ${url}" >&2
        return 1
    fi
}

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
    if download "${NOTO_URL}" "${dest}" && [[ -s "${dest}" ]]; then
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

install_cosmic_cyrillic_sce() {
    local zip="${WORK}/cosmic-cyrillic-fonts.zip"
    local extract="${WORK}/cosmic-cyrillic"

    echo "==> Fetching CosmicScale custom Cyrillic fonts (#641)..."
    if [[ ! -f "${zip}" || ! -s "${zip}" ]]; then
        download "${COSMIC_CYRILLIC_URL}" "${zip}"
    fi

    rm -rf "${extract}"
    mkdir -p "${extract}"
    unzip -qo "${zip}" -d "${extract}"

    local src_dir=""
    if [[ -d "${extract}/fonts" ]]; then
        src_dir="${extract}/fonts"
    else
        src_dir="${extract}"
    fi

    local name
    for name in "${SCE_NAMES[@]}"; do
        if [[ ! -f "${src_dir}/${name}.PST" ]]; then
            echo "[X] Missing ${name}.PST in CosmicScale fonts.zip" >&2
            return 1
        fi
        cp -f "${src_dir}/${name}.PST" "${OUTPUT}/${name}.PST"
        echo "    ${name}.PST ($(du -h "${OUTPUT}/${name}.PST" | cut -f1))  [CosmicScale Cyrillic]"
    done
}

echo "==> Installing CosmicScale SCE Cyrillic fonts..."
install_cosmic_cyrillic_sce

echo "==> Preparing secondary (SE1/SE2) font slots..."
if [[ ! -f "${WORK}/decryptedFonts.tar.gz" ]]; then
    echo "==> Downloading decrypted PSBBN fonts..."
    download "${DECRYPTED_URL}" "${WORK}/decryptedFonts.tar.gz"
fi
tar xzf "${WORK}/decryptedFonts.tar.gz" -C "${WORK}"

DONOR_FONT="$(resolve_donor_font)" || exit 1

if can_merge_fonts; then
    echo "==> Merging Cyrillic glyphs into SE fonts (FontForge)..."
    for name in "${SE_NAMES[@]}"; do
        src="${WORK}/${name}.TTF"
        out="${OUTPUT}/${name}.PST"
        if [[ -f "${src}" ]]; then
            echo "    ${name}.PST"
            fontforge -quiet -script "${FONTS_DIR}/merge-ukrainian-glyphs.pe" \
                "${src}" "${DONOR_FONT}" "${out}"
        fi
    done
else
    echo "==> FontForge cannot open stock PSBBN fonts on this system."
    echo "    Using Noto Sans for SE1/SE2 slots (SCE fonts already CosmicScale Cyrillic)."
    for name in "${SE_NAMES[@]}"; do
        out="${OUTPUT}/${name}.PST"
        cp -f "${DONOR_FONT}" "${out}"
        echo "    ${name}.PST"
    done
fi

cat <<EOF

[✓] Font files written to:
    ${OUTPUT}/

Main UI uses CosmicScale custom Cyrillic:
  RM_SCE.PST  SGR_SCE.PST  SRGR_SCE.PST
  (from https://github.com/CosmicScale/PSBBN-Definitive-Project/issues/641)

Test on PS2 hardware after installing your language pack / bnupdate.

Next:
  1. ./scripts/helper/build-language-pak.sh 1.3.0
  2. ./scripts/helper/build-bnupdate.sh 1.3.0

EOF
