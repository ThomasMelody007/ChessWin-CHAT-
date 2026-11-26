@echo off
cd /d "%~dp0"
py -3 -c "import sys; assert sys.version_info >= (3,12)" || goto fail
if not exist .venv\Scripts\python.exe py -3 -m venv .venv
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m unittest discover -s chess_assistant/tests -v
if errorlevel 1 goto fail
echo Installation complete. Download Stockfish from https://stockfishchess.org/download/ and select it in Settings.
pause
exit /b 0
:fail
echo Installation failed. Install Python 3.12 or newer and check the error above.
pause
exit /b 1
