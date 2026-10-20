#!/usr/bin/env bash
# Set up the virtual environment (first run only) and run the demo.
# Usage: ./run.sh                       all grades, 37.5 t/h
#        ./run.sh --grade LLDPE --rate 40
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
fi

.venv/bin/python demo.py "$@"
