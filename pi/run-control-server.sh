#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

exec sudo --preserve-env=CHRIMBUS_PI_API_KEY,CHRIMBUS_PI_HOST,CHRIMBUS_PI_PORT \
  "$script_dir/.venv/bin/python" "$script_dir/control_server.py"
