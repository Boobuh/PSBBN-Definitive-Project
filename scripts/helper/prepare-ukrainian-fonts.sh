#!/usr/bin/env bash
#
# Install the Ukrainian-capable PSBBN UI font into the translation workspace.
#
# Language packs ship exactly one font, fonts/SGR_SCE.PST (same layout as the
# official eng/ and rus/ packs in CosmicScale's Language-Packs repository).
#
# Source: CosmicScale, issue #641 (2026-12-16) — the earlier fonts.zip set
# (2026-09-08, shared with the Russian work) lacks І і Ї ї Є є Ґ ґ « » —, so
# Ukrainian text rendered with missing glyphs. This build covers them.
#   https://github.com/user-attachments/files/36454054/SGR_SCE.PST.zip
#
# The download is pinned by SHA-256; lint-language-pack.py additionally checks
# that every character used by the translation exists in the font.
#
# Usage: ./scripts/helper/prepare-ukrainian-fonts.sh

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WORK="${ROOT}/translations/fonts-work"
OUTPUT="${PSBBN_FONTS_OUTPUT:-${ROOT}/translations/PSBBN_Ukrainian/opt0/bn/fonts}"
FONT_URL="https://github.com/user-attachments/files/36454054/SGR_SCE.PST.zip"
FONT_SHA256="e4bca8df123ce01b104780f576ea1a58b9a5ff1662a91124b6d3180cb6c88212"

mkdir -p "${WORK}" "${OUTPUT}"

download() {
    local url="$1" dest="$2"
    if command -v curl >/dev/null 2>&1; then
        curl -L --fail --silent --show-error -o "${dest}" "${url}"
    elif command -v wget >/dev/null 2>&1; then
        wget -q -O "${dest}" "${url}"
    else
        echo "[X] Need curl or wget to download ${url}" >&2
        return 1
    fi
}

sha256() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | cut -d' ' -f1
    else
        shasum -a 256 "$1" | cut -d' ' -f1
    fi
}

zip="${WORK}/SGR_SCE.PST.zip"
extract="${WORK}/sgr-sce"
if [[ ! -s "${zip}" ]]; then
    echo "==> Downloading Ukrainian SGR_SCE.PST (CosmicScale #641)..."
    download "${FONT_URL}" "${zip}"
fi
rm -rf "${extract}"
mkdir -p "${extract}"
unzip -qo "${zip}" -d "${extract}"
font="$(find "${extract}" -type f -name 'SGR_SCE.PST' | head -1)"
if [[ -z "${font}" ]]; then
    echo "[X] SGR_SCE.PST not found inside ${zip}" >&2
    exit 1
fi

actual="$(sha256 "${font}")"
if [[ "${actual}" != "${FONT_SHA256}" ]]; then
    echo "[X] SGR_SCE.PST checksum mismatch." >&2
    echo "    expected ${FONT_SHA256}" >&2
    echo "    got      ${actual}" >&2
    echo "    If CosmicScale published a newer font, verify it and update FONT_SHA256." >&2
    exit 1
fi

# Older builds of this script also wrote RM_SCE/SRGR_SCE and 16 Noto *_SE?
# fallbacks; none of them had Ukrainian letters. Ship only what eng/rus ship.
find "${OUTPUT}" -maxdepth 1 -type f -name '*.PST' ! -name 'SGR_SCE.PST' -print -delete \
    | sed 's|^|    removed stale font |'
cp -f "${font}" "${OUTPUT}/SGR_SCE.PST"

echo "[✓] ${OUTPUT}/SGR_SCE.PST (sha256 verified)"
