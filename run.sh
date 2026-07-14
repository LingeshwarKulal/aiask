#!/usr/bin/env bash
set -euo pipefail

if [[ ! -f .env ]]; then
  echo "Missing .env. Copy .env.example to .env and set APP_API_KEY." >&2
  exit 1
fi

python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
