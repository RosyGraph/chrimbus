#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

exec sudo "$script_dir/.venv/bin/python" "$script_dir/play_animation.py" "$@"
