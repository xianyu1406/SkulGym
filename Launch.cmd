@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m skulgym.viewer %*
) else (
  uv run --locked skulgym %*
)
if errorlevel 1 pause
