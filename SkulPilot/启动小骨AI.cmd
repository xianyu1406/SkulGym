@echo off
setlocal
pushd "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
where pythonw.exe >nul 2>nul
if errorlevel 1 (
   echo Python 3.13 with Tk is required.
   pause
   popd
   exit /b 1
)
start "" pythonw.exe -B "%~dp0desktop.py"
popd
endlocal
