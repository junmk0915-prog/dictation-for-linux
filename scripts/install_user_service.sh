#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT_NAME="vtt-app.service"
SOURCE_UNIT="${ROOT_DIR}/systemd/${UNIT_NAME}"
TARGET_DIR="${HOME}/.config/systemd/user"
TARGET_UNIT="${TARGET_DIR}/${UNIT_NAME}"
VTT_APP_ROOT="${VTT_APP_ROOT:-${ROOT_DIR}}"
VTTCTL_BIN="${VTTCTL_BIN:-${VTT_APP_ROOT}/.venv/bin/vttctl}"
VTT_APP_ENV_FILE="${VTT_APP_ENV_FILE:-${VTT_APP_ROOT}/.env.local}"

escape_sed_replacement() {
	printf '%s' "$1" | sed -e 's/[\/&]/\\&/g'
}

mkdir -p "${TARGET_DIR}"
sed \
	-e "s|{{VTT_APP_ROOT}}|$(escape_sed_replacement "${VTT_APP_ROOT}")|g" \
	-e "s|{{VTTCTL_BIN}}|$(escape_sed_replacement "${VTTCTL_BIN}")|g" \
	-e "s|{{VTT_APP_ENV_FILE}}|$(escape_sed_replacement "${VTT_APP_ENV_FILE}")|g" \
	"${SOURCE_UNIT}" > "${TARGET_UNIT}"

systemctl --user daemon-reload
systemctl --user enable --now "${UNIT_NAME}"

printf 'Installed and started %s\n' "${UNIT_NAME}"
printf 'Check status with: systemctl --user status %s\n' "${UNIT_NAME}"