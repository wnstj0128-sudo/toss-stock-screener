#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
if [ ! -f data/futureco.pid ] || ! kill -0 "$(cat data/futureco.pid)" 2>/dev/null; then echo OFFLINE; exit 1; fi
curl -fsS http://127.0.0.1:8000/api/v1/lab/status
