#!/usr/bin/env bash
# Build a PS2-compatible bnupdate.tar.gz for USB/network install testing.
# CosmicScale reviews this (not the official language-pak on GitHub).
#
# Usage:
#   ./scripts/helper/build-bnupdate.sh [version]
# Output:
#   translations/output/bnupdate-ukr-vX.Y.Z.tar.gz
#
# Format per #509: tar --format=ustar … opt0 (preferred over #299 issue-body --format=v7).
# After install on PS2: SELECT → Top Menu to refresh UI (CosmicScale #299 guide).

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VERSION="${1:-${PSBBN_UKR_LANG_PACK_VERSION:-$(cat "${ROOT}/scripts/helper/UKR_PACK_VERSION")}}"
SRC="${ROOT}/translations/PSBBN_Ukrainian"
OUT_DIR="${ROOT}/translations/output"
OUT="${OUT_DIR}/bnupdate-ukr-v${VERSION}.tar.gz"

if [[ ! -d "${SRC}/opt0/bn/script" ]]; then
  echo "[X] Missing ${SRC}/opt0/bn/script — run setup-translation-workspace.sh first." >&2
  exit 1
fi

# open-bn packs may omit bn/modules binaries (v5.1+). Preserve modes when present.
# Hungarian pack once failed to boot due to bn permissions (#524).
chmod 755 "${SRC}/opt0/bn/bn" 2>/dev/null || true
chmod 755 "${SRC}/opt0/bn/modules/player.so" 2>/dev/null || true

echo "==> Linting ${SRC}/opt0/bn against English base..."
if ! python3 "${ROOT}/scripts/helper/lint-language-pack.py" "${SRC}/opt0/bn"; then
  if [[ "${PSBBN_SKIP_LINT:-0}" == "1" ]]; then
    echo "[!] PSBBN_SKIP_LINT=1: building a bnupdate that FAILED lint. Do not send it for review." >&2
  else
    echo "[X] Lint failed; not building bnupdate. Fix the errors above." >&2
    exit 1
  fi
fi

mkdir -p "${OUT_DIR}"
# Parent of opt0 so archive root is ./opt0/...
# COPYFILE_DISABLE stops macOS tar from adding ._* AppleDouble files.
(
  cd "${SRC}"
  COPYFILE_DISABLE=1 tar --format=ustar --exclude='._*' --exclude='.DS_Store' -czf "${OUT}" opt0
)

# Re-lint the archive itself: catches anything tar added.
if ! python3 "${ROOT}/scripts/helper/lint-language-pack.py" "${OUT}" >/dev/null; then
  echo "[X] Built archive fails lint (see: lint-language-pack.py ${OUT}); removing it." >&2
  rm -f "${OUT}"
  exit 1
fi

echo "[✓] Built ${OUT}"
echo "    $(tar -tzf "${OUT}" | wc -l) entries, $(du -h "${OUT}" | cut -f1)"
echo
echo "Test: copy to FAT32 USB as bnupdate.tar.gz, on PS2 run: bnupdate"
echo "Do not commit this tarball or language-pak to GitHub for distribution —"
echo "official packs go to Archive.org via CosmicScale (see issue #641)."
