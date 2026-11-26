@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\pythonw.exe" (
  start "ChessWin" ".venv\Scripts\pythonw.exe" "main.py"
) else (
  py -3 "main.py"
)
