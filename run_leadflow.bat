@echo off
setlocal
cd /d "%~dp0"
py -3 -m app.main
if errorlevel 1 (
  echo.
  echo LeadFlow could not start. Verify Python 3 is installed and run:
  echo   py -3 -m app.main
  pause
)
