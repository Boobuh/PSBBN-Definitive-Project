#!/usr/bin/env bash
#
# Ensure language-pak-ukr is built and copied to scripts/assets/ for installers.
# Idempotent: safe to call before every Ukrainian install or language change.
#
# Usage: ./scripts/helper/ensure-ukrainian-language-pak.sh
#
# Environment:
#   PSBBN_UKR_LANG_PACK_VERSION  Pack semver (default: scripts/helper/UKR_PACK_VERSION)
#   PSBBN_UKR_FORCE_REBUILD      Set to 1 to rebuild even when assets exist

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERSION="${PSBBN_UKR_LANG_PACK_VERSION:-$(cat "${ROOT}/scripts/helper/UKR_PACK_VERSION")}"
ASSETS_DIR="${ROOT}/scripts/assets"
WORKSPACE="${ROOT}/translations/PSBBN_Ukrainian"
REFERENCE="${ROOT}/translations/reference/__linux.4/bn"
FONTS_DIR="${WORKSPACE}/opt0/bn/fonts"
TARGET="${ASSETS_DIR}/language-pak-ukr-v${VERSION}.tar.gz"

fonts_ready() {
    [[ -s "${FONTS_DIR}/SGR_SCE.PST" ]]
}

workspace_ready() {
    [[ -d "${WORKSPACE}/opt0/bn" && -d "${REFERENCE}" ]]
}

latest_asset() {
    ls "${ASSETS_DIR}"/language-pak-ukr-v*.tar.gz 2>/dev/null | sort -V | tail -n1
}

if [[ "${PSBBN_UKR_FORCE_REBUILD:-0}" != "1" ]]; then
    # Only the current version counts: older packs (e.g. v1.3.0) failed lint.
    if [[ -f "${TARGET}" ]] && fonts_ready; then
        echo "[✓] Ukrainian language pack ready: $(basename "${TARGET}")"
        exit 0
    fi
fi

if ! workspace_ready; then
    echo "==> Setting up Ukrainian translation workspace..."
    "${ROOT}/scripts/helper/setup-translation-workspace.sh"
elif ! fonts_ready; then
    echo "==> Preparing Ukrainian Cyrillic fonts..."
    "${ROOT}/scripts/helper/prepare-ukrainian-fonts.sh"
fi

echo "==> Applying committed Ukrainian glossaries (offline)..."
"${ROOT}/scripts/helper/translate-psbbn-xml.py" --apply-only --include-japanese
"${ROOT}/scripts/helper/polish-guide-xml.py" --apply --offline

echo "==> Building Ukrainian language pack v${VERSION} (lint-gated)..."
"${ROOT}/scripts/helper/build-language-pak.sh" "${VERSION}"

if [[ -f "${TARGET}" ]]; then
    echo "[✓] Ukrainian language pack ready: $(basename "${TARGET}")"
else
    asset="$(latest_asset || true)"
    if [[ -n "${asset}" && -f "${asset}" ]]; then
        echo "[✓] Ukrainian language pack ready: $(basename "${asset}")"
    else
        echo "[X] Failed to build Ukrainian language pack." >&2
        exit 1
    fi
fi
