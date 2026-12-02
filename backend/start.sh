#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
PROFILE="${1:-STANDALONE_LOCAL}"
mkdir -p data
RUNTIME_PROFILE="$PROFILE" AUTO_START_WORKERS=true nohup .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 > data/futureco.log 2>&1 &
echo $! > data/futureco.pid
echo "FutureCo started: $PROFILE — http://127.0.0.1:8000/lab/"
