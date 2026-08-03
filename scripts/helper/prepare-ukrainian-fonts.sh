#!/usr/bin/env bash
#
# Prepare PSBBN fonts with Ukrainian Cyrillic support.
# Merges glyphs from Noto Sans into the decrypted PSBBN SCE/SE fonts and
# writes .PST files into the translation workspace.
#
# Requires: fontforge, wget, gcc (optional, for PSTDecrypt)
#
# Usage: ./scripts/helper/prepare-ukrainian-fonts.sh

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FONTS_DIR="${ROOT}/scripts/helper/fonts"
WORKSPACE="${ROOT}/translations"
WORK="${WORKSPACE}/fonts-work"
OUTPUT="${WORKSPACE}/PSBBN_Ukrainian/opt0/bn/fonts"
DECRYPTED_URL="https://github.com/user-attachments/files/26038234/decryptedFonts.tar.gz"
NOTO_URL="https://github.com/googlefonts/noto-fonts/raw/main/hinted/ttf/NotoSans/NotoSans-Regular.ttf"

mkdir -p "${WORK}" "${OUTPUT}"

if ! command -v fontforge >/dev/null 2>&1; then
    cat >&2 <<'EOF'
[X] FontForge is required.

Install it, then re-run this script:
  Debian/Ubuntu: sudo apt install fontforge
  Fedora:        sudo dnf install fontforge
  macOS:         brew install fontforge
EOF
    exit 1
fi

echo "==> Downloading decrypted PSBBN fonts..."
if [[ ! -f "${WORK}/decryptedFonts.tar.gz" ]]; then
    wget -O "${WORK}/decryptedFonts.tar.gz" "${DECRYPTED_URL}"
fi
tar xzf "${WORK}/decryptedFonts.tar.gz" -C "${WORK}"

echo "==> Downloading Noto Sans donor font (OFL license)..."
if [[ ! -f "${WORK}/NotoSans-Regular.ttf" ]]; then
    wget -O "${WORK}/NotoSans-Regular.ttf" "${NOTO_URL}"
fi

echo "==> Building PST fonts with Ukrainian Cyrillic..."
shopt -s nullglob
for src in "${WORK}"/*.TTF; do
    base="$(basename "${src}" .TTF)"
    out="${OUTPUT}/${base}.PST"
    echo "    ${base}.PST"
    fontforge -quiet -script "${FONTS_DIR}/merge-ukrainian-glyphs.pe" \
        "${src}" "${WORK}/NotoSans-Regular.ttf" "${out}"
done

cat <<EOF

[✓] Font files written to:
    ${OUTPUT}/

PSBBN loads *_SCE.PST fonts in the main menu. All variants are included for
complete UI coverage. Test on hardware after installing your language pack.

Next:
  1. Translate XML/text under translations/PSBBN_Ukrainian/opt0/bn/
  2. ./scripts/helper/build-language-pak.sh 1.0.0

EOF
