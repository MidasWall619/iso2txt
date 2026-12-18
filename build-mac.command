#!/bin/sh
# Builds iso2txt for this Mac. Double-click it in Finder, or run it in Terminal.
# The app ends up in dist/ and a zip of it in out/.
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt -r requirements-dev.txt
.venv/bin/python packaging/build.py
open out
