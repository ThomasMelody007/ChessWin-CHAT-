# ChessWin

Offline Windows desktop chess analysis with PySide6 and Stockfish. **Not for assistance in live rated or competitive games.** No Chess.com integration or live-play assistance.

## Windows installation

1. Install Python 3.12 or later from python.org, ticking *Add Python to PATH*.
2. Double-click `Install.bat`, or open PowerShell and run:
   ```powershell
   py -3 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
3. Download Stockfish for Windows from https://stockfishchess.org/download/ and unzip it. In ChessWin **Settings**, use **Browse** to select the `stockfish*.exe` executable.
4. Double-click `ChessWin.bat`, or run `.\.venv\Scripts\python.exe main.py`.
5. For a desktop shortcut: right-click `run_windows.bat` → **Show more options** → **Create shortcut**; move the shortcut to your desktop.

## Features

- Interactive legal-move chessboard, white/black rotation, reset, FEN load/copy.
- Local Stockfish analysis (best move, multiple candidates, principal variations, centipawn/mate scores, depth, nodes, speed).
- Background worker, no processing for unchanged positions, engine settings, move highlighting.
- Import an image; attempt square board detection and map all 64 squares.

**Current limitations:** Screenshot import locates the board and squares but does **not** recognise individual piece types. Manually enter FEN or moves; it does not monitor browsers. Screenshot-only images cannot reliably reveal the side to move, castling rights, or en passant. The GUI calculates a separate post-move evaluation. Recommendations describe observed tactical effects of legal moves, not a complete strategic explanation. Analysis tasks are run to completion and Pause/Stop do not instantly terminate a running Stockfish search.

## Optional executable

Install PyInstaller in the virtual environment and run:

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --windowed --name ChessWin main.py
```

Executable: `dist\ChessWin\ChessWin.exe` (Stockfish remains a separate download; configure its path). Windows packaging must be done on Windows.

## Development

`python -m compileall -q main.py chess_assistant` checks syntax. Tests: `python -m unittest discover -s chess_assistant/tests -v`.

## V3
Stockfish vs Stockfish mode plays both sides at the selected opponent depth. Pause or Stop halts automatic moves; Start resumes. Reset starts a new game. Game results show the winner or draw and termination reason. Draw claims are accepted automatically.

## V4
Adds move arrows, separate Stockfish skill levels (0–20, not Elo), clocks, captured pieces and PGN import/export. Runtime verification on Windows pending.

## V5
Game review evaluates each played move against a full-strength best move in a separate worker. Accuracy is a custom mean exponential centipawn-loss score, not Chess.com accuracy. Graph shows played-move evaluations from White's perspective, clipped at ±10 pawns. Elo limiting is optional and clamped to the installed engine's supported range. Windows move sounds are optional. Review is manual and pauses play. Tournament automation and screenshot piece recognition remain outstanding.

## V6
Sidebar shortcuts, six persistent board themes, full-screen toggle, read-only move history preview and automatic last-game PGN saving (~/.chesswin/last-game.pgn). History preview pauses the engine; return to Live and press Start to resume.
