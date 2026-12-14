#!/usr/bin/env bash
#
# Ensure language-pak-ukr is built and copied to scripts/assets/ for installers.
# Idempotent: safe to call before every Ukrainian install or language change.
#
# Usage: ./scripts/helper/ensure-ukrainian-language-pak.sh
#
# Environment:
#   PSBBN_UKR_LANG_PACK_VERSION  Pack semver (default: 1.3.0 — English v5.1 rebase)
#   PSBBN_UKR_FORCE_REBUILD      Set to 1 to rebuild even when assets exist

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERSION="${PSBBN_UKR_LANG_PACK_VERSION:-1.3.0}"
ASSETS_DIR="${ROOT}/scripts/assets"
WORKSPACE="${ROOT}/translations/PSBBN_Ukrainian"
REFERENCE="${ROOT}/translations/reference/__linux.4/bn"
FONTS_DIR="${WORKSPACE}/opt0/bn/fonts"
TARGET="${ASSETS_DIR}/language-pak-ukr-v${VERSION}.tar.gz"

fonts_ready() {
    [[ -d "${FONTS_DIR}" ]] && compgen -G "${FONTS_DIR}/*.PST" >/dev/null
}

workspace_ready() {
    [[ -d "${WORKSPACE}/opt0/bn" && -d "${REFERENCE}" ]]
}

latest_asset() {
    ls "${ASSETS_DIR}"/language-pak-ukr-v*.tar.gz 2>/dev/null | sort -V | tail -n1
}

if [[ "${PSBBN_UKR_FORCE_REBUILD:-0}" != "1" ]]; then
    existing="$(latest_asset || true)"
    if [[ -n "${existing}" && -f "${existing}" && "$(fonts_ready && echo yes)" == "yes" ]]; then
        echo "[✓] Ukrainian language pack ready: $(basename "${existing}")"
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

echo "==> Building Ukrainian language pack v${VERSION}..."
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
