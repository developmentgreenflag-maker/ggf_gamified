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

## Configuration

Both of these are read from the environment. Locally you can ignore them —
the defaults are a random `SECRET_KEY` and a local SQLite file.

| Variable | Local default | Production |
| --- | --- | --- |
| `SECRET_KEY` | random per restart | **must be set** — it signs the session cookie, so a known value lets anyone forge a login |
| `DATABASE_URL` | `sqlite:///database.db` | your Postgres URL |

A `DATABASE_URL` starting with `postgres://` is rewritten to `postgresql://`,
because managed providers still hand out the legacy scheme and SQLAlchemy 2.x
rejects it.

## Deploy free, with a database that does not reset

**Do not use Render's own free Postgres** — it is deleted after 30 days. Neon's
free tier persists indefinitely, so the database outlives the web service.

### 1. Neon — the database

1. Sign up at [neon.tech](https://neon.tech) (GitHub login works, no card).
2. Create a project; any region near you is fine.
3. Copy the **connection string** from the dashboard. It looks like
   `postgresql://user:pass@ep-xxx.aws.neon.tech/neondb?sslmode=require`.
   Keep `?sslmode=require` — Neon needs it.

### 2. GitHub — the code

```bash
git remote add origin https://github.com/<you>/greenflag-app.git
git push -u origin main
```

### 3. Render — the web service

1. Sign up at [render.com](https://render.com) and connect your GitHub.
2. **New → Web Service**, pick the repo. `render.yaml` fills in the build and
   start commands automatically.
3. Under **Environment**, add `DATABASE_URL` = the Neon string from step 1.
   `SECRET_KEY` is generated for you by `render.yaml`.
4. Deploy. The tables are created on first boot.

The free web service sleeps after ~15 minutes idle, so the first visit after a
quiet spell takes 30–60 seconds to wake. Nothing is lost when it sleeps: all
data lives in Neon, not on Render's disk.
