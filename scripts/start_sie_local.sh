#!/usr/bin/env bash
# Start a local SIE server (open-source, Apache-2.0) for PatchPilot.
# Requires: pip install "sie-server[local]"  (Python 3.12)
# Serverless alternative: export SIE_API_KEY=... (free $20 credits, no card,
# from https://console.superlinked.com) and skip this script entirely.
set -euo pipefail
export SIE_TELEMETRY_DISABLED=1
export DO_NOT_TRACK=1
exec sie-server serve --port 8080
