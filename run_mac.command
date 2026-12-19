#!/bin/bash
# Clicker for Mac launcher. Run from the Clicker folder downloaded from GitHub.
cd "$(dirname "$0")" || exit 1
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is needed. Install it from https://www.python.org/downloads/ and run this again."
  read -r -p "Press Enter to close."
  exit 1
fi
if [ ! -d ".venv" ]; then
  python3 -m venv .venv 2>/dev/null || true
fi
if [ -f ".venv/bin/activate" ]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi
if ! python3 -c "import tkinter, PIL, qrcode" >/dev/null 2>&1; then
  echo "Installing the small packages Clicker needs..."
  python3 -m pip install --quiet -r requirements-mac.txt
fi
python3 -m clicker.mac_app
status=$?
if [ $status -ne 0 ]; then
  echo "Clicker closed with a problem (code $status)."
  read -r -p "Press Enter to close."
fi
exit $status
