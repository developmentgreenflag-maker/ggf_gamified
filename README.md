# GreenFlag QuickMatch — original UI + working backend

Your original game UI, unchanged, plus a Flask backend that **saves the actual
result your game produces**.

## The one thing the earlier guide got wrong

Your game is a **two-player compatibility match**, not a trivia quiz. There are
no "correct" answers — each of the five statements is either *aligned* (both
tapped the same) or not, and the game already computes a **0–100 alignment %**
(`scoreRound(...).score`).

The earlier guide's save endpoint did `score = sum(a['correct']) * 15`. Your
answers are plain `0`/`1` values, so that line **crashes** (`'int' object is not
subscriptable`) — it was written for a different kind of game.

This version instead stores what your game actually outputs: the two names, the
mode, the alignment %, how many of the 5 signals matched, and the raw answers.

## Setup

Run these from the folder that holds `app.py` and `templates/` — don't `cd` into
a subfolder first.

**Windows (PowerShell):**

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

If PowerShell blocks the activate script, either run
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` for that session, or
skip activation entirely and call the venv's Python directly:
`.\venv\Scripts\python.exe app.py`.

**macOS / Linux:**

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open http://localhost:5000 → register → log in → play → the match saves itself,
and you can see it under **History**.

## What changed vs. your original files

- `templates/game.html` — your original HTML, **untouched except 3 tiny hooks**:
  it now fires a background save the moment both players answer question 5.
  Your beautiful animated result screen still plays exactly as before — the save
  happens silently, so a slow or missing backend never blocks the result.
- `app.py` — the corrected backend (see the note above).
- `templates/results.html` — a shareable permalink for a saved match, using your
  game's own language (alignment %, "aligned on X of 5", the same labels like
  "Strong GreenFlag"). Not "accuracy / correct answers".
- `templates/history.html` — a list of your past matches.
- `templates/login.html`, `register.html` — accounts.

## "No sign-up" is one of your game's selling points

Your start screen literally says *"No sign-up."* Forcing a login wall in front of
a grab-a-friend party game fights that. So there's a switch at the top of
`app.py`:

```python
REQUIRE_LOGIN_TO_PLAY = True   # set to False to let anyone play; matches still save as a guest
```

With it `False`, the game stays open, matches still save (as guest games with a
shareable `/results/<id>` link), and login just unlocks a personal History.

## Deploy free

- **Render**: push to GitHub → New Web Service → build `pip install -r requirements.txt`,
  start `gunicorn app:app`. (Add `gunicorn` to your install list.)
- **Replit**: create a Python repl, upload these files, press Run.

One caveat for any free host: SQLite lives in a single file, and some free tiers
wipe the disk on redeploy. Fine for a demo; use their managed Postgres if you
need matches to persist permanently.
