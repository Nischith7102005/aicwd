#!/usr/bin/env bash
# Rebuild the workbook and run both test suites.
#   bash "experiments/dashboard-redesign/verify.sh"
set -euo pipefail
cd "$(dirname "$0")/../.."

if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
    .venv/bin/pip -q install openpyxl pycel
fi

echo "== rebuilding workbook =="
.venv/bin/python "experiments/dashboard-redesign/build_workbook.py"

echo
echo "== workbook tests =="
.venv/bin/python "experiments/dashboard-redesign/test_workbook.py"

echo
echo "== GA4 tagging tests =="
node "experiments/dashboard-redesign/test_ab.js"
