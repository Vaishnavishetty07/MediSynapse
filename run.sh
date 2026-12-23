#!/usr/bin/env bash
# One-step start for Mac and Linux:  bash run.sh
set -e
cd "$(dirname "$0")"
PY=python3
command -v $PY >/dev/null || { echo "Python 3 is not installed. Get it from https://www.python.org/downloads/"; exit 1; }
if [ ! -d venv ]; then
  echo "Setting up (first run only, about a minute)..."
  $PY -m venv venv
  ./venv/bin/pip install --quiet --upgrade pip
  ./venv/bin/pip install --quiet -r requirements.txt
fi
echo
echo "Starting MediSynapse. Open http://localhost:8080 in your browser (demo logins are on the sign-in page)."
echo "Press Ctrl+C in this window to stop it."
echo
./venv/bin/python app.py
