#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UUID="vtt-wayland@local"
SOURCE_DIR="${ROOT_DIR}/gnome-extension/${UUID}"
TARGET_DIR="${HOME}/.local/share/gnome-shell/extensions/${UUID}"
BACKEND_COMMAND="${VTTCTL_BIN:-${ROOT_DIR}/.venv/bin/vttctl}"
ENV_FILE="${VTT_APP_ENV_FILE:-${ROOT_DIR}/.env.local}"

mkdir -p "${TARGET_DIR}"
rm -rf "${TARGET_DIR}"/*
cp -r "${SOURCE_DIR}"/* "${TARGET_DIR}/"

if command -v glib-compile-schemas >/dev/null 2>&1; then
    glib-compile-schemas "${TARGET_DIR}/schemas"
fi

if command -v gsettings >/dev/null 2>&1; then
    gsettings set org.gnome.shell.extensions.vtt-wayland backend-command "${BACKEND_COMMAND}"
    gsettings set org.gnome.shell.extensions.vtt-wayland env-file "${ENV_FILE}"
fi

if command -v gnome-extensions >/dev/null 2>&1; then
    gnome-extensions enable "${UUID}" || true
fi

printf 'Installed extension to %s\n' "${TARGET_DIR}"
printf 'Configured backend command: %s\n' "${BACKEND_COMMAND}"
printf 'Configured env file: %s\n' "${ENV_FILE}"
printf 'If GNOME Shell does not pick up the change immediately, log out and back in.\n'