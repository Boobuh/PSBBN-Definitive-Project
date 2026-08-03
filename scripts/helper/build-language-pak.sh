#!/usr/bin/env bash
#
# Build language-pak-ukr-vX.Y.Z.tar.gz for PSBBN Definitive Patch installers.
#
# Usage:
#   ./scripts/helper/build-language-pak.sh [version]
#   ./scripts/helper/build-language-pak.sh 1.0.0
#
# Environment:
#   PSBBN_LANG          Language code (default: ukr)
#   PSBBN_TRANSLATIONS  Source tree (default: translations/PSBBN_Ukrainian)
#   PSBBN_REFERENCE     Reference language-pak extract (default: translations/reference)
#   PSBBN_OUTPUT_DIR    Output directory (default: translations/output)

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LANG_CODE="${PSBBN_LANG:-ukr}"
VERSION="${1:-1.0.0}"
SOURCE="${PSBBN_TRANSLATIONS:-${ROOT}/translations/PSBBN_Ukrainian}"
REFERENCE="${PSBBN_REFERENCE:-${ROOT}/translations/reference}"
OUTPUT_DIR="${PSBBN_OUTPUT_DIR:-${ROOT}/translations/output}"
ASSETS_DIR="${ROOT}/scripts/assets"

OUTPUT_NAME="language-pak-${LANG_CODE}-v${VERSION}.tar.gz"
OUTPUT_PATH="${OUTPUT_DIR}/${OUTPUT_NAME}"

if [[ ! "${VERSION}" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo "[X] Version must be semver, e.g. 1.0.0" >&2
    exit 1
fi

resolve_bn_source() {
    if [[ -d "${SOURCE}/opt0/bn" ]]; then
        echo "${SOURCE}/opt0/bn"
        return 0
    fi
    if [[ -d "${SOURCE}/__linux.4/bn" ]]; then
        echo "${SOURCE}/__linux.4/bn"
        return 0
    fi
    return 1
}

BN_SOURCE=""
if ! BN_SOURCE="$(resolve_bn_source)"; then
    cat >&2 <<EOF
[X] Translation source not found.

Run ./scripts/helper/setup-translation-workspace.sh first, or set PSBBN_TRANSLATIONS to a
directory containing either opt0/bn/ or __linux.4/bn/.

Expected default: ${SOURCE}
EOF
    exit 1
fi

if [[ ! -d "${REFERENCE}/__linux.4/bn" ]]; then
    echo "[X] Reference extract missing. Run setup-translation-workspace.sh first." >&2
    exit 1
fi

STAGING="$(mktemp -d)"
cleanup() { rm -rf "${STAGING}"; }
trap cleanup EXIT

echo "==> Staging language pack..."
mkdir -p "${STAGING}/__linux.4/bn"
cp -a "${BN_SOURCE}/." "${STAGING}/__linux.4/bn/"

for part in __linux.1 __linux.5; do
    if [[ -d "${SOURCE}/${part}" ]]; then
        echo "    Using translated ${part} from source"
        cp -a "${SOURCE}/${part}" "${STAGING}/"
    elif [[ -d "${REFERENCE}/${part}" ]]; then
        echo "    Using reference ${part}"
        cp -a "${REFERENCE}/${part}" "${STAGING}/"
    fi
done

# Carry over any extra __linux.4 assets missing from opt0-only translation trees.
while IFS= read -r -d '' rel; do
    src="${REFERENCE}/__linux.4/${rel}"
    dst="${STAGING}/__linux.4/${rel}"
    if [[ ! -e "${dst}" ]]; then
        mkdir -p "$(dirname "${dst}")"
        cp -a "${src}" "${dst}"
    fi
done < <(find "${REFERENCE}/__linux.4" -type f ! -path '*/bn/*' -printf '%P\0' 2>/dev/null || true)

mkdir -p "${OUTPUT_DIR}"
tar -C "${STAGING}" -czvpf "${OUTPUT_PATH}" __linux.1 __linux.4 __linux.5 2>/dev/null \
    || tar -C "${STAGING}" -czvpf "${OUTPUT_PATH}" __linux.4

echo
echo "[✓] Built ${OUTPUT_PATH}"
echo "    $(tar tzf "${OUTPUT_PATH}" | wc -l) entries"

mkdir -p "${ASSETS_DIR}"
cp -f "${OUTPUT_PATH}" "${ASSETS_DIR}/${OUTPUT_NAME}"
echo "[✓] Copied to ${ASSETS_DIR}/${OUTPUT_NAME} for local installer use"
echo
echo "Test with PSBBN Definitive Patch (Ukrainian locale) or Extras -> Change Language -> Ukrainian."
