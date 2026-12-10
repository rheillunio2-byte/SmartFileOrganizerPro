#!/bin/sh
cd "$(dirname "$0")"
PY=python3; command -v python3 >/dev/null 2>&1 || PY=python
$PY -c "import customtkinter, PIL" >/dev/null 2>&1 || $PY -m pip install -r requirements.txt || exit 1
exec $PY app.py
