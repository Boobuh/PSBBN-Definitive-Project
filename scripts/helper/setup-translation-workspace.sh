#!/usr/bin/env bash
#
# Prepare a local workspace for translating PSBBN into Ukrainian.
# English base is CosmicScale's Language-Packs `eng/` (v5.1 era / open-bn).
# Optional: PSBBN-translation-pack-v5.1.zip for image templates + example bnupdate.
#
# Usage: ./scripts/helper/setup-translation-workspace.sh

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WORKSPACE="${ROOT}/translations"
LANG_PACKS_DIR="${WORKSPACE}/PSBBN-Definitive-Project-Language-Packs"
LANG_PACKS_URL="https://github.com/CosmicScale/PSBBN-Definitive-Project-Language-Packs.git"
SOURCE_ZIP="${WORKSPACE}/PSBBN-translation-pack-v5.1.zip"
TRANSLATION_PACK_URL="https://github.com/user-attachments/files/36220544/PSBBN-translation-pack-v5.1.zip"
ARCHIVE_URL="https://archive.org/download/psbbn-definitive-patch-v4.1"
REFERENCE_TAR="${WORKSPACE}/reference/language-pak-eng-v1.1.0.tar.gz"
UKR_VERSION="${PSBBN_UKR_LANG_PACK_VERSION:-$(cat "${ROOT}/scripts/helper/UKR_PACK_VERSION")}"

download() {
    local url="$1" dest="$2"
    if command -v curl >/dev/null 2>&1; then
        curl -L --fail --progress-bar -o "${dest}" "${url}"
    elif command -v wget >/dev/null 2>&1; then
        wget -O "${dest}" "${url}"
    else
        echo "[X] Need curl or wget to download ${url}" >&2
        exit 1
    fi
}

mkdir -p "${WORKSPACE}/reference" "${WORKSPACE}/output"

echo "==> Ensuring CosmicScale Language-Packs checkout (English base)..."
if [[ -d "${LANG_PACKS_DIR}/.git" ]]; then
    git -C "${LANG_PACKS_DIR}" fetch --depth 1 origin main
    git -C "${LANG_PACKS_DIR}" checkout -q FETCH_HEAD
else
    rm -rf "${LANG_PACKS_DIR}"
    git clone --depth 1 "${LANG_PACKS_URL}" "${LANG_PACKS_DIR}"
fi

ENG_ROOT="${LANG_PACKS_DIR}/eng"
if [[ ! -d "${ENG_ROOT}/script" ]]; then
    echo "[X] Expected ${ENG_ROOT}/script after cloning Language-Packs." >&2
    exit 1
fi

echo "==> Building PSBBN_Ukrainian/opt0/bn from Language-Packs eng/..."
rm -rf "${WORKSPACE}/PSBBN_Ukrainian"
mkdir -p "${WORKSPACE}/PSBBN_Ukrainian/opt0/bn"
# New pack layout: eng/{data,fonts,im,script} → opt0/bn/
for part in data fonts im script; do
    if [[ -d "${ENG_ROOT}/${part}" ]]; then
        cp -a "${ENG_ROOT}/${part}" "${WORKSPACE}/PSBBN_Ukrainian/opt0/bn/"
    fi
done

# Keep example bn binary/modules from v5.1 example patch when present (bootable bnupdate).
echo "==> Downloading translation pack v5.1 (templates + example bnupdate)..."
if [[ ! -f "${SOURCE_ZIP}" ]]; then
    download "${TRANSLATION_PACK_URL}" "${SOURCE_ZIP}"
else
    echo "    Already present: ${SOURCE_ZIP}"
fi

TMP_EXTRACT="$(mktemp -d)"
cleanup_tmp() { rm -rf "${TMP_EXTRACT}"; }
trap cleanup_tmp EXIT
unzip -q -o "${SOURCE_ZIP}" -d "${TMP_EXTRACT}"
EXAMPLE_BNUPDATE="$(find "${TMP_EXTRACT}" -type f -path '*/Example patch/bnupdate.tar.gz' | head -1)"
if [[ -n "${EXAMPLE_BNUPDATE}" && -f "${EXAMPLE_BNUPDATE}" ]]; then
    echo "==> Merging non-translated binaries/modules from English example bnupdate..."
    EXAMPLE_ROOT="$(mktemp -d)"
    tar xzf "${EXAMPLE_BNUPDATE}" -C "${EXAMPLE_ROOT}"
    for rel in bn modules; do
        if [[ -e "${EXAMPLE_ROOT}/opt0/bn/${rel}" && ! -e "${WORKSPACE}/PSBBN_Ukrainian/opt0/bn/${rel}" ]]; then
            cp -a "${EXAMPLE_ROOT}/opt0/bn/${rel}" "${WORKSPACE}/PSBBN_Ukrainian/opt0/bn/"
        fi
    done
    # Prefer example textures/help already in Language-Packs; only fill gaps.
    if [[ -d "${EXAMPLE_ROOT}/opt0/bn" ]]; then
        (
            cd "${EXAMPLE_ROOT}/opt0/bn"
            find . -type f ! -path './script/*' ! -path './fonts/*' -print0
        ) | while IFS= read -r -d '' rel; do
            dest="${WORKSPACE}/PSBBN_Ukrainian/opt0/bn/${rel#./}"
            if [[ ! -e "${dest}" ]]; then
                mkdir -p "$(dirname "${dest}")"
                cp -a "${EXAMPLE_ROOT}/opt0/bn/${rel#./}" "${dest}"
            fi
        done
    fi
    rm -rf "${EXAMPLE_ROOT}"
fi

# Keep image templates handy for texture work.
TEMPLATES_SRC="$(find "${TMP_EXTRACT}" -type d -name 'Image templates' | head -1)"
if [[ -n "${TEMPLATES_SRC}" ]]; then
    rm -rf "${WORKSPACE}/image-templates"
    cp -a "${TEMPLATES_SRC}" "${WORKSPACE}/image-templates"
fi

echo "==> Preparing Ukrainian Cyrillic fonts..."
if ! "${ROOT}/scripts/helper/prepare-ukrainian-fonts.sh"; then
    echo
    echo "[!] Font build skipped. Install FontForge / unzip, then run:"
    echo "    ./scripts/helper/prepare-ukrainian-fonts.sh"
    echo
fi

echo "==> Downloading English language-pak reference (__linux.1 / __linux.5 templates)..."
if [[ ! -f "${REFERENCE_TAR}" ]]; then
    download "${ARCHIVE_URL}/language-pak-eng-v1.1.0.tar.gz" "${REFERENCE_TAR}"
else
    echo "    Already present: ${REFERENCE_TAR}"
fi

echo "==> Extracting reference partitions..."
rm -rf "${WORKSPACE}/reference/__linux.1" "${WORKSPACE}/reference/__linux.4" "${WORKSPACE}/reference/__linux.5"
tar xzf "${REFERENCE_TAR}" -C "${WORKSPACE}/reference"

echo "==> Applying committed Ukrainian glossaries (offline, no MT calls)..."
"${ROOT}/scripts/helper/translate-psbbn-xml.py" --apply-only --include-japanese
"${ROOT}/scripts/helper/polish-guide-xml.py" --apply --offline

if [[ -d "${WORKSPACE}/image-templates/Images" ]]; then
    echo "==> Rendering Ukrainian guide pictures and textures..."
    python3 "${ROOT}/scripts/helper/render-ukrainian-images.py"
fi

echo "==> Building language-pak-ukr-v${UKR_VERSION}.tar.gz (lint-gated)..."
"${ROOT}/scripts/helper/build-language-pak.sh" "${UKR_VERSION}"

cat <<EOF

Workspace ready (English v5.1 / Language-Packs base):

  Edit files here:
    ${WORKSPACE}/PSBBN_Ukrainian/opt0/bn/

  English source:
    ${ENG_ROOT}/

  Image templates:
    ${WORKSPACE}/image-templates/

  Reference English partitions:
    ${WORKSPACE}/reference/

  Built pack (auto-copied for installers):
    ${WORKSPACE}/output/language-pak-ukr-v${UKR_VERSION}.tar.gz
    ${ROOT}/scripts/assets/language-pak-ukr-v${UKR_VERSION}.tar.gz

Next steps:
  1. Edit glossaries (scripts/helper/ukrainian-*.json) or XML, then re-apply:
       ./scripts/helper/translate-psbbn-xml.py --apply-only --include-japanese
       ./scripts/helper/polish-guide-xml.py --apply
  2. ./scripts/helper/lint-language-pack.py          (must pass)
  3. ./scripts/helper/build-bnupdate.sh ${UKR_VERSION}  (lint-gated)
  4. Hardware QA, then send CosmicScale bnupdate-ukr for #641 review

EOF
