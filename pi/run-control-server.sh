#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

exec sudo --preserve-env=CHRIMBUS_PI_API_KEY,CHRIMBUS_PI_HOST,CHRIMBUS_PI_PORT,CHRIMBUS_GAME_HOST,CHRIMBUS_GAME_PORT,CHRIMBUS_GAME_WS_PORT,CHRIMBUS_RAILWAY_PATTERN_URL,CHRIMBUS_PI_START_TIME,CHRIMBUS_PI_STOP_TIME,CHRIMBUS_API_ADMIN_URL \
  "$script_dir/.venv/bin/python" "$script_dir/control_server.py"
