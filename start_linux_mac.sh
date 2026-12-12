#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
printf '%s\n' 'Open http://127.0.0.1:8765 after the server starts.'
exec .venv/bin/python -m nmpas.server
