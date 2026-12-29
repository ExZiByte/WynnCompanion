#!/usr/bin/env bash
# Stable updater and launcher: one command on every update/start.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
exec python3 wynn_update.py "$@"
