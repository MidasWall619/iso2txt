# Builds iso2txt for Windows. Right-click > Run with PowerShell. The download ends up in out\.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
python -m venv .venv
.venv\Scripts\pip install -q -r requirements.txt -r requirements-dev.txt
.venv\Scripts\python packaging\build.py
