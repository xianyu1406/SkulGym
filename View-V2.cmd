@echo off
setlocal
cd /d "%~dp0"
uv run --locked python tools/v2.py --mode view --index 57
