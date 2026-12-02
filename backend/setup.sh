#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
[ -f .env ] || cp .env.example .env
mkdir -p data
.venv/bin/python -m app.infrastructure.database.seed
echo "Setup complete. Edit .env, then run ./start.sh"
