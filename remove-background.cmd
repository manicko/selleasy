@echo off
setlocal
set "PYTHONUTF8=1"
set "PY=%~dp0.selleasy\rembg\Scripts\python.exe"
if not exist "%PY%" (
  echo Background removal is not installed. Run install.cmd. 1>&2
  exit /b 1
)
"%PY%" -X utf8 -I "%~dp0components\scripts\background_removal.py" %*
exit /b %errorlevel%
