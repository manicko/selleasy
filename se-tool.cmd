@echo off
setlocal
set "PY=%~dp0components\tools\photo-xmp\Scripts\python.exe"
if not exist "%PY%" (
  echo SellEasy Python environment missing. Run install.cmd. 1>&2
  exit /b 1
)
"%PY%" -X utf8 -I "%~dp0components\scripts\run_tool.py" %*
exit /b %errorlevel%
