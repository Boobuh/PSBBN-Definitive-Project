#!/usr/bin/env bash
#
# Apply OPL / wLaunchELF / POPSLoader language settings on the mounted OPL partition.
#
# Usage: ./scripts/helper/apply-launcher-language.sh <lang> [ENTER]
#   lang   PSBBN language code (eng, fre, ukr, ...)
#   ENTER  X or O (default: O for jpn, X otherwise)
#
# Environment:
#   OPL         Mounted OPL path (default: scripts/OPL under repo root)
#   ASSETS_DIR  Asset tree (default: scripts/assets)
#   LOG_FILE    Optional log target (default: discard)

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OPL="${OPL:-${ROOT}/scripts/OPL}"
ASSETS_DIR="${ASSETS_DIR:-${ROOT}/scripts/assets}"
LOG_FILE="${LOG_FILE:-/dev/null}"

lang="${1:?language code required}"
ENTER="${2:-}"

case "$lang" in
    jpn)
        OPL_LANG="japanese"
        R3CONFIG_LANG="en"
        WLE_LANG="english"
        PLOAD_LANG="EN"
        ENTER="${ENTER:-O}"
        ;;
    fre)
        OPL_LANG="French"
        R3CONFIG_LANG="fr"
        WLE_LANG="french"
        PLOAD_LANG="FR"
        ENTER="${ENTER:-X}"
        ;;
    spa)
        OPL_LANG="Spanish"
        R3CONFIG_LANG="es"
        WLE_LANG="spanish"
        PLOAD_LANG="ES"
        ENTER="${ENTER:-X}"
        ;;
    ger)
        OPL_LANG="German"
        R3CONFIG_LANG="de"
        WLE_LANG="german"
        PLOAD_LANG="DE"
        ENTER="${ENTER:-X}"
        ;;
    ita)
        OPL_LANG="Italian"
        R3CONFIG_LANG="en"
        WLE_LANG="italian"
        PLOAD_LANG="IT"
        ENTER="${ENTER:-X}"
        ;;
    por)
        OPL_LANG="Portuguese_BR"
        R3CONFIG_LANG="pt"
        WLE_LANG="brazilian"
        PLOAD_LANG="PT"
        ENTER="${ENTER:-X}"
        ;;
    hun)
        OPL_LANG="Hungarian"
        R3CONFIG_LANG="en"
        WLE_LANG="hungarian"
        PLOAD_LANG="HU"
        ENTER="${ENTER:-X}"
        ;;
    ukr)
        OPL_LANG="Ukrainian"
        R3CONFIG_LANG="en"
        WLE_LANG="ukrainian"
        PLOAD_LANG="UK"
        ENTER="${ENTER:-X}"
        ;;
    *)
        OPL_LANG="English (internal)"
        R3CONFIG_LANG="en"
        WLE_LANG="english"
        PLOAD_LANG="EN"
        ENTER="${ENTER:-X}"
        ;;
esac

if [[ "$ENTER" == "O" ]]; then
    OPL_ENTER="0"
    R3CONFIG_ENTER="1"
    WLE_ENTER="0"
else
    OPL_ENTER="1"
    R3CONFIG_ENTER="0"
    WLE_ENTER="1"
fi

echo "Applying launcher language settings: $lang (OPL=$OPL_LANG)" >> "${LOG_FILE}"

mkdir -p "${OPL}/LNG" "${OPL}/POPS"
cp -f "${ASSETS_DIR}/OPL/LNG"/* "${OPL}/LNG/" >> "${LOG_FILE}" 2>&1

if [[ "$lang" == "jpn" ]]; then
    rm -f "${OPL}/POPS/"{IGR_BG.TM2,IGR_NO.TM2,IGR_YES.TM2} 2>> "${LOG_FILE}" || true
elif [[ -d "${ASSETS_DIR}/POPStarter/${lang}" ]]; then
    cp -f "${ASSETS_DIR}/POPStarter/${lang}/"{IGR_BG.TM2,IGR_NO.TM2,IGR_YES.TM2} "${OPL}/POPS/" >> "${LOG_FILE}" 2>&1
fi

if [[ -f "${OPL}/conf_opl.cfg" ]]; then
    sed -i \
        -e '/^enable_coverart=/d' \
        -e '/^default_device=/d' \
        -e '/^usb_mode=/d' \
        -e '/^app_mode=/d' \
        -e '/^enable_bdm_hdd=/d' \
        -e '/^language_text=/d' \
        -e '/^swap_select_btn=/d' \
        "${OPL}/conf_opl.cfg"
fi

cat >> "${OPL}/conf_opl.cfg" <<EOL
enable_coverart=1
default_device=0
usb_mode=2
app_mode=2
enable_bdm_hdd=1
language_text=$OPL_LANG
swap_select_btn=$OPL_ENTER
EOL

if [[ -d "${OPL}/APPS/SYS_R3CONFIGURATOR" ]]; then
    if [[ -f "${OPL}/APPS/SYS_R3CONFIGURATOR/r3configurator.cnf" ]]; then
        sed -i \
            -e '/^default_language[[:space:]]*=/d' \
            -e '/^show_freemcboot[[:space:]]*=/d' \
            -e '/^show_freehddboot[[:space:]]*=/d' \
            -e '/^show_osdmenu[[:space:]]*=/d' \
            -e '/^show_osdmenu_mbr[[:space:]]*=/d' \
            -e '/^show_hosdmenu[[:space:]]*=/d' \
            -e '/^show_ps2bbl[[:space:]]*=/d' \
            -e '/^show_psxbbl[[:space:]]*=/d' \
            -e '/^swap_buttons[[:space:]]*=/d' \
            "${OPL}/APPS/SYS_R3CONFIGURATOR/r3configurator.cnf"
    fi

    cat >> "${OPL}/APPS/SYS_R3CONFIGURATOR/r3configurator.cnf" <<EOL
default_language = $R3CONFIG_LANG
show_freemcboot = 0
show_freehddboot = 0
show_osdmenu = 0
show_osdmenu_mbr = 1
show_hosdmenu = 1
show_ps2bbl = 0
show_psxbbl = 0
swap_buttons = $R3CONFIG_ENTER
EOL
fi

if [[ -d "${OPL}/APPS/APP_WLE-R3Z" ]]; then
    if [[ -f "${OPL}/APPS/APP_WLE-R3Z/LAUNCHELF.CNF" ]]; then
        sed -i \
            -e '/^language[[:space:]]*=/d' \
            -e '/^GUI_Swap_Keys[[:space:]]*=/d' \
            "${OPL}/APPS/APP_WLE-R3Z/LAUNCHELF.CNF"
    fi

    cat >> "${OPL}/APPS/APP_WLE-R3Z/LAUNCHELF.CNF" <<EOL
language = $WLE_LANG
GUI_Swap_Keys = $WLE_ENTER
EOL
fi

if [[ -d "${OPL}/POPS" ]]; then
    if [[ -f "${OPL}/POPS/.pldrs" ]]; then
        sed -i -e '/^LANGUAGE=/d' "${OPL}/POPS/.pldrs"
    fi

    cat >> "${OPL}/POPS/.pldrs" <<EOL
LANGUAGE=$PLOAD_LANG
EOL
fi

echo "[✓] Launcher language applied: $lang" >> "${LOG_FILE}"
