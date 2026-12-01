#!/usr/bin/env bash
# Thin forwarder. flash-attn is per-engine now: training runs in an isolated venv
# under extensions/<engine>/, so installing into the GUI environment has no effect.
# Use scripts/cli/bootstrap.py for a full install, or this script for one engine.
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENGINE="${1:-kohya}"

if [[ -x "$PROJECT_ROOT/venv/bin/python" ]]; then
  PYTHON="$PROJECT_ROOT/venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON="$(command -v python3)"
else
  echo "Python not found. Install Python 3.10+ first." >&2
  exit 1
fi

export PYTHONUTF8=1
export PYTHONPATH="$PROJECT_ROOT"

echo "flash-attn is optional and only affects the engine you name."
echo "Target engine: $ENGINE"
echo
exec "$PYTHON" "$PROJECT_ROOT/scripts/cli/install_flash_attn.py" --engine "$ENGINE" "${@:2}"
