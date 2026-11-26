#!/bin/bash
# Starts the Car Sales CRM on macOS (double-click in Finder or run in Terminal)
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
fi
.venv/bin/python -m streamlit run app.py
