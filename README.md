# Grandmaster AI — Intelligent Chess Studio

A modern, full-stack **AI-powered Chess Application** built with **Python Flask**, **Stockfish**, **python-chess**, **SQLite**, **Bootstrap 5**, and **Vanilla ES6 JavaScript**.

---

## Features

### 1. Core Chess Gameplay
- Interactive **8×8 chessboard** with **drag-and-drop** and **click-to-move** controls.
- Authoritative server-side rules via `python-chess`: legal move generation/highlighting, **castling**, **en passant**, **pawn promotion picker** (Queen, Rook, Bishop, Knight), **check**, **checkmate**, **stalemate**, **insufficient material**, **threefold repetition**, and **50-move rule** draws.
- **Undo**, **Redo**, and **Restart** game controls, plus **Board Flip** and **3 Board Themes** (Slate, Walnut, Tournament Green).
- Live **Move History** in Standard Algebraic Notation (SAN) with clickable move preview.

### 2. Stockfish AI Opponent
- Powered by the **Stockfish UCI chess engine** (`Skill Level` + depth/time tuning).
- **4 Difficulty Levels**: Beginner (~800), Intermediate (~1350), Advanced (~1850), and Expert (~2600+).
- Play as **White** or **Black** with live **AI Thinking** status indicator.
- **AI Hint** system highlighting the recommended move with centipawn evaluation, principal variation, and a human-readable explanation.

### 3. Five Game & Training Modes
- **Play AI**: Full matches against Stockfish with configurable time controls (`Unlimited`, `3+2`, `5+0`, `10+0`).
- **2P Local**: Pass-and-play local two-player mode on the same device.
- **Practice**: Free analysis board with custom FEN loading, live Stockfish evaluation bar, and top 3 engine lines.
- **Openings**: Interactive repertoire trainer covering 8 classical openings (Italian Game, Ruy Lopez, Queen's Gambit, London System, Sicilian Defense, French Defense, Caro-Kann, King's Indian).
- **Puzzles**: 10 tactical puzzles (back-rank mates, smothered mates, skewers, discovered checks, underpromotion forks, queen sacrifices) with hints, streaks, and solution replay.

### 4. Post-Game AI Analyzer & Dashboard
- Move-by-move Stockfish evaluation classifying **Excellent**, **Good**, **Inaccuracy**, **Mistake**, and **Blunder** moves.
- Interactive **Evaluation Graph**, White/Black **Accuracy %**, Opening/Middlegame/Endgame ACPL phase breakdown, move-level natural-language explanations, better move suggestions, and **personalized improvement coaching**.
- **SQLite** database storing user accounts (`Werkzeug` password hashing), match history, ratings, puzzle attempts, and a **Stats Dashboard** (Wins, Losses, Draws, Win Rate, Difficulty Breakdown).

---

## Project Structure

```text
ai-chess/
├── ai/
│   ├── __init__.py
│   ├── curriculum.py          # Curated chess openings & tactical puzzles
│   ├── game_analyzer.py       # Post-game move classifier & AI coach
│   └── stockfish_engine.py    # Stockfish UCI engine manager & difficulty profiles
├── backend/
│   ├── __init__.py
│   ├── app.py                 # Flask application factory
│   ├── chess_service.py       # ChessGameSession rules, history & undo/redo
│   ├── config.py              # App config & Stockfish binary auto-discovery
│   ├── database.py            # SQLite schema & queries
│   └── routes/
│       ├── __init__.py
│       ├── analysis.py        # /api/analysis/* endpoints
│       ├── auth.py            # /api/auth/* endpoints
│       ├── game.py            # /api/game/* endpoints
│       ├── learning.py        # /api/learning/* endpoints
│       └── stats.py           # /api/stats/* endpoints
├── frontend/
│   ├── templates/
│   │   └── index.html         # Responsive Bootstrap 5 single-page interface
│   └── static/
│       ├── css/styles.css     # Dark theme, animations & board styling
│       └── js/
│           ├── analysis_ui.js # Eval bar, SVG eval chart & coaching report
│           ├── api.js         # Backend REST client
│           ├── app.js         # Main controller for all modes & timers
│           ├── board.js       # 8x8 interactive chessboard component
│           ├── dashboard.js   # W/L/D stats & match history UI
│           ├── pieces.js      # Inline SVG Staunton chess pieces
│           └── sounds.js      # Web Audio API chess sound effects
├── tests/
│   ├── test_ai_engine.py
│   ├── test_api_and_db.py
│   └── test_chess_rules.py
├── requirements.txt
├── run.py
└── README.md
```

---

## Installation & Setup

### Prerequisites
- **Python 3.10+** (verified with Python 3.12)
- **Stockfish** UCI chess engine binary

### Step-by-Step Setup (Windows)
1. **Install Python & Stockfish** (if not already installed):
   ```powershell
   winget install Python.Python.3.12
   winget install Stockfish.Stockfish
   ```
   *(On macOS: `brew install stockfish`; on Ubuntu/Debian: `sudo apt install stockfish`.)*

2. **Navigate to the project directory and create a virtual environment**:
   ```powershell
   cd C:\Users\sshar\.gemini\antigravity\scratch\ai-chess
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. **Install Python dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```

4. *(Optional)* If Stockfish is in a non-standard location, set `STOCKFISH_PATH`:
   ```powershell
   $env:STOCKFISH_PATH = "C:\path\to\stockfish.exe"
   ```
   *(By default, `backend/config.py` automatically detects Stockfish from `PATH`, `ai/bin/`, WinGet packages, or standard Unix paths.)*

5. **Run the automated test suite**:
   ```powershell
   pytest -v
   ```

6. **Start the application**:
   ```powershell
   python run.py
   ```
   Open **http://127.0.0.1:5000** in your browser.
