#!/usr/bin/env bash
# Install the tier-1 training backends (kohya, ai-toolkit, kohaku-moss) into their
# own isolated venvs under extensions/. Safe to re-run; read config/upstream-lock.json
# for the pinned upstream revision of each engine.
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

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

exec "$PYTHON" "$PROJECT_ROOT/scripts/cli/bootstrap.py" "$@"
