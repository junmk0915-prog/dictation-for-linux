#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_PATH="${ROOT_DIR}/.venv"
PYTHON_BIN="${PYTHON_BIN:-python3}"
ALIYUN_PYPI="https://mirrors.aliyun.com/pypi/simple/"

if [[ ! -d "${VENV_PATH}" ]]; then
    "${PYTHON_BIN}" -m venv "${VENV_PATH}"
fi

"${VENV_PATH}/bin/python" -m pip install \
    --index-url "${ALIYUN_PYPI}" \
    --trusted-host mirrors.aliyun.com \
    --upgrade pip setuptools wheel

"${VENV_PATH}/bin/python" -m pip install \
    --index-url "${ALIYUN_PYPI}" \
    --trusted-host mirrors.aliyun.com \
    -e "${ROOT_DIR}"