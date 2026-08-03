#!/usr/bin/env bash
#
# Prepare a local workspace for translating PSBBN into Ukrainian.
# Creates translations/PSBBN_Ukrainian from the upstream translation pack
# and translations/reference from the latest English language-pak.
#
# Usage: ./scripts/helper/setup-translation-workspace.sh

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WORKSPACE="${ROOT}/translations"
SOURCE_ZIP="${WORKSPACE}/PSBBN-translation-pack-v3.5.zip"
TRANSLATION_PACK_URL="https://github.com/user-attachments/files/26068990/PSBBN-translation-pack-v3.5.zip"
ARCHIVE_URL="https://archive.org/download/psbbn-definitive-patch-v4.1"
REFERENCE_TAR="${WORKSPACE}/reference/language-pak-eng-v1.1.0.tar.gz"

mkdir -p "${WORKSPACE}/reference" "${WORKSPACE}/output"

echo "==> Downloading upstream translation pack (v3.5)..."
if [[ ! -f "${SOURCE_ZIP}" ]]; then
    wget -O "${SOURCE_ZIP}" "${TRANSLATION_PACK_URL}"
else
    echo "    Already present: ${SOURCE_ZIP}"
fi

echo "==> Extracting PSBBN_English as PSBBN_Ukrainian starting point..."
TMP_EXTRACT="$(mktemp -d)"
unzip -q -o "${SOURCE_ZIP}" -d "${TMP_EXTRACT}"

SRC_ENG="$(find "${TMP_EXTRACT}" -type d -name PSBBN_English | head -1)"
if [[ -z "${SRC_ENG}" || ! -d "${SRC_ENG}" ]]; then
    echo "[X] Expected PSBBN_English/ inside the translation pack." >&2
    exit 1
fi

rm -rf "${WORKSPACE}/PSBBN_Ukrainian"
cp -a "${SRC_ENG}" "${WORKSPACE}/PSBBN_Ukrainian"
rm -rf "${TMP_EXTRACT}"

echo "==> Preparing Ukrainian Cyrillic fonts..."
if ! "${ROOT}/scripts/helper/prepare-ukrainian-fonts.sh"; then
    echo
    echo "[!] Font build skipped. Install FontForge, then run:"
    echo "    ./scripts/helper/prepare-ukrainian-fonts.sh"
    echo
fi

echo "==> Downloading English language-pak reference (__linux.1 / __linux.5 templates)..."
if [[ ! -f "${REFERENCE_TAR}" ]]; then
    wget -O "${REFERENCE_TAR}" "${ARCHIVE_URL}/language-pak-eng-v1.1.0.tar.gz"
else
    echo "    Already present: ${REFERENCE_TAR}"
fi

echo "==> Extracting reference partitions..."
rm -rf "${WORKSPACE}/reference/__linux.1" "${WORKSPACE}/reference/__linux.4" "${WORKSPACE}/reference/__linux.5"
tar xzf "${REFERENCE_TAR}" -C "${WORKSPACE}/reference"

UKR_VERSION="${PSBBN_UKR_LANG_PACK_VERSION:-1.0.0}"
echo "==> Building language-pak-ukr-v${UKR_VERSION}.tar.gz..."
"${ROOT}/scripts/helper/build-language-pak.sh" "${UKR_VERSION}"

cat <<EOF

Workspace ready:

  Edit files here:
    ${WORKSPACE}/PSBBN_Ukrainian/opt0/bn/

  Reference English partitions:
    ${WORKSPACE}/reference/

  Built pack (auto-copied for installers):
    ${WORKSPACE}/output/language-pak-ukr-v${UKR_VERSION}.tar.gz
    ${ROOT}/scripts/assets/language-pak-ukr-v${UKR_VERSION}.tar.gz

Next steps:
  1. Read docs/ukrainian-language-pack.md
  2. Translate XML/PNG/TM2 files under opt0/bn/
  3. Re-run: ./scripts/helper/build-language-pak.sh ${UKR_VERSION}
     or:     ./scripts/helper/ensure-ukrainian-language-pak.sh
  4. Install or update PSBBN with Ukrainian selected

EOF
