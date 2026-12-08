#!/bin/bash
# Alwaysdata: foreground processes; no Docker or root access required.
set -euo pipefail

task_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd -- "$task_root"
# Include user-installed tools when Alwaysdata starts a non-interactive service.
# .tools/bin holds programs from "tools-install": they exist only when the
# server lacked them (or had a too old version), so they go first.
export PATH="$task_root/.tools/bin:$task_root/venv/bin:$HOME/bin:$HOME/.local/bin:$PATH"
if [[ -f "$task_root/.tools/fonts/fonts.conf" ]]; then
    export FONTCONFIG_FILE="$task_root/.tools/fonts/fonts.conf"
fi
task_python="$task_root/venv/bin/python"
if [[ ! -x "$task_python" ]]; then
    task_system_python=""
    for task_candidate in python3.11 python3 python; do
        if command -v "$task_candidate" >/dev/null 2>&1; then
            task_system_python="$task_candidate"
            break
        fi
    done
    if [[ -z "$task_system_python" ]]; then
        echo "Python not found; install Python 3.11 first." >&2
        exit 1
    fi
    echo "Creating venv with $task_system_python ..." >&2
    "$task_system_python" -m venv "$task_root/venv"
    "$task_python" -m pip install --upgrade pip >&2
fi

# Installs a requirements file once, and again only after the file changes.
task_install_requirements() {
    local task_file="$1" task_stamp task_hash
    task_stamp="$task_root/venv/.$task_file.sha256"
    task_hash="$(sha256sum "$task_root/$task_file" | cut -d' ' -f1)"
    if [[ ! -f "$task_stamp" || "$(<"$task_stamp")" != "$task_hash" ]]; then
        echo "Installing $task_file ..." >&2
        "$task_python" -m pip install -r "$task_root/$task_file" >&2
        printf '%s\n' "$task_hash" > "$task_stamp"
    fi
}
task_install_requirements requirements.txt
if [[ "${1:-bot}" == "dashboard" ]]; then
    task_install_requirements requirements-dashboard.txt
fi

case "${1:-bot}" in
    bot)
        # Also starts the PO token provider when it is enabled and installed.
        exec "$task_python" -u scripts/pot_provider.py bot
        ;;
    dashboard)
        # Alwaysdata assigns IP and PORT to each User program website.
        exec "$task_python" -m uvicorn web.dashboard_app:app \
            --host "${IP:-::}" --port "${PORT:-5555}"
        ;;
    pot-install)
        exec "$task_python" -u scripts/pot_provider.py install
        ;;
    pot)
        exec "$task_python" -u scripts/pot_provider.py provider
        ;;
    tools-install)
        # No names: every missing tool (ffmpeg, mediainfo, node, fonts).
        shift
        exec "$task_python" -u scripts/install_tools.py "$@"
        ;;
    ffmpeg-install)
        shift
        exec "$task_python" -u scripts/install_tools.py ffmpeg "$@"
        ;;
    check)
        "$task_python" -c 'from CONFIG.config import Config; print("Configuration loaded successfully")'
        "$task_python" scripts/install_tools.py --status
        for task_binary in ffmpeg ffprobe mediainfo node; do
            if ! command -v "$task_binary" >/dev/null 2>&1; then
                echo "Missing executable on PATH: $task_binary" >&2
                echo "Install it with: bash scripts/start_alwaysdata.sh tools-install" >&2
                exit 1
            fi
        done
        "$task_python" scripts/pot_provider.py status
        ;;
    *)
        echo "Usage: bash scripts/start_alwaysdata.sh [bot|dashboard|check|tools-install|ffmpeg-install|pot-install|pot]" >&2
        exit 2
        ;;
esac
