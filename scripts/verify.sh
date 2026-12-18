#!/bin/sh
set -eu

PYTHON="${PYTHON:-python3}"
export PYTHONPATH="src"

echo "[1/4] Checking repository hygiene..."
"$PYTHON" tools/check_repo_hygiene.py

echo "[2/4] Checking lint and line lengths..."
"$PYTHON" tools/check_lint.py

echo "[3/4] Running test suite and AST coverage..."
"$PYTHON" tools/run_tests.py

echo "[4/4] Verifying published numbers against docs/metrics.json..."
"$PYTHON" tools/check_numbers.py

echo "All verification checks passed."
