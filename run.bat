@echo off
cd /d "%~dp0"
if exist "%~dp0hippo-SFSeditor.exe" (
  start "" "%~dp0hippo-SFSeditor.exe" %*
) else (
  py -3.14 run.py %*
)
if errorlevel 1 pause
