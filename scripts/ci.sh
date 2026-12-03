#!/usr/bin/env bash
# ==============================================================================
# CI Pipeline Script for Personalised Learning Buddy (Bash)
# ==============================================================================
set -euo pipefail

if [ -f "/mnt/c/Program Files/Python313/python.exe" ]; then
    PYTHON_CMD="/mnt/c/Program Files/Python313/python.exe"
elif [ -f "/c/Program Files/Python313/python.exe" ]; then
    PYTHON_CMD="/c/Program Files/Python313/python.exe"
elif command -v python &> /dev/null; then
    PYTHON_CMD=python
elif command -v python3 &> /dev/null; then
    PYTHON_CMD=python3
else
    PYTHON_CMD=python
fi

echo "=== Step 1: Validating Clean Architecture Import Boundaries ==="
"$PYTHON_CMD" -m pytest tests/unit/test_import_boundaries.py -q

echo "=== Step 2: Running Automated Test Suites (Unit, Integration, Conformance) ==="
"$PYTHON_CMD" -m pytest tests -q

echo "=== Step 3: Running Persona Conformance Matrix ==="
"$PYTHON_CMD" scripts/run_conformance.py

echo "=== Step 4: Knowledge-Base Integrity and Provenance Check ==="
"$PYTHON_CMD" scripts/check_data.py

echo "=== Step 4B: Foreign Key Orphan & List-Column Integrity Check ==="
"$PYTHON_CMD" scripts/check_fk_orphans.py

echo "=== Step 5: Secret & Hard-Coded Credential Scan ==="
# ci.sh / ci.ps1 contain the patterns themselves and must not match (ci.ps1 already excludes both).
if grep -rnEI "sk-proj-|AIzaSy|ghp_|AKIA" --exclude-dir={.git,.pytest_cache,node_modules} --exclude=ci.sh --exclude=ci.ps1 .; then
    echo "ERROR: Potential secrets detected in codebase!"
    exit 1
fi
echo "Secret scan passed cleanly."

echo "=== Step 5B: Hard-Coded Model Name Scan ==="
MODEL_VIOLATORS=$(grep -rnEI '"gpt-4|"gemini-1|"claude-3' app/ | grep -v "app/config.py" || true)
if [ -n "$MODEL_VIOLATORS" ]; then
    echo "ERROR: Hardcoded model names detected outside app/config.py:"
    echo "$MODEL_VIOLATORS"
    exit 1
fi
echo "Hard-coded model scan passed cleanly. All model names configured strictly via environment."

echo "=== Step 6: Zero-Outbound Network Code Audit ==="
VIOLATORS=$(grep -rnEI "import requests|from requests|urllib\.request|import socket" app/ | grep -v "app/llm/client.py" || true)
if [ -n "$VIOLATORS" ]; then
    echo "ERROR: Network access code detected outside app/llm/client.py:"
    echo "$VIOLATORS"
    exit 1
fi
echo "Airgap scan passed cleanly. All network I/O strictly isolated to app/llm/client.py."

echo "=== Step 6B: Frontend External Asset & CDN Scan ==="
CDN_VIOLATORS=$(git grep -nE "https?://" app/templates app/static || true)
if [ -n "$CDN_VIOLATORS" ]; then
    echo "ERROR: External URL / CDN assets detected in app/templates or app/static:"
    echo "$CDN_VIOLATORS"
    exit 1
fi
echo "Frontend asset audit passed cleanly. Zero external CDN or network dependencies."

echo "✅ ALL CI PIPELINE CHECKS PASSED SUCCESSFULLY!"
exit 0

