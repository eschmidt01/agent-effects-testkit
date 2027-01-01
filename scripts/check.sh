#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

# Run the checks supported by the active environment. CI selects each target explicitly.
if python -c "from importlib.util import find_spec; raise SystemExit(find_spec('langgraph') is None)"; then
    make check-langgraph
else
    make check
fi

if command -v mkdocs >/dev/null; then
    make check-docs
fi
