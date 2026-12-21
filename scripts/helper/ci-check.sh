#!/usr/bin/env bash
# Every Ukrainian check in one place, for CI and before a push.
#
#   scripts/helper/ci-check.sh          # tests + installer lint + OPL .lng (fast, offline after first run)
#   scripts/helper/ci-check.sh --pack   # also regenerate the console pack from the committed
#                                       # glossaries and lint it against Language-Packs eng/
#
# --pack only creates translations/PSBBN_Ukrainian when it is missing; an existing
# workspace is re-translated in place (offline, from the committed glossaries).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${ROOT}"
HELPER="scripts/helper"

echo "==> Unit tests"
python3 -m unittest discover -s "${HELPER}/tests"

echo "==> Installer text, launcher, README and wiring (ukr)"
python3 "${HELPER}/lint-installer-lang.py" --lang ukr

echo "==> OPL lang_Ukrainian.lng vs RiptOPL base"
python3 "${HELPER}/build-opl-lng.py" --check

if [[ "${1:-}" != "--pack" ]]; then
    exit 0
fi

WS="${ROOT}/translations"
LP="${WS}/PSBBN-Definitive-Project-Language-Packs"
BN="${WS}/PSBBN_Ukrainian/opt0/bn"
if [[ ! -d "${LP}/eng/script" ]]; then
    echo "==> Cloning CosmicScale Language-Packs (English base)"
    git clone --depth 1 https://github.com/CosmicScale/PSBBN-Definitive-Project-Language-Packs.git "${LP}"
fi
if [[ ! -d "${BN}/script" ]]; then
    echo "==> Creating ${BN#"${ROOT}"/} from Language-Packs eng/"
    mkdir -p "${BN}"
    for part in data fonts im script; do
        [[ -d "${LP}/eng/${part}" ]] && cp -a "${LP}/eng/${part}" "${BN}/"
    done
    "${HELPER}/prepare-ukrainian-fonts.sh"
fi

echo "==> Applying committed glossaries (offline)"
python3 "${HELPER}/translate-psbbn-xml.py" --apply-only --include-japanese
python3 "${HELPER}/polish-guide-xml.py" --apply --offline
if [[ -d "${WS}/image-templates/Images" ]]; then
    echo "==> Rendering pictures (templates present)"
    python3 "${HELPER}/render-ukrainian-images.py"
else
    echo "==> Pictures not rendered: no translations/image-templates (setup-translation-workspace.sh)"
fi

echo "==> Console pack lint"
python3 "${HELPER}/lint-language-pack.py" "${BN}"
