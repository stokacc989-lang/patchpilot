#!/usr/bin/env bash
# PatchPilot demo: unit tests -> SIE probe -> localization eval -> ticket demo.
# Usage: bash scripts/run_demo.sh [--backend auto|sie|local]
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PATCHPILOT_PYTHON:-python3}"
BACKEND="${2:-auto}"
echo "== PatchPilot unit tests =="
"$PY" -m pytest tests/ -q
echo
echo "== SIE probe (encode/score/classify/extract/guard) =="
"$PY" -m patchpilot --backend "$BACKEND" check-sie
echo
echo "== Localization eval (encode vs encode+rerank) =="
"$PY" -m patchpilot --backend "$BACKEND" eval
echo
echo "== Ticket-to-patch demo (T1..T4) =="
"$PY" -m patchpilot --backend "$BACKEND" demo
echo
echo "Reports: demo_output/*/report.md"
