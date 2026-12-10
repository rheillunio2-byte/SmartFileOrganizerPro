@echo off
cd /d "%~dp0"
title Smart File Organizer Pro
set PY=
where py >nul 2>nul && set PY=py
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY (
  echo Python 3.10 or newer was not found.
  echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH", then run this again.
  pause
  exit /b 1
)
%PY% -c "import customtkinter, PIL" >nul 2>nul || (
  echo Installing the required packages. This only happens the first time...
  %PY% -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Install failed. Check your internet connection and try again.
    pause
    exit /b 1
  )
)
%PY% app.py
if errorlevel 1 pause
