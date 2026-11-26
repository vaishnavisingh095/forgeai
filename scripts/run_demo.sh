#!/usr/bin/env bash
set -euo pipefail

# Usage: ./scripts/run_demo.sh [demo1|demo2|both]
TARGET="${1:-both}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_ROOT"

if [ -x ".venv/bin/python" ]; then
    PYTHON=".venv/bin/python"
else
    PYTHON="python3"
fi

echo "Running ForgeAI demo: $TARGET"
"$PYTHON" main.py demo --run "$TARGET" --no-interactive
