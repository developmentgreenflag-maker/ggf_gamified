# app.py — GreenFlag QuickMatch backend (corrected for a two-player match game)
from flask import Flask, render_template, request, redirect, url_for, jsonify, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user, logout_user,
    login_required, current_user,
)
from werkzeug.security import generate_password_hash, check_password_hash
import json
import os
import secrets
import time
from datetime import datetime

from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError

app = Flask(__name__)

# ---- Config, read from the environment ----------------------------------
# In production SECRET_KEY must be set: it signs the session cookie, so a
# known key means anyone can forge a login. Locally we fall back to a random
# key, which just means sessions don't survive a restart on your laptop.
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY') or secrets.token_hex(32)

# SQLite locally, Postgres in production. Managed Postgres providers still hand
# out the legacy 'postgres://' scheme that SQLAlchemy 2.x refuses to parse.
database_url = os.environ.get('DATABASE_URL', 'sqlite:///database.db')
if database_url.startswith('postgres://'):
    database_url = database_url.replace('postgres://', 'postgresql://', 1)

app.config['SQLALCHEMY_DATABASE_URI'] = database_url
# Managed Postgres drops idle connections; pre-ping reconnects instead of
# handing the request a dead socket.
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {'pool_pre_ping': True}

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# ---- Toggle: require an account to play? --------------------------------
# The game's whole pitch is "grab a friend, no sign-up". Set this to False
# and matches still save (attributed to a guest) without forcing a login.
REQUIRE_LOGIN_TO_PLAY = True

# ============ DATABASE MODELS ============

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    games = db.relationship('Game', backref='player', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Game(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)  # nullable = guest play allowed

    # What this game actually is: a compatibility result between two people.
    p1 = db.Column(db.String(20))              # player 1 name
    p2 = db.Column(db.String(20))              # player 2 name
    mode = db.Column(db.String(10))            # per / life / hum / hab / mix
    score = db.Column(db.Integer, default=0)   # 0-100 alignment %, computed by the game
    aligned = db.Column(db.Integer, default=0) # how many of the statements matched
    total = db.Column(db.Integer, default=0)   # how many statements (usually 5)
    raw = db.Column(db.Text)                   # JSON: {items, a, b} so it can be recomputed later

    played_at = db.Column(db.DateTime, default=datetime.utcnow)


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# ============ SCORE LABELS (ported from the game's labelFor) ============

def label_for(score):
    if score >= 90: return 'Same wavelength 🧠'
    if score >= 75: return 'Strong GreenFlag ✅'
    if score >= 60: return 'Interesting chemistry ✨'
    if score >= 45: return 'Different, but interesting 🔀'
    return 'Opposites detected 👀'

MODE_NAMES = {
    'per': 'Personality', 'life': 'Lifestyle', 'hum': 'Humour',
    'hab': 'Habits', 'mix': 'Mixed',
}


# ============ ROUTES ============

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('game'))
    return redirect(url_for('login'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        email = (request.form.get('email') or '').strip()
        password = request.form.get('password') or ''

        if not username or not email or not password:
            return render_template('register.html', error='All fields are required')
        if User.query.filter_by(username=username).first():
            return render_template('register.html', error='Username taken')
        if User.query.filter_by(email=email).first():
            return render_template('register.html', error='Email already registered')

        user = User(username=username, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for('game'))
        return render_template('login.html', error='Invalid username or password')

    return render_template('login.html')


@app.route('/game')
def game():
    if REQUIRE_LOGIN_TO_PLAY and not current_user.is_authenticated:
        return redirect(url_for('login'))
    return render_template('game.html')


@app.route('/api/save-game', methods=['POST'])
def save_game():
    if REQUIRE_LOGIN_TO_PLAY and not current_user.is_authenticated:
        return jsonify({'success': False, 'error': 'login required'}), 401

    data = request.get_json(silent=True) or {}

    # Trust the game's own computed alignment score (0-100). We also keep the
    # raw answers so it can be recomputed server-side later if you ever want to.
    try:
        score = max(0, min(100, int(data.get('score', 0))))
    except (TypeError, ValueError):
        score = 0

    game = Game(
        user_id=current_user.id if current_user.is_authenticated else None,
        p1=(data.get('p1') or 'Person 1')[:20],
        p2=(data.get('p2') or 'Person 2')[:20],
        mode=(data.get('mode') or 'mix')[:10],
        score=score,
        aligned=int(data.get('aligned') or 0),
        total=int(data.get('total') or len(data.get('items') or [])),
        raw=json.dumps({
            'items': data.get('items', []),
            'a': data.get('a', []),
            'b': data.get('b', []),
        }),
    )
    db.session.add(game)
    db.session.commit()

    return jsonify({'success': True, 'score': score, 'game_id': game.id})


@app.route('/results/<int:game_id>')
def results(game_id):
    game = Game.query.get_or_404(game_id)
    # A saved-in game can only be viewed by its owner; guest games are public by id.
    if game.user_id is not None:
        if not current_user.is_authenticated or game.user_id != current_user.id:
            abort(403)
    return render_template(
        'results.html',
        game=game,
        label=label_for(game.score),
        mode_name=MODE_NAMES.get(game.mode, 'Mixed'),
    )


@app.route('/history')
@login_required
def history():
    games = (Game.query
             .filter_by(user_id=current_user.id)
             .order_by(Game.played_at.desc())
             .all())
    rows = [{
        'id': g.id, 'p1': g.p1, 'p2': g.p2, 'score': g.score,
        'label': label_for(g.score), 'mode_name': MODE_NAMES.get(g.mode, 'Mixed'),
        'aligned': g.aligned, 'total': g.total, 'played_at': g.played_at,
    } for g in games]
    return render_template('history.html', games=rows)


@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('login'))


def init_db(retries=3):
    """Create the tables, tolerating another worker creating them at the same time.

    This runs at import time, not inside the __main__ guard, because gunicorn
    imports this module rather than running it as a script — the guard below
    never fires in production.

    create_all() checks which tables exist and then creates the missing ones,
    which is a race when several workers boot together against an empty
    database: they all see nothing, they all issue CREATE TABLE, and the losers
    crash. Postgres reports that as a UniqueViolation on its internal type
    catalogue rather than a tidy "table already exists", so instead of matching
    on the message we just re-check whether the tables turned up and carry on if
    they did.
    """
    for attempt in range(retries):
        try:
            with app.app_context():
                db.create_all()
            return
        except (IntegrityError, OperationalError, ProgrammingError):
            with app.app_context():
                if inspect(db.engine).has_table('user'):
                    return  # another worker won the race; nothing left to do
            if attempt == retries - 1:
                raise
            time.sleep(0.5 * (attempt + 1))


init_db()


if __name__ == '__main__':
    app.run(debug=True, port=5000)
