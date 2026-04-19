#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEMPLATE_PATH="${ROOT_DIR}/systemd/ydotoold.service.template"
TARGET_PATH="/etc/systemd/system/ydotoold.service"
USER_NAME="${SUDO_USER:-${USER}}"
USER_UID="$(id -u "${USER_NAME}")"
USER_GID="$(id -g "${USER_NAME}")"
SOCKET_PATH="/tmp/.ydotool_socket"

if [[ "${EUID}" -ne 0 ]]; then
    printf 'Run this script with sudo.\n' >&2
    exit 1
fi

if ! command -v ydotoold >/dev/null 2>&1; then
    printf 'ydotoold is not installed. Install packages first: sudo apt install -y ydotool ydotoold\n' >&2
    exit 1
fi

sed \
    -e "s|%UID%|${USER_UID}|g" \
    -e "s|%GID%|${USER_GID}|g" \
    "${TEMPLATE_PATH}" > "${TARGET_PATH}"

systemctl daemon-reload
systemctl stop ydotoold.service 2>/dev/null || true
rm -f "${SOCKET_PATH}"
systemctl enable --now ydotoold.service

printf 'Installed and started ydotoold.service\n'
printf 'Socket path: %s\n' "${SOCKET_PATH}"
printf 'Check status with: systemctl status ydotoold.service\n'