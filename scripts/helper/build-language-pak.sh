#!/usr/bin/env bash
#
# Build language-pak-ukr-vX.Y.Z.tar.gz for PSBBN Definitive Patch installers.
#
# Usage:
#   ./scripts/helper/build-language-pak.sh [version]   # default: scripts/helper/UKR_PACK_VERSION
#   ./scripts/helper/build-language-pak.sh 1.4.0
#
# Environment:
#   PSBBN_LANG          Language code (default: ukr)
#   PSBBN_TRANSLATIONS  Source tree (default: translations/PSBBN_Ukrainian)
#   PSBBN_REFERENCE     Reference language-pak extract (default: translations/reference)
#   PSBBN_OUTPUT_DIR    Output directory (default: translations/output)

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LANG_CODE="${PSBBN_LANG:-ukr}"
VERSION="${1:-${PSBBN_UKR_LANG_PACK_VERSION:-$(cat "${ROOT}/scripts/helper/UKR_PACK_VERSION")}}"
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
# (Portable: BSD find on macOS has no -printf.)
while IFS= read -r -d '' rel; do
    rel="${rel#./}"
    src="${REFERENCE}/__linux.4/${rel}"
    dst="${STAGING}/__linux.4/${rel}"
    if [[ ! -e "${dst}" ]]; then
        mkdir -p "$(dirname "${dst}")"
        cp -a "${src}" "${dst}"
    fi
done < <(cd "${REFERENCE}/__linux.4" && find . -type f ! -path './bn/*' -print0 2>/dev/null || true)

# Never ship macOS/Windows metadata to the PS2.
find "${STAGING}" \( -name '._*' -o -name '.DS_Store' -o -name 'Thumbs.db' \) -type f -delete

echo "==> Linting staged pack against English base..."
if ! python3 "${ROOT}/scripts/helper/lint-language-pack.py" "${STAGING}/__linux.4/bn"; then
    if [[ "${PSBBN_SKIP_LINT:-0}" == "1" ]]; then
        echo "[!] PSBBN_SKIP_LINT=1: building a pack that FAILED lint. Do not distribute it." >&2
    else
        echo "[X] Lint failed; not building ${OUTPUT_NAME}. Fix the errors above." >&2
        exit 1
    fi
fi

mkdir -p "${OUTPUT_DIR}"
parts=()
for part in __linux.1 __linux.4 __linux.5; do
    [[ -d "${STAGING}/${part}" ]] && parts+=("${part}")
done
# COPYFILE_DISABLE stops macOS tar from adding ._* AppleDouble files.
COPYFILE_DISABLE=1 tar -C "${STAGING}" --exclude='._*' --exclude='.DS_Store' \
    -czpf "${OUTPUT_PATH}" "${parts[@]}"

echo
echo "[✓] Built ${OUTPUT_PATH}"
echo "    $(tar tzf "${OUTPUT_PATH}" | wc -l) entries"

mkdir -p "${ASSETS_DIR}"
cp -f "${OUTPUT_PATH}" "${ASSETS_DIR}/${OUTPUT_NAME}"
echo "[✓] Copied to ${ASSETS_DIR}/${OUTPUT_NAME} for local installer use"
echo
echo "Test with PSBBN Definitive Patch (Ukrainian locale) or Extras -> Change Language -> Ukrainian."
