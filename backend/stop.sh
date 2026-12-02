#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
if [ -f data/futureco.pid ]; then kill "$(cat data/futureco.pid)" 2>/dev/null || true; rm -f data/futureco.pid; fi
echo "FutureCo stopped"
