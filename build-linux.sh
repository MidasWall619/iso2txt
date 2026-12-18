#!/bin/sh
# Builds iso2txt for Linux. The download ends up in out/.
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt -r requirements-dev.txt
.venv/bin/python packaging/build.py
