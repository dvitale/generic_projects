"""Local single-user training, with an optional, explicitly invoked DeepSeek tutor."""
import hashlib
import io
import json
import os
import re
import secrets
import sqlite3
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, contextmanager
from functools import lru_cache
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

import chess
import chess.pgn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, FiniteFloat

from .engine import ERROR_CP, OUTCOME_CAP_CP, ROOT, SHORT_MATE, critical, evaluator, flagged, load_analysis, missed_mate, rescore, severity
from .drills import CATALOG, materialize, decisions_played
from . import tutor, final_review
from . import prevention
from . import mistakes
from . import insights
from . import training_schedule, pgn_import, learning
from . import study, openings, visualization, lessons
from . import problems
from . import diagnosis
from . import clarity
from . import piece_moves
from . import position_analysis
from . import live_eval
from . import puzzle_history
from . import stubborn
from . import opening_lines
from . import conversion, daily, pressure, safety, serious
from .game_cache import per_game
from . import gaps
from . import candidates, notes
from . import auth
from .maia import maia as maia_server
from . import maia as maia_api
from . import opponents
from . import alternatives
from .rating import rating_plan, summarize_rating, RATING_LEVELS, RATING_METHOD

ENV_PATH = ROOT / ".env"
DB_PATH = Path(os.environ.get("CHESS_COACH_DATA", str(ROOT / "data"))) / "coach.sqlite3"
jobs = {}
jobs_lock = threading.Lock()
executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="analysis")
tutor_lock = threading.Lock()


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def database():
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with database() as con:
        con.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS games(
          id TEXT PRIMARY KEY, initial_fen TEXT NOT NULL, moves TEXT NOT NULL,
          player_color TEXT NOT NULL, elo INTEGER NOT NULL, title TEXT NOT NULL,
          created_at TEXT NOT NULL, analysis TEXT, analysis_version INTEGER, source TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS exercises(
          id TEXT PRIMARY KEY, game_id TEXT NOT NULL REFERENCES games(id), ply INTEGER NOT NULL,
          initial_fen TEXT NOT NULL, history TEXT NOT NULL, theme TEXT NOT NULL,
          best_move TEXT NOT NULL, loss INTEGER NOT NULL, due_at TEXT NOT NULL,
          streak INTEGER NOT NULL DEFAULT 0, hints INTEGER NOT NULL DEFAULT 0,
          UNIQUE(game_id, ply));
        CREATE TABLE IF NOT EXISTS attempts(
          id INTEGER PRIMARY KEY AUTOINCREMENT, exercise_id TEXT NOT NULL REFERENCES exercises(id),
          move TEXT NOT NULL, success INTEGER NOT NULL, assisted INTEGER NOT NULL,
          created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS drill_sessions(
          game_id TEXT PRIMARY KEY REFERENCES games(id), template_id TEXT NOT NULL,
          template_name TEXT NOT NULL, theme TEXT NOT NULL, goal TEXT NOT NULL,
          start_ply INTEGER NOT NULL, target INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS puzzle_sessions(
          id TEXT PRIMARY KEY, exercise_id TEXT NOT NULL REFERENCES exercises(id),
          created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
          guesses INTEGER NOT NULL DEFAULT 0, hints INTEGER NOT NULL DEFAULT 0,
          exposure TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tutor_reviews(
          cache_key TEXT PRIMARY KEY, game_id TEXT NOT NULL REFERENCES games(id),
          analysis_hash TEXT NOT NULL, created_at TEXT NOT NULL, response TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS game_ratings(
          game_id TEXT PRIMARY KEY REFERENCES games(id), version INTEGER NOT NULL,
          revision INTEGER NOT NULL, response TEXT NOT NULL);
        """)
        if 'revision' not in {r[1] for r in con.execute('PRAGMA table_info(games)')}:
            con.execute('ALTER TABLE games ADD COLUMN revision INTEGER NOT NULL DEFAULT 0')
        columns = {r[1] for r in con.execute('PRAGMA table_info(games)')}
        # engine/engine_version/move_selection are fixed when a bot game starts; move_choices has one entry per ply.
        for name, declaration in {'move_times': "TEXT NOT NULL DEFAULT '[]'", 'pgn_headers': "TEXT NOT NULL DEFAULT '{}'", 'termination': 'TEXT', 'assisted_plies': "TEXT NOT NULL DEFAULT '[]'",
                                  'engine': 'TEXT', 'engine_version': 'TEXT', 'move_selection': 'TEXT', 'move_choices': "TEXT NOT NULL DEFAULT '[]'",
                                  'resign_offer': 'INTEGER', 'resign_declined': 'INTEGER', 'blunder_seen': "TEXT NOT NULL DEFAULT '[]'"}.items():
            if name not in columns:
                con.execute(f'ALTER TABLE games ADD COLUMN {name} {declaration}')
        # A stable game number to name a game in conversation: creation order, never reused (games are not deleted).
        if 'number' not in columns:
            con.execute('ALTER TABLE games ADD COLUMN number INTEGER')
            con.execute('''UPDATE games SET number=(SELECT COUNT(*) FROM games g WHERE g.created_at<games.created_at
                           OR g.created_at=games.created_at AND g.rowid<=games.rowid)''')
        con.execute('CREATE UNIQUE INDEX IF NOT EXISTS games_number ON games(number)')
        con.execute('''CREATE TRIGGER IF NOT EXISTS games_assign_number AFTER INSERT ON games WHEN NEW.number IS NULL BEGIN
                       UPDATE games SET number=(SELECT COALESCE(MAX(number),0)+1 FROM games) WHERE rowid=NEW.rowid; END''')
        # The classified solution of a puzzle the player asked help for: what kind of move was missed.
        if 'solution' not in {r[1] for r in con.execute('PRAGMA table_info(puzzle_sessions)')}:
            con.execute('ALTER TABLE puzzle_sessions ADD COLUMN solution TEXT')
        if 'last_shown_at' not in {r[1] for r in con.execute('PRAGMA table_info(exercises)')}:
            con.execute('ALTER TABLE exercises ADD COLUMN last_shown_at TEXT')
        migrate_exercise_positions(con)
        if 'clarity' not in {r[1] for r in con.execute('PRAGMA table_info(exercises)')}:
            con.execute('ALTER TABLE exercises ADD COLUMN clarity TEXT')  # the verdict of backend/clarity.py, JSON
        if 'hard' not in {r[1] for r in con.execute('PRAGMA table_info(exercises)')}:
            con.execute('ALTER TABLE exercises ADD COLUMN hard INTEGER NOT NULL DEFAULT 0')  # out of reach, backend/reach.py
        columns = {r[1] for r in con.execute("PRAGMA table_info(attempts)")}
        for name, declaration in {"session_id": "TEXT", "is_first": "INTEGER NOT NULL DEFAULT 0", "exposure": "TEXT NOT NULL DEFAULT 'legacy'"}.items():
            if name not in columns:
                con.execute(f"ALTER TABLE attempts ADD COLUMN {name} {declaration}")
        puzzle_history.migrate(con)
        prevention.init_schema(con)
        opening_lines.init_schema(con)
        mistakes.init_schema(con)
        training_schedule.init_schema(con)
        learning.init_schema(con)
        final_review.init_schema(con)
        study.init_schema(con)
        problems.init_schema(con)
        gaps.init_schema(con)
        diagnosis.init_schema(con)
        alternatives.init_schema(con)
        visualization.init_schema(con)
        safety.init_schema(con)
        pressure.init_schema(con)
        serious.init_schema(con)
        lessons.init_schema(con)
        lessons.init_walk_schema(con)
        candidates.init_schema(con)
        notes.init_schema(con)
        for row in con.execute('SELECT * FROM games WHERE analysis IS NOT NULL').fetchall():
            if row['analysis_version'] == len(json.loads(row['moves'])):
                # Startup stays fast: Maia judges unassessed positions afterwards, on the analysis worker.
                prevention.seed_game(con, row, json.loads(row['analysis']), now(), reach=False)
        retire_obsolete_exercises(con)


def warm_lists():
    """Read every game once after a restart, so that the first page opened does not wait for it."""
    for read in (conversions, profile, drill_catalog, games):
        read()
    with database() as con:
        for color in 'wb':
            opening_lines.met(con, color)


@asynccontextmanager
async def lifespan(app):
    global executor
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="analysis")
    init_db()
    if os.environ.get('CHESS_COACH_DISABLE_PREPARE') != '1':
        executor.submit(warm_lists)
    executor.submit(prevention.backfill_reach, database, load_analysis)
    executor.submit(judge_puzzle_clarity)
    evaluator.start()
    stop = threading.Event()
    if os.environ.get('CHESS_COACH_DISABLE_PREPARE') != '1':
        threading.Thread(target=prevention.prepare_pending, args=(database, reconstruct, stop), daemon=True,
                         name='prevention-prepare').start()
    try:
        yield
    finally:
        stop.set()
        executor.shutdown(wait=True)
        evaluator.close()


app = FastAPI(title="SparringMate locale", lifespan=lifespan)
# Sources whose games are still played move by move in the app.
PLAYABLE = {"maia", "drill", "stockfish"}
ENGINE_NODES = 400000


@app.middleware("http")
async def local_headers(request, call_next):
    # Any API use (but the health probe) postpones the background preparation of Blunder prevention.
    if request.url.path.startswith('/api/') and request.url.path != '/api/health':
        prevention.touch()
    # Reject cross-site writes: only loopback pages or the host serving the app (behind a reverse proxy)
    # may post. The session cookie is also SameSite=Strict.
    origin = request.headers.get("origin")
    if request.method not in {"GET", "HEAD", "OPTIONS"} and origin:
        from urllib.parse import urlsplit
        parsed = urlsplit(origin)
        if parsed.hostname not in {"localhost", "127.0.0.1", "::1"} and parsed.netloc != request.headers.get("host"):
            from starlette.responses import JSONResponse
            return JSONResponse({"detail": "Origine non consentita"}, status_code=403)
    response = await call_next(request)
    # No Cross-Origin-Embedder-Policy any more: it served the browser's threaded Maia, which now runs on the server.
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["X-Content-Type-Options"] = "nosniff"
    # Built assets carry a content hash in their name and never change; the page that names them must be
    # revalidated, or a browser keeps an old index.html pointing to the previous build after a deploy.
    if request.url.path.startswith("/assets/") and response.status_code == 200:
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif response.headers.get("content-type", "").startswith("text/html"):
        response.headers["Cache-Control"] = "no-cache"
    return response


class NewGame(BaseModel):
    color: Literal["w", "b"] = "w"
    elo: int = Field(default=1500, ge=600, le=2600)
    fen: str = Field(default=chess.STARTING_FEN, max_length=120)
    title: str | None = Field(default=None, max_length=160)
    # A refutation game starts after the player's rejected training move and is answered by Stockfish.
    opponent: Literal["maia", "stockfish"] = "maia"
    moves: list[str] = Field(default_factory=list, max_length=1)
    # The human-like model answering a "maia" game; the browser declares the Maia model it loads.
    engine: Literal["maia", "experimental"] = "maia"
    engine_version: str | None = Field(default=None, max_length=80)
    # How the browser picks Maia's move from its distribution; ignored for the experimental engine.
    move_selection: str = opponents.SELECTION
    # No help while it lasts, and a result that counts for the proposed level.
    serious: bool = False


class MoveInput(BaseModel):
    move: str = Field(pattern=r"^[a-h][1-8][a-h][1-8][qrbn]?$")
    version: int = Field(ge=0, le=1000)
    actor: Literal["human", "maia"]
    revision: int = Field(default=0, ge=0)
    elapsed_seconds: FiniteFloat | None = Field(default=None, ge=0, le=604800)


class LevelInput(BaseModel):
    elo: int = Field(ge=600, le=2600)
    revision: int = Field(ge=0)


class UndoInput(BaseModel):
    version: int = Field(ge=0, le=600)
    revision: int = Field(ge=0)


class BotMoveInput(UndoInput):
    # The opponent's thinking time as the page showed it, so its clock matches the one seen during the game.
    elapsed_seconds: FiniteFloat | None = Field(default=None, ge=0, le=604800)


class RatingInput(UndoInput):
    method: Literal['maia3-drill-match-v2']
    log_scores: list[FiniteFloat] = Field(min_length=21, max_length=21)


class JudgmentInput(BaseModel):
    assessment: Literal['much_worse','worse','equal','better','much_better']
    confidence: Literal['uncertain','moderate','confident']
    threat: str = Field(default='', max_length=1000)
    fearedLost: bool = False
    familiar: bool = False


class ImportInput(BaseModel):
    pgn: str = Field(min_length=1, max_length=100000)
    color: Literal["w", "b"] = "w"


class AttemptInput(BaseModel):
    move: str = Field(pattern=r"^[a-h][1-8][a-h][1-8][qrbn]?$")
    session_id: str = Field(min_length=1, max_length=50)
    version: int = Field(ge=0)


class SessionInput(BaseModel):
    session_id: str = Field(min_length=1, max_length=50)


class PracticeInput(SessionInput):
    move: str = Field(pattern=r"^[a-h][1-8][a-h][1-8][qrbn]?$")


class DrillInput(BaseModel):
    color: Literal["w", "b"] = "w"
    elo: int = Field(default=1500, ge=600, le=2600)
    # Your decisions after the preset line, as on Maia Chess: 3-20, or 0 for no limit (the drill ends when you choose).
    target: int = Field(default=10, ge=0, le=20)


class TutorInput(BaseModel):
    version: int = Field(ge=0, le=600)
    reflection: str = Field(default='', max_length=2000)


def reconstruct(initial_fen, moves):
    try:
        board = chess.Board(initial_fen)
        if not board.is_valid():
            raise ValueError("Posizione non valida")
        for move in moves:
            board.push_uci(move)
        return board
    except ValueError as exc:
        raise HTTPException(422, "Posizione o sequenza di mosse non valida") from exc


def find_game(con, game_id):
    row = con.execute("SELECT * FROM games WHERE id=?", (game_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Partita non trovata")
    return row


def game_result(row, board, stored_headers=None):
    """PGN result: board outcome, then resignation, then the imported header."""
    if row['termination'] == 'resign':
        return '0-1' if row['player_color'] == 'w' else '1-0'
    if row['termination'] == ENGINE_RESIGN:
        return '1-0' if row['player_color'] == 'w' else '0-1'
    outcome = board.outcome(claim_draw=True)
    if outcome:
        return outcome.result()
    headers = json.loads(row['pgn_headers']) if stored_headers is None else stored_headers
    return headers.get('Result', '*')


def played_result(row):
    return _played_result(row['initial_fen'], row['moves'], row['termination'], row['player_color'], row['pgn_headers'])


@lru_cache(maxsize=2048)  # Replaying every game takes longer than all the rest of the lists that need the result.
def _played_result(initial_fen, moves, termination, player_color, pgn_headers):
    row = {'termination': termination, 'player_color': player_color, 'pgn_headers': pgn_headers}
    return game_result(row, reconstruct(initial_fen, json.loads(moves)))


def game_pgn(row, include_times=True):
    moves = json.loads(row["moves"])
    board = reconstruct(row["initial_fen"], moves)
    pgn = chess.pgn.Game.from_board(board)
    stored_headers = json.loads(row['pgn_headers'])
    pgn.headers.update(stored_headers)
    if not stored_headers:
        pgn.headers['Event'] = row['title']
        pgn.headers['Site'] = 'SparringMate locale'
        pgn.headers['Date'] = row['created_at'][:10].replace('-', '.')
        bot = f"{opponents.label(row)} {row['elo']}"
        pgn.headers['White'] = 'Tu' if row['player_color'] == 'w' else bot
        pgn.headers['Black'] = bot if row['player_color'] == 'w' else 'Tu'
        pgn.headers['TimeControl'] = '-'  # Free play, without a countdown clock.
    opening = openings.classify(row['initial_fen'], moves)
    if opening and 'ECO' not in stored_headers and 'Opening' not in stored_headers:
        pgn.headers['ECO'], pgn.headers['Opening'] = opening['eco'], opening['name']
    pgn.headers['GameId'] = row['id']
    if row['engine']:
        # Which model answered, at which requested level and how its moves were chosen.
        pgn.headers['OpponentEngine'] = row['engine']
        if row['engine_version']:
            pgn.headers['OpponentEngineVersion'] = row['engine_version']
        pgn.headers['OpponentElo'] = str(row['elo'])
        pgn.headers['MoveSelection'] = row['move_selection'] or opponents.SELECTION
    pgn.headers['Result'] = game_result(row, board, stored_headers)
    if row['termination'] in ('resign', ENGINE_RESIGN):
        pgn.headers['Termination'] = 'normal'
        # The side that gave up: the player, or the bot on the other side.
        pgn.headers['Resignation'] = 'White' if (row['player_color'] == 'w') == (row['termination'] == 'resign') else 'Black'
    if include_times:
        for node, timing in zip(pgn.mainline(), json.loads(row['move_times'])):
            if timing:
                if timing.get('emt') is not None:
                    node.set_emt(timing['emt'])
                if timing.get('clk') is not None:
                    node.set_clock(timing['clk'])
    return pgn


def game_view(row):
    moves = json.loads(row['moves'])
    board = reconstruct(row['initial_fen'], moves)
    pgn = game_pgn(row)
    outcome = board.outcome(claim_draw=True)
    with jobs_lock:
        analysis_job = next((key for key, job in reversed(list(jobs.items()))
                             if job['gameId'] == row['id'] and job.get('version') == len(moves)
                             and job.get('revision') == row['revision']
                             and (job['status'] == 'running' or row['analysis_version'] != len(moves))), None)
    with database() as con:
        session = con.execute("SELECT * FROM drill_sessions WHERE game_id=?", (row["id"],)).fetchone()
        rating = con.execute('SELECT response FROM game_ratings WHERE game_id=? AND version=? AND revision=?',
                             (row['id'], len(moves), row['revision'])).fetchone()
    drill = None
    if session:
        count = decisions_played(row["initial_fen"], moves, session["start_ply"], row["player_color"])
        drill = {"name": session["template_name"], "goal": session["goal"], "theme": session["theme"],
                 "target": session["target"], "decisions": count, "startPly": session["start_ply"], "templateId": session["template_id"],
                 "complete": drill_done(session, count) or outcome is not None or bool(row['termination'])}
        if conversion.is_conversion(session):
            drill["conversion"] = conversion.outcome(row, session, pgn.headers['Result'])
        if session["template_id"].startswith("line:"):
            drill |= opening_lines.ideas(session["template_id"].removeprefix("line:"))
    return {"id": row["id"], "number": row["number"], "fen": board.fen(), "initialFen": row["initial_fen"],
            "moves": moves, "version": len(moves), "revision": row['revision'], "playerColor": row["player_color"],
            "serious": bool(row['serious']), "canUndo": not row['serious'] and not row['termination'] and row['source'] in PLAYABLE and undo_ply(row, session) is not None,
            "termination": row['termination'], "resignOffer": resign_pending(row, moves),
            "rating": json.loads(rating['response']) if rating else None, "analysisJobId": analysis_job,
            "elo": row["elo"], "title": row["title"], "pgn": str(pgn), "opening": openings.classify(row['initial_fen'], moves),
            "timedMoves": sum(bool(t) for t in json.loads(row['move_times'])),
            "assistedPlies": json.loads(row['assisted_plies']),
            "moveTimes": [t.get('emt') if t else None for t in json.loads(row['move_times'])],
            "turn": "w" if board.turn else "b", "legalMoves": [m.uci() for m in board.legal_moves],
            "result": pgn.headers['Result'] if pgn.headers['Result'] != '*' else None, "source": row["source"], "drill": drill,
            "engine": row['engine'], "engineLabel": opponents.label(row) if row['source'] == 'maia' else None,
            "engineVersion": row['engine_version'], "moveSelection": row['move_selection'],
            "analysis": insights.enrich(load_analysis(row["analysis"])) if row["analysis"] and row["analysis_version"] == len(moves) else None}


@app.get("/api/health")
def health():
    return {"status": "ok", "stockfish": evaluator.name, "storage": "SQLite locale",
            "maia": "maia3_simplified.onnx · server", "maiaServer": "disponibile" if maia_server.available() else "assente"}


@app.post("/api/games")
def new_game(body: NewGame):
    board = reconstruct(body.fen, [])
    if board.is_game_over(claim_draw=True):
        raise HTTPException(422, 'La posizione è già conclusa: scegline una precedente')
    if body.moves and body.opponent != 'stockfish':
        raise HTTPException(422, 'Le mosse iniziali sono previste solo per la confutazione con Stockfish')
    for uci in body.moves:
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            move = None
        if move not in board.legal_moves:
            raise HTTPException(422, 'Mossa non legale')
        board.push(move)
    if board.is_game_over(claim_draw=True):
        raise HTTPException(422, 'La mossa conclude già la partita: non c’è nulla da confutare')
    if body.serious and (body.opponent != 'maia' or body.engine != opponents.MAIA or body.fen != chess.STARTING_FEN):
        raise HTTPException(422, 'La partita seria si gioca contro Maia dalla posizione iniziale')
    engine = version = selection = None
    if body.opponent == 'maia':
        engine, version, selection = body.engine, body.engine_version, opponents.SELECTION
        if engine == opponents.MAIA:
            if body.move_selection not in opponents.MAIA_SELECTIONS:
                raise HTTPException(422, 'Modalità di scelta delle mosse non prevista')
            # Maia runs on the server: the server, not the page, names the model that will answer.
            version, selection = maia_api.MODEL_VERSION, serious.SELECTION if body.serious else body.move_selection
        if engine == opponents.EXPERIMENTAL:
            state = opponents.status(ENV_PATH)
            if not state['enabled']:
                raise HTTPException(409, 'Il motore sperimentale è disattivato nella configurazione')
            if not state['available']:
                raise HTTPException(503, state['error'])
            low, high = state['ratingBounds']
            if not low <= body.elo <= high:
                raise HTTPException(422, f'Il motore sperimentale accetta livelli fra {low} e {high}')
            # Fixed for the whole game: a later checkpoint never answers this game silently.
            version = state['version']
    default_title = 'Contro Stockfish' if body.opponent == 'stockfish' else f"Partita seria con Maia {body.elo}" if body.serious else f"Allenamento con {opponents.ENGINES[body.engine]} {body.elo}"
    game_id = str(uuid.uuid4())
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        # Leaving a lost game for a new one would hide the defeat from the results.
        if body.serious and (current := serious.open_game(con)):
            raise HTTPException(409, f"Hai già una partita seria in corso (#{current['number']}): finiscila o abbandonala prima di iniziarne un’altra")
        con.execute("INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source,engine,engine_version,move_selection,serious) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (game_id, body.fen, json.dumps(body.moves), body.color, body.elo, body.title or default_title, now(), None, None, body.opponent,
                     engine, version, selection, int(body.serious)))
        return game_view(find_game(con, game_id))


@app.get('/api/opponents')
def opponent_engines():
    return {'maia': {'enabled': True, 'available': True}, 'experimental': opponents.status(ENV_PATH)}


def opening_label(initial_fen, moves):
    opening = openings.classify(initial_fen, moves)
    return {key: opening[key] for key in ('eco', 'name', 'bookPlies')} if opening else None


@app.get("/api/games")
def games():
    with database() as con:
        rows = con.execute("""SELECT g.*, COALESCE(d.start_ply,0) AS start_ply FROM games g
                              LEFT JOIN drill_sessions d ON d.game_id=g.id ORDER BY g.created_at DESC LIMIT 50""").fetchall()
    result = []
    for r in rows:
        moves = json.loads(r["moves"])
        board = reconstruct(r["initial_fen"], moves)
        outcome = game_result(r, board)
        analyzed = bool(r["analysis"]) and r["analysis_version"] == len(moves)
        result.append({"id": r["id"], "number": r["number"], "title": r["title"], "createdAt": r["created_at"],
                       "plies": len(moves), "source": r["source"], "playerColor": r["player_color"], "elo": r["elo"],
                       "engine": r["engine"], "engineLabel": opponents.label(r) if r["source"] == 'maia' else None, "engineVersion": r["engine_version"],
                       "result": None if outcome == '*' else outcome, "fen": board.fen(), "opening": opening_label(r["initial_fen"], moves),
                       "quality": per_game(('quality', r["start_ply"]), r, lambda r: learning.quality(learning.decisions(r, r["start_ply"]))) if analyzed else None})
    return result


@app.get('/api/games/pgn')
def export_games_pgn(ids: str = '', include_times: bool = True):
    """Several archived games in one PGN file, in the order requested (latest 50 when empty)."""
    wanted = [i for i in ids.split(',') if i][:50]
    with database() as con:
        rows = [find_game(con, i) for i in wanted] if wanted else \
            con.execute("SELECT * FROM games ORDER BY created_at DESC LIMIT 50").fetchall()
        text = '\n\n'.join(str(game_pgn(row, include_times)) for row in rows)
    return Response(text + '\n', media_type='application/x-chess-pgn',
                    headers={'Content-Disposition': f'attachment; filename="sparringmate-{len(rows)}-partite.pgn"'})


@app.get("/api/games/{game_id}")
def get_game(game_id: str):
    with database() as con:
        return game_view(find_game(con, game_id))


@app.post("/api/games/{game_id}/moves")
def make_move(game_id: str, body: MoveInput):
    if body.actor == 'maia':
        # Stockfish runs outside the transaction; the resignation is recorded only on the same position.
        with database() as con:
            row = find_game(con, game_id)
        moves = json.loads(row['moves'])
        if row['engine'] != opponents.EXPERIMENTAL and len(moves) == body.version and row['revision'] == body.revision \
                and (resign_pending(row, moves) or bot_resigns(row, moves) and offer_resignation(game_id, body.version, body.revision)):
            return get_game(game_id)
    with database() as con:
        con.execute("BEGIN IMMEDIATE")
        row = find_game(con, game_id)
        if row["source"] not in PLAYABLE:
            raise HTTPException(409, "La partita importata è disponibile in revisione")
        if row["source"] == "stockfish" and body.actor != "human":
            raise HTTPException(409, "Le risposte di Stockfish sono calcolate dal server")
        if row["engine"] == opponents.EXPERIMENTAL and body.actor != "human":
            raise HTTPException(409, "Le risposte del motore sperimentale sono calcolate dal server")
        moves = json.loads(row["moves"])
        if len(moves) != body.version or row['revision'] != body.revision:
            raise HTTPException(409, "La posizione è cambiata: ricarica la partita")
        board = reconstruct(row["initial_fen"], moves)
        session = con.execute("SELECT * FROM drill_sessions WHERE game_id=?", (game_id,)).fetchone()
        if session and drill_done(session, decisions_played(row["initial_fen"], moves, session["start_ply"], row["player_color"])):
            raise HTTPException(409, "Drill completato: apri la revisione")
        if row['termination'] or board.is_game_over(claim_draw=True) or len(moves) >= 600:
            raise HTTPException(409, "Partita conclusa")
        player_turn = board.turn == (row["player_color"] == "w")
        if player_turn != (body.actor == "human"):
            raise HTTPException(409, "Attendi il tuo turno")
        move = chess.Move.from_uci(body.move)
        if move not in board.legal_moves:
            raise HTTPException(422, "Mossa non legale")
        moves.append(body.move)
        times = json.loads(row['move_times'])
        times = (times + [None] * body.version)[:body.version]
        times.append({'emt': round(body.elapsed_seconds, 3)} if body.elapsed_seconds is not None else None)
        choice = {'engine': row['engine'] or opponents.MAIA, 'version': row['engine_version'], 'selection': row['move_selection'] or opponents.SELECTION} if body.actor == 'maia' else None
        con.execute("UPDATE games SET moves=?,move_times=?,move_choices=? WHERE id=?", (json.dumps(moves), json.dumps(times), json.dumps(aligned(row['move_choices'], body.version) + [choice]), game_id))
        snapshot = dict(find_game(con, game_id))
    # Commit the final move before the worker reads it; analysis survives closing the browser.
    board.push(move)
    if board.is_game_over(claim_draw=True) and snapshot['source'] != 'stockfish':
        queue_analysis(snapshot, automatic=True)
    elif session and drill_done(session, decisions_played(snapshot["initial_fen"], moves, session["start_ply"], snapshot["player_color"])):
        # As on Maia Chess, the drill review is ready when the target is reached: Stockfish starts at once.
        queue_analysis(snapshot, automatic=True)
    return get_game(game_id)


@app.post('/api/games/{game_id}/engine-move')
def engine_move(game_id: str, body: UndoInput):
    """Stockfish's reply in a refutation game: full strength, so a weak training move is punished."""
    def opponent_position(con):
        row = find_game(con, game_id)
        if row['source'] != 'stockfish' or row['termination']:
            raise HTTPException(409, 'Stockfish risponde solo nelle partite di confutazione in corso')
        moves = json.loads(row['moves'])
        if len(moves) != body.version or row['revision'] != body.revision:
            raise HTTPException(409, 'La posizione è cambiata: ricarica la partita')
        board = reconstruct(row['initial_fen'], moves)
        if board.is_game_over(claim_draw=True) or len(moves) >= 600:
            raise HTTPException(409, 'Partita conclusa')
        if board.turn == (row['player_color'] == 'w'):
            raise HTTPException(409, 'Tocca a te')
        return moves, board
    with database() as con:
        _, board = opponent_position(con)
    # Search outside the transaction; the position is checked again before committing the reply.
    reply = evaluator.evaluate(board, nodes=ENGINE_NODES)['pv'][:1]
    if not reply:
        raise HTTPException(503, 'Stockfish non ha restituito una mossa: riprova')
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        moves, board = opponent_position(con)
        row = find_game(con, game_id)
        times = json.loads(row['move_times'])
        times = (times + [None] * len(moves))[:len(moves)] + [None]
        con.execute('UPDATE games SET moves=?,move_times=?,move_choices=? WHERE id=?',
                    (json.dumps(moves + reply), json.dumps(times), json.dumps(aligned(row['move_choices'], len(moves)) + [None]), game_id))
    return get_game(game_id)


# The bot offers to resign a clearly lost game, as a human would: Stockfish gives it the level's threshold or worse
# (or a mate against) at the level's number of consecutive turns of its own, past the level's minimum ply. Weak
# players play on much longer than strong ones, so the rule runs from RESIGN_*_WEAK at RESIGN_WEAK_ELO and below to
# RESIGN_* at RESIGN_STRONG_ELO and above. The game ends only if the player accepts; a declined offer is not
# repeated for RESIGN_RETRY_PLIES.
ENGINE_RESIGN = 'engine_resign'
RESIGN_CP, RESIGN_CP_WEAK = -700, -1500
RESIGN_TURNS, RESIGN_TURNS_WEAK = 3, 5
RESIGN_MIN_PLY, RESIGN_MIN_PLY_WEAK = 20, 40
RESIGN_STRONG_ELO, RESIGN_WEAK_ELO = 2000, 600
RESIGN_RETRY_PLIES = 20
RESIGN_NODES = 30000


def resign_rule(elo):
    """Threshold, consecutive lost turns and minimum ply for a bot of this level to offer resignation."""
    t = min(1, max(0, (elo - RESIGN_WEAK_ELO) / (RESIGN_STRONG_ELO - RESIGN_WEAK_ELO)))
    mix = lambda weak, strong: round(weak + (strong - weak) * t)
    return mix(RESIGN_CP_WEAK, RESIGN_CP), mix(RESIGN_TURNS_WEAK, RESIGN_TURNS), mix(RESIGN_MIN_PLY_WEAK, RESIGN_MIN_PLY)


def resign_pending(row, moves):
    """Whether the bot's offer to resign waits for an answer in this very position (an undo cancels it)."""
    return not row['termination'] and row['resign_offer'] == len(moves)


def bot_resigns(row, moves, sources=('maia',)):
    """Whether the bot, about to move after `moves`, should offer to resign instead (Maia and experimental games)."""
    threshold, turns, min_ply = resign_rule(row['elo'])
    # A serious game is won on the board: converting the advantage is part of it.
    if row['serious'] or row['source'] not in sources or row['termination'] or len(moves) < min_ply:
        return False
    declined = row['resign_declined']
    if declined is not None and declined <= len(moves) < declined + RESIGN_RETRY_PLIES:
        return False
    for back in range(turns):
        if len(moves) - 2 * back < 0:
            return False
        board = reconstruct(row['initial_fen'], moves[:len(moves) - 2 * back])
        if board.turn == (row['player_color'] == 'w') or board.is_game_over(claim_draw=True):
            return False
        e = evaluator.evaluate(board, nodes=RESIGN_NODES)
        # Checked from the latest position back: a single position that is not lost keeps the game going.
        if not (e['mate'] is not None and e['mate'] < 0 or e['mate'] is None and e['cp'] <= threshold):
            return False
    return True


def offer_resignation(game_id, version, revision):
    """Record the bot's offer to resign if the position is unchanged; returns whether it was recorded."""
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        row = find_game(con, game_id)
        if row['termination'] or len(json.loads(row['moves'])) != version or row['revision'] != revision:
            return False
        con.execute('UPDATE games SET resign_offer=? WHERE id=?', (version, game_id))
    return True


class ResignAnswer(BaseModel):
    version: int
    revision: int
    accept: bool


@app.post('/api/games/{game_id}/resign-offer')
def answer_resign_offer(game_id: str, body: ResignAnswer):
    """Accept the bot's resignation (the player wins) or decline it (the bot plays on)."""
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        row = find_game(con, game_id)
        moves = json.loads(row['moves'])
        if len(moves) != body.version or row['revision'] != body.revision or not resign_pending(row, moves):
            raise HTTPException(409, 'La proposta di abbandono non è più valida: ricarica la partita')
        if body.accept:
            con.execute('UPDATE games SET termination=?,resign_offer=NULL,revision=revision+1 WHERE id=?', (ENGINE_RESIGN, game_id))
        else:
            con.execute('UPDATE games SET resign_offer=NULL,resign_declined=? WHERE id=?', (len(moves), game_id))
        snapshot = dict(find_game(con, game_id))
    if body.accept:
        queue_analysis(snapshot, automatic=True)
    return get_game(game_id)


def aligned(choices, plies):
    """Per-ply entries padded or cut to the moves already played."""
    return (json.loads(choices) + [None] * plies)[:plies]


@app.post('/api/games/{game_id}/policy-move')
def policy_move(game_id: str, body: UndoInput):
    """The experimental opponent's reply: drawn on the server from the whole distribution, with a recorded seed."""
    def opponent_position(con):
        row = find_game(con, game_id)
        if row['source'] != 'maia' or row['engine'] != opponents.EXPERIMENTAL or row['termination']:
            raise HTTPException(409, 'Il motore sperimentale risponde solo nelle sue partite in corso')
        moves = json.loads(row['moves'])
        if len(moves) != body.version or row['revision'] != body.revision:
            raise HTTPException(409, 'La posizione è cambiata: ricarica la partita')
        board = reconstruct(row['initial_fen'], moves)
        if board.is_game_over(claim_draw=True) or len(moves) >= 600:
            raise HTTPException(409, 'Partita conclusa')
        if board.turn == (row['player_color'] == 'w'):
            raise HTTPException(409, 'Tocca a te')
        return row, moves, board
    with database() as con:
        row, moves, board = opponent_position(con)
    if resign_pending(row, moves) or bot_resigns(row, moves) and offer_resignation(game_id, body.version, body.revision):
        return get_game(game_id)
    # The service is called outside the transaction; the position is checked again before committing.
    try:
        distribution = opponents.predict(ENV_PATH, board, row['elo'], row['engine_version'],
                                         {'gameId': game_id, 'ply': len(moves), 'playerColor': row['player_color']})
    except opponents.PolicyError as error:
        raise HTTPException(503, str(error)) from error
    seed = secrets.randbits(63)
    move, probability = opponents.sample(distribution, seed)
    choice = {'engine': opponents.EXPERIMENTAL, 'version': row['engine_version'], 'selection': opponents.SELECTION,
              'seed': seed, 'probability': round(probability, 6)}
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        row, moves, board = opponent_position(con)
        times = (json.loads(row['move_times']) + [None] * len(moves))[:len(moves)] + [None]
        con.execute('UPDATE games SET moves=?,move_times=?,move_choices=? WHERE id=?',
                    (json.dumps(moves + [move]), json.dumps(times), json.dumps(aligned(row['move_choices'], len(moves)) + [choice]), game_id))
        snapshot = dict(find_game(con, game_id))
    board.push(chess.Move.from_uci(move))
    if board.is_game_over(claim_draw=True):
        queue_analysis(snapshot, automatic=True)
    return get_game(game_id)


@app.post('/api/games/{game_id}/maia-move')
def maia_move(game_id: str, body: BotMoveInput):
    """Maia's reply in Play and in Drills: predicted and drawn on the server with the game's selection and a recorded seed."""
    def opponent_position(con):
        row = find_game(con, game_id)
        maia_game = row['source'] == 'maia' and (row['engine'] or opponents.MAIA) == opponents.MAIA
        if not (maia_game or row['source'] == 'drill') or row['termination']:
            raise HTTPException(409, 'Maia risponde solo nelle sue partite e nei Drill in corso')
        moves = json.loads(row['moves'])
        if len(moves) != body.version or row['revision'] != body.revision:
            raise HTTPException(409, 'La posizione è cambiata: ricarica la partita')
        board = reconstruct(row['initial_fen'], moves)
        session = con.execute('SELECT * FROM drill_sessions WHERE game_id=?', (game_id,)).fetchone()
        if session and drill_done(session, decisions_played(row['initial_fen'], moves, session['start_ply'], row['player_color'])):
            raise HTTPException(409, 'Drill completato: apri la revisione')
        if board.is_game_over(claim_draw=True) or len(moves) >= 600:
            raise HTTPException(409, 'Partita conclusa')
        if board.turn == (row['player_color'] == 'w'):
            raise HTTPException(409, 'Tocca a te')
        return row, moves, board
    with database() as con:
        row, moves, board = opponent_position(con)
        converting = conversion.is_conversion(con.execute('SELECT * FROM drill_sessions WHERE game_id=?', (game_id,)).fetchone())
    # «Converti il vantaggio» ends as won where Maia would resign: no offer to answer, no need to play on to mate.
    if converting and bot_resigns(row, moves, ('drill',)):
        with database() as con:
            con.execute('BEGIN IMMEDIATE')
            opponent_position(con)
            con.execute('UPDATE games SET termination=? WHERE id=?', (ENGINE_RESIGN, game_id))
            snapshot = dict(find_game(con, game_id))
        queue_analysis(snapshot, automatic=True)
        return get_game(game_id)
    if resign_pending(row, moves) or bot_resigns(row, moves) and offer_resignation(game_id, body.version, body.revision):
        return get_game(game_id)
    if not maia_server.available():
        raise HTTPException(503, 'Maia sul server non è disponibile.')
    # Prediction and draw run outside the transaction; the position is checked again before committing.
    prediction = maia_server.predict_cached([(board.fen(), row['elo'], row['elo'])])[0]
    selection = row['move_selection'] or opponents.SELECTION
    seed = secrets.randbits(63)
    move, probability = maia_api.choose(prediction['moves'], selection, board.fullmove_number, seed)
    choice = {'engine': opponents.MAIA, 'version': row['engine_version'] or maia_api.MODEL_VERSION, 'selection': selection,
              'seed': seed, 'probability': round(probability, 6)}
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        row, moves, board = opponent_position(con)
        times = (json.loads(row['move_times']) + [None] * len(moves))[:len(moves)]
        times.append({'emt': round(body.elapsed_seconds, 3)} if body.elapsed_seconds is not None else None)
        con.execute('UPDATE games SET moves=?,move_times=?,move_choices=? WHERE id=?',
                    (json.dumps(moves + [move]), json.dumps(times), json.dumps(aligned(row['move_choices'], len(moves)) + [choice]), game_id))
        snapshot = dict(find_game(con, game_id))
    board.push(chess.Move.from_uci(move))
    if board.is_game_over(claim_draw=True):
        queue_analysis(snapshot, automatic=True)
    return get_game(game_id)


@app.post('/api/games/{game_id}/resign')
def resign_game(game_id: str, body: UndoInput):
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        row = find_game(con, game_id)
        moves = json.loads(row['moves'])
        board = reconstruct(row['initial_fen'], moves)
        if row['source'] not in {'maia', 'stockfish'} or row['termination'] or board.is_game_over(claim_draw=True):
            raise HTTPException(409, 'Questa partita non può essere abbandonata: è già conclusa o disponibile solo in revisione')
        # A Maia reply may have committed while the player confirmed resignation.
        bot_reply = len(moves) == body.version + 1 and reconstruct(row['initial_fen'], moves[:body.version]).turn != (row['player_color'] == 'w')
        if row['revision'] != body.revision or not (len(moves) == body.version or bot_reply):
            raise HTTPException(409, 'La partita è cambiata: ricaricala prima di abbandonare')
        con.execute("UPDATE games SET termination='resign',revision=revision+1 WHERE id=?", (game_id,))
        snapshot = dict(find_game(con, game_id))
    if moves and snapshot['source'] != 'stockfish':
        queue_analysis(snapshot, automatic=True)
    return get_game(game_id)


@app.post('/api/games/{game_id}/level')
def change_level(game_id: str, body: LevelInput):
    """Change the bot's level mid-game; the whole game then counts as played at the new level."""
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        row = find_game(con, game_id)
        if row['source'] != 'maia' or row['termination'] or reconstruct(row['initial_fen'], json.loads(row['moves'])).is_game_over(claim_draw=True):
            raise HTTPException(409, 'Il livello si cambia solo durante una partita in corso contro Maia o lo Sperimentale')
        if row['revision'] != body.revision:
            raise HTTPException(409, 'La partita è cambiata: ricaricala prima di cambiare livello')
        if row['serious']:
            raise HTTPException(409, 'In una partita seria il livello resta quello iniziale')
        if row['engine'] == opponents.EXPERIMENTAL:
            low, high = opponents.status(ENV_PATH).get('ratingBounds') or (600, 2600)
            if not low <= body.elo <= high:
                raise HTTPException(422, f'Il motore sperimentale accetta livelli fra {low} e {high}')
        title = row['title']
        if title == f"Allenamento con {opponents.ENGINES[row['engine'] or opponents.MAIA]} {row['elo']}":
            title = f"Allenamento con {opponents.ENGINES[row['engine'] or opponents.MAIA]} {body.elo}"
        # The revision stays: no move changes, so a bot reply already on its way is still valid.
        con.execute('UPDATE games SET elo=?,title=? WHERE id=?', (body.elo, title, game_id))
    return get_game(game_id)


@app.get('/api/games/{game_id}/pgn')
def export_pgn(game_id: str, include_times: bool = True):
    with database() as con:
        row = find_game(con, game_id)
        pgn = game_pgn(row, include_times)
    return Response(str(pgn) + '\n', media_type='application/x-chess-pgn',
                    headers={'Content-Disposition': f'attachment; filename="sparringmate-{row["id"]}.pgn"'})


def undo_ply(row, session=None):
    moves = json.loads(row['moves'])
    # A refutation game keeps the training move that it was created to test.
    start = session['start_ply'] if session else 1 if row['source'] == 'stockfish' else 0
    initial_turn = chess.Board(row['initial_fen']).turn
    return next((ply for ply in range(len(moves) - 1, start - 1, -1)
                 if (initial_turn if ply % 2 == 0 else not initial_turn) == (row['player_color'] == 'w')), None)


def preserve_review(con, row, session):
    # Keep previously reviewed evidence and puzzle attempts attached to their original line.
    if not row['analysis'] and not con.execute('SELECT 1 FROM exercises WHERE game_id=?', (row['id'],)).fetchone():
        return
    archive_id = str(uuid.uuid4())
    con.execute('''INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source,revision)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
        (archive_id, row['initial_fen'], row['moves'], row['player_color'], row['elo'],
         row['title'] + ' · prima dell’annullamento', now(), row['analysis'], row['analysis_version'], 'snapshot', row['revision']))
    con.execute('UPDATE games SET move_times=?,pgn_headers=?,assisted_plies=?,engine=?,engine_version=?,move_selection=?,move_choices=? WHERE id=?',
                (row['move_times'], row['pgn_headers'], row['assisted_plies'], row['engine'], row['engine_version'], row['move_selection'], row['move_choices'], archive_id))
    if session:
        con.execute('INSERT INTO drill_sessions VALUES(?,?,?,?,?,?,?)',
                    (archive_id, session['template_id'], session['template_name'], session['theme'], session['goal'], session['start_ply'], session['target']))
    con.execute('UPDATE exercises SET game_id=? WHERE game_id=?', (archive_id, row['id']))
    con.execute('UPDATE exercise_sources SET game_id=? WHERE game_id=?', (archive_id, row['id']))
    con.execute('UPDATE tutor_reviews SET game_id=? WHERE game_id=?', (archive_id, row['id']))
    con.execute('UPDATE final_reviews SET game_id=? WHERE game_id=?', (archive_id, row['id']))
    con.execute('UPDATE game_ratings SET game_id=? WHERE game_id=?', (archive_id, row['id']))
    con.execute('UPDATE prevention_positions SET game_id=? WHERE game_id=?', (archive_id, row['id']))
    con.execute('UPDATE position_judgments SET game_id=? WHERE game_id=?', (archive_id, row['id']))
    con.execute('UPDATE study_cards SET game_id=? WHERE game_id=?', (archive_id, row['id']))
    con.execute('UPDATE study_quizzes SET game_id=? WHERE game_id=?', (archive_id, row['id']))
    con.execute('UPDATE stuck_episodes SET game_id=? WHERE game_id=?', (archive_id, row['id']))


def suggestion_position(con, game_id, body):
    row = find_game(con, game_id)
    if row['source'] not in PLAYABLE or row['termination']:
        raise HTTPException(409, 'Suggerimenti disponibili solo durante una partita in corso')
    serious.refuse_help(row)
    moves = json.loads(row['moves'])
    if len(moves) != body.version or row['revision'] != body.revision:
        raise HTTPException(409, 'La posizione è cambiata: ricarica la partita')
    board = reconstruct(row['initial_fen'], moves)
    if board.is_game_over(claim_draw=True) or board.turn != (row['player_color'] == 'w'):
        raise HTTPException(409, 'Il suggerimento è disponibile quando tocca a te')
    return row, board


@app.post('/api/games/{game_id}/suggestion')
def suggest_move(game_id: str, body: UndoInput):
    with database() as con:
        _, board = suggestion_position(con, game_id, body)
    # Search outside the transaction; the position is checked again before recording the help.
    best = evaluator.evaluate(board, nodes=60000)
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        row, _ = suggestion_position(con, game_id, body)
        assisted = sorted(set(json.loads(row['assisted_plies'])) | {body.version})
        con.execute('UPDATE games SET assisted_plies=? WHERE id=?', (json.dumps(assisted), game_id))
    return {'stockfish': best, 'ply': body.version, 'assistedPlies': assisted}


@app.get('/api/games/{game_id}/evaluation')
def position_evaluation(game_id: str, ply: int):
    """Quick Stockfish evaluation of the position after `ply` half-moves, for the evaluation bar."""
    with database() as con:
        row = find_game(con, game_id)
    moves = json.loads(row['moves'])
    if not 0 <= ply <= len(moves):
        raise HTTPException(404, 'Posizione non presente nella partita')
    serious.refuse_help(row)
    return {'ply': ply, 'evaluation': live_eval.quick(reconstruct(row['initial_fen'], moves[:ply]).fen())}


@app.get('/api/games/{game_id}/blunder')
def blunder_check(game_id: str, ply: int):
    """«Perché è un blunder»: the player's move at `ply`, judged on the evaluation bar's two positions."""
    with database() as con:
        row = find_game(con, game_id)
    moves = json.loads(row['moves'])
    if not 0 <= ply < len(moves):
        raise HTTPException(404, 'Mossa non presente nella partita')
    serious.refuse_help(row)
    board = reconstruct(row['initial_fen'], moves[:ply])
    if board.turn != (row['player_color'] == 'w'):
        raise HTTPException(422, 'La mossa non è tua')
    return {'ply': ply, **live_eval.check(board.fen(), moves[ply])}


class BlunderSeenInput(BaseModel):
    ply: int = Field(ge=0, le=1000)
    revision: int = Field(default=0, ge=0)


@app.post('/api/games/{game_id}/blunder/seen')
def blunder_seen(game_id: str, body: BlunderSeenInput):
    """The explanation was opened: looking is free, but undoing back to this move makes the next try assisted."""
    check = blunder_check(game_id, body.ply)
    if not check['blunder']:
        raise HTTPException(409, 'Questa mossa non è un blunder')
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        row = find_game(con, game_id)
        # The opponent may reply meanwhile; only an undo (a new revision) changes the move at `ply`.
        if row['revision'] != body.revision or len(json.loads(row['moves'])) <= body.ply:
            raise HTTPException(409, 'La posizione è cambiata: ricarica la partita')
        seen = sorted(set(json.loads(row['blunder_seen'])) | {body.ply})
        con.execute('UPDATE games SET blunder_seen=? WHERE id=?', (json.dumps(seen), game_id))
    return {'ply': body.ply, 'seen': seen}


def first_player_ply(row, session=None):
    """Earliest position of the game where the player is to move: what a reset goes back to."""
    moves = json.loads(row['moves'])
    start = session['start_ply'] if session else 1 if row['source'] == 'stockfish' else 0
    initial_turn = chess.Board(row['initial_fen']).turn
    return next((ply for ply in range(start, len(moves))
                 if (initial_turn if ply % 2 == 0 else not initial_turn) == (row['player_color'] == 'w')), None)


def rewind_game(game_id, body, target, conflict):
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        row = find_game(con, game_id)
        if row['termination'] or row['source'] not in PLAYABLE:
            raise HTTPException(409, 'Questa partita è disponibile solo in revisione')
        if row['serious']:
            raise HTTPException(409, 'In una partita seria le mosse non si annullano')
        moves = json.loads(row['moves'])
        session = con.execute('SELECT * FROM drill_sessions WHERE game_id=?', (game_id,)).fetchone()
        ply = target(row, session)
        # A bot reply may have arrived after the click. Accept only that one extra reply.
        if row['revision'] != body.revision or len(moves) not in {body.version, body.version + 1} or ply is None or ply >= body.version:
            raise HTTPException(409, conflict)
        preserve_review(con, row, session)
        # Going back to a move whose «Perché è un blunder» was opened: the move played again there is assisted.
        seen = json.loads(row['blunder_seen'])
        assisted = [p for p in json.loads(row['assisted_plies']) if p < ply] + ([ply] if ply in seen else [])
        con.execute('UPDATE games SET moves=?,move_times=?,move_choices=?,assisted_plies=?,blunder_seen=?,resign_offer=NULL,revision=revision+1,analysis=NULL,analysis_version=NULL WHERE id=?',
                    (json.dumps(moves[:ply]), json.dumps(json.loads(row['move_times'])[:ply]), json.dumps(json.loads(row['move_choices'])[:ply]),
                     json.dumps(assisted), json.dumps([p for p in seen if p < ply]), game_id))
        con.execute('DELETE FROM game_ratings WHERE game_id=?', (game_id,))
    return get_game(game_id)


@app.post('/api/games/{game_id}/undo')
def undo_move(game_id: str, body: UndoInput):
    return rewind_game(game_id, body, undo_ply, 'Nessuna mossa da annullare in questa posizione: ricarica la partita')


@app.post('/api/games/{game_id}/reset')
def reset_game(game_id: str, body: UndoInput):
    return rewind_game(game_id, body, first_player_ply, 'Nessuna mossa da azzerare in questa posizione: ricarica la partita')


@app.get('/api/games/{game_id}/decision-quality')
def decision_quality(game_id: str):
    with database() as con:
        return learning.game_quality(con, find_game(con, game_id))


@app.get('/api/learning-progress')
def learning_progress():
    with database() as con:
        return learning.progress(con)


@app.post('/api/position-judgments/next')
def next_position_judgment():
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        return learning.next_judgment(con, now())


@app.post('/api/position-judgments/{identity}')
def save_position_judgment(identity: str, body: JudgmentInput):
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        return learning.answer_judgment(con, identity, body.model_dump(), now())


@app.get('/api/games/{game_id}/rating-positions')
def prepare_rating(game_id: str):
    with database() as con:
        row = find_game(con, game_id)
        session = con.execute('SELECT * FROM drill_sessions WHERE game_id=?', (game_id,)).fetchone()
        return rating_plan(row, session)


@app.post('/api/games/{game_id}/rating')
def save_rating(game_id: str, body: RatingInput):
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        row = find_game(con, game_id)
        if row['revision'] != body.revision or len(json.loads(row['moves'])) != body.version:
            raise HTTPException(409, 'La partita è cambiata: ricalcola la stima Elo')
        session = con.execute('SELECT * FROM drill_sessions WHERE game_id=?', (game_id,)).fetchone()
        plan = rating_plan(row, session)
        if len(plan['positions']) < 10 or any(s > 0 or s < -2100 for s in body.log_scores):
            raise HTTPException(422, 'Servono almeno 10 tue decisioni e probabilità Maia valide')
        result = {**summarize_rating(body.log_scores, len(plan['positions'])), 'createdAt': now(), 'version': body.version,
                  'revision': body.revision, 'positions': len(plan['positions']), 'totalPositions': plan['totalPositions'],
                  'opponentMode': plan['opponentMode'], 'probabilityFloor': plan['probabilityFloor'],
                  'method': RATING_METHOD, 'levels': RATING_LEVELS, 'logScores': body.log_scores}
        con.execute('INSERT OR REPLACE INTO game_ratings VALUES(?,?,?,?)',
                    (game_id, body.version, body.revision, json.dumps(result)))
    return result


@app.post("/api/import")
def import_game(body: ImportInput):
    stream = io.StringIO(body.pgn)
    try:
        pgn = chess.pgn.read_game(stream)
        if pgn is None or pgn.errors:
            raise ValueError("PGN incompleto o mosse non valide")
        board = pgn.board()
        initial = board.fen()
        moves = [m.uci() for m in pgn.mainline_moves()]
        if not moves or len(moves) > 600:
            raise ValueError("Importa una partita con 1–600 semimosse")
        reconstruct(initial, moves)
        if chess.pgn.read_game(stream) is not None:
            raise ValueError("Importa una sola partita alla volta")
    except (ValueError, IndexError) as exc:
        raise HTTPException(422, str(exc)) from exc
    identity = initial + json.dumps(moves) + body.color
    if pgn_import.origin(dict(pgn.headers)) == 'Maia online' and pgn.headers.get('ID'):
        identity = 'maiachess:' + pgn.headers['ID'] + ':' + body.color
    game_id = hashlib.sha256(identity.encode()).hexdigest()[:32]
    opponent = pgn.headers.get('Black' if body.color == 'w' else 'White', '')
    reference_elo = pgn_import.maia_level(opponent) or 1500
    with database() as con:
        # Older imports used the move sequence as identity. Reuse them only when the
        # original Maia ID and player's color agree; identical distinct games stay distinct.
        if pgn_import.origin(dict(pgn.headers)) == 'Maia online' and pgn.headers.get('ID'):
            for previous in con.execute("SELECT * FROM games WHERE source='pgn' AND player_color=?",(body.color,)):
                headers=json.loads(previous['pgn_headers'])
                if pgn_import.origin(headers)=='Maia online' and headers.get('ID')==pgn.headers['ID']:
                    game_id=previous['id'];break
        previous=con.execute('SELECT initial_fen,moves FROM games WHERE id=?',(game_id,)).fetchone()
        if previous and (previous['initial_fen']!=initial or json.loads(previous['moves'])!=moves):
            raise HTTPException(409,'Questo ID Maia è già presente con mosse diverse: conserva i due PGN e verifica quale è completo.')
        title = f"{pgn.headers.get('White', 'Bianco')} – {pgn.headers.get('Black', 'Nero')}"[:120]
        con.execute("INSERT OR IGNORE INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (game_id, initial, json.dumps(moves), body.color, reference_elo, title, now(), None, None, "pgn"))
        times = [{k: v for k, v in {'emt': n.emt(), 'clk': n.clock()}.items() if v is not None} or None for n in pgn.mainline()]
        # Reimporting the same line can enrich its metadata without replacing analysis.
        existing = find_game(con, game_id)
        old_times = json.loads(existing['move_times'])
        merged_times = [{**((old_times[i] or {}) if i < len(old_times) else {}), **(t or {})} or None for i, t in enumerate(times)]
        headers = {**json.loads(existing['pgn_headers']), **dict(pgn.headers)}
        con.execute('UPDATE games SET move_times=?,pgn_headers=? WHERE id=?', (json.dumps(merged_times), json.dumps(headers), game_id))
        return game_view(find_game(con, game_id))


def update_job(job_id, **changes):
    with jobs_lock:
        jobs[job_id].update(changes)


def analyze_game(job_id, snapshot):
    try:
        moves = json.loads(snapshot["moves"])
        board = reconstruct(snapshot["initial_fen"], [])
        with database() as con:
            drill = con.execute("SELECT * FROM drill_sessions WHERE game_id=?", (snapshot["id"],)).fetchone()
        start_ply = drill["start_ply"] if drill else 0
        decisions = []
        reviewed_moves = []
        for ply, uci in enumerate(moves):
            move = chess.Move.from_uci(uci)
            if ply >= start_ply:
                is_player = board.turn == (snapshot['player_color'] == 'w')
                forced = board.legal_moves.count() == 1
                best, actual, loss, choices = evaluator.compare_candidates(board, move, nodes=10000)
                if loss >= 80:
                    best, actual, loss, choices = evaluator.compare_candidates(board, move, nodes=60000)
                theme = "Calcolo e mosse candidate"
                if missed_mate(best, actual):
                    theme = "Riconoscere il matto"
                elif actual["mate"] is not None and -SHORT_MATE <= actual["mate"] < 0 and (best["mate"] is None or best["mate"] > 0):
                    theme = "Difesa dalle minacce di matto"
                item = {"ply": ply, "fen": board.fen(), "played": uci, "playedSan": board.san(move),
                                  "best": best, "actual": actual, "loss": loss, "theme": theme,
                                  "stockfishCandidates": choices,
                                  "isPlayer": is_player, "forced": forced}
                rescore(item)
                item['insight'] = insights.public(insights.compare(board.fen(), uci, best, actual, choices))
                if theme == 'Calcolo e mosse candidate':
                    item['theme'] = {'tactical':'Conseguenze tattiche', 'mixed':'Tattica e posizione',
                                     'positional':'Valutare la posizione e scegliere un piano',
                                     'unclear':'Confrontare piani e varianti', 'neutral':theme}[item['insight']['kind']]
                reviewed_moves.append(item)
                if is_player and not forced:
                    decisions.append(item)
            board.push(move)
            update_job(job_id, progress=round((ply + 1) / len(moves) * 100))
        analysis = {"decisions": decisions, "moves": reviewed_moves, "reviewVersion": 3, "critical": critical(decisions), "engine": evaluator.name,
                    "createdAt": now(), "version": len(moves), "source": snapshot["source"], "note": "Analisi a budget limitato. Temi indicativi, non diagnosi definitive."}
        # Only a position whose point shows within three moves becomes a puzzle (backend/clarity.py). Judged before
        # the write transaction: the searches take seconds.
        with database() as con:
            rating = problems.current_rating(con)[0]
        verdicts = {item['ply']: clarity.judge(reconstruct(snapshot['initial_fen'], moves[:item['ply']]), played=item['played'], elo=rating,
                                                solution=item['best']['pv'][0])
                    for item in (analysis['critical'] if snapshot['source'] != 'stockfish' else [])
                    if item["best"]["pv"] and puzzle_worthy(item)}
        with database() as con:
            con.execute('BEGIN IMMEDIATE')
            current = find_game(con, snapshot['id'])
            if current['moves'] != snapshot['moves'] or current['revision'] != snapshot['revision']:
                raise ValueError('La partita è cambiata: riavvia l’analisi.')
            con.execute("UPDATE games SET analysis=?, analysis_version=? WHERE id=?",
                        (json.dumps(analysis), len(moves), snapshot["id"]))
            # Refutation games start from a position already lost on purpose: review only, no new exercises.
            if snapshot['source'] != 'stockfish':
                prevention.seed_game(con, snapshot, analysis, now())
            for item in analysis['critical'] if snapshot['source'] != 'stockfish' else []:
                if item['ply'] in verdicts and clarity.clear(verdicts[item['ply']]):
                    store_exercise(con, snapshot, moves, item, now(), verdicts[item['ply']])
        update_job(job_id, status="complete", progress=100, result=analysis)
    except Exception as exc:
        update_job(job_id, status="failed", error=str(exc))


@app.post("/api/games/{game_id}/analysis")
def request_analysis(game_id: str):
    with database() as con:
        row = dict(find_game(con, game_id))
    serious.refuse_help(row)
    return queue_analysis(row)


def queue_analysis(row, automatic=False):
    game_id = row['id']
    if not json.loads(row["moves"]):
        raise HTTPException(422, "Gioca almeno una mossa prima dell'analisi")
    with jobs_lock:
        for key, job in jobs.items():
            if job["gameId"] == game_id and job["status"] == "running" and job.get('version') == len(json.loads(row['moves'])) and job.get('revision') == row['revision']:
                return {"jobId": key}
        if not automatic and sum(j["status"] == "running" for j in jobs.values()) >= 4:
            raise HTTPException(429, "Ci sono già analisi in coda")
        job_id = str(uuid.uuid4())
        jobs[job_id] = {"gameId": game_id, "status": "running", "progress": 0,
                        "version": len(json.loads(row['moves'])), "revision": row['revision'], "automatic": automatic}
    executor.submit(analyze_game, job_id, row)
    return {"jobId": job_id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    with jobs_lock:
        if job_id not in jobs:
            raise HTTPException(404, "Analisi non trovata: riavviala se il server è stato riavviato")
        return dict(jobs[job_id])


MASTERED_STREAK = 3  # consecutive independent successes after which a puzzle leaves the rotation
OPENING_MOVES = 12  # puzzles up to this move number, not yet an endgame, are filed under the opening


def puzzle_worthy(d):
    """A decision that becomes a puzzle: an error (1.80 or more) or a missed mate. Inaccuracies stay in Review."""
    return flagged(d) and severity(d) >= ERROR_CP


def phase(board):
    """Coarse phase of a puzzle, for filtering: endgame by material (as in the gap analysis), opening by move number."""
    return 'endgame' if gaps.endgame(board) else 'opening' if board.fullmove_number <= OPENING_MOVES else 'middlegame'


def position_key(board):
    """Same position whatever the move order or move counters: the identity of a puzzle across games."""
    return board.epd()


def migrate_exercise_positions(con):
    """Give every puzzle its position key and occurrences; later copies of one position become duplicates of the first."""
    con.execute('''CREATE TABLE IF NOT EXISTS exercise_sources(
      exercise_id TEXT NOT NULL REFERENCES exercises(id), game_id TEXT NOT NULL, ply INTEGER NOT NULL,
      created_at TEXT NOT NULL, PRIMARY KEY(game_id, ply))''')
    if 'position_key' in {r[1] for r in con.execute('PRAGMA table_info(exercises)')}:
        return
    con.execute('ALTER TABLE exercises ADD COLUMN position_key TEXT')
    con.execute('ALTER TABLE exercises ADD COLUMN retired TEXT')  # NULL active, 'mastered', 'duplicate', 'obsolete' or 'unclear'
    con.execute('CREATE INDEX IF NOT EXISTS exercises_position ON exercises(position_key)')
    first = {}
    for row in con.execute('SELECT rowid,* FROM exercises ORDER BY rowid').fetchall():
        key = position_key(reconstruct(row['initial_fen'], json.loads(row['history'])))
        primary = first.setdefault(key, row['id'])
        con.execute('UPDATE exercises SET position_key=?,retired=? WHERE id=?',
                    (key, None if primary == row['id'] else 'duplicate', row['id']))
        con.execute('INSERT OR IGNORE INTO exercise_sources VALUES(?,?,?,?)', (primary, row['game_id'], row['ply'], row['due_at']))
    con.execute("UPDATE exercises SET retired='mastered' WHERE retired IS NULL AND streak>=?", (MASTERED_STREAK,))


def retire_obsolete_exercises(con):
    """Puzzles whose game decisions no longer make a puzzle under the current rule (load_analysis rescores them:
    both moves beyond the outcome cap, or only an inaccuracy) leave the rotation; a mistake there in a later game brings them back.
    The others learn whether the error was hard (backend/reach.py): it is only if it was in every game."""
    verdicts, hard = {}, {}
    for row in con.execute("""SELECT g.id,g.analysis FROM games g WHERE g.analysis IS NOT NULL
                              AND g.id IN (SELECT s.game_id FROM exercise_sources s JOIN exercises e ON e.id=s.exercise_id WHERE e.retired IS NULL)"""):
        for d in load_analysis(row['analysis']).get('decisions', []):
            verdicts[(row['id'], d['ply'])] = puzzle_worthy(d)
            hard[(row['id'], d['ply'])] = d['hard']
    for ex in con.execute('SELECT id FROM exercises WHERE retired IS NULL').fetchall():
        sources = [(s['game_id'], s['ply']) for s in con.execute('SELECT game_id,ply FROM exercise_sources WHERE exercise_id=?', (ex['id'],))]
        judged = [verdicts.get(s) for s in sources]
        con.execute('UPDATE exercises SET hard=? WHERE id=?', (int(bool(sources) and all(hard.get(s) for s in sources)), ex['id']))
        # Only a puzzle whose every known occurrence is judged, and none a mistake any more.
        if judged and None not in judged and not any(judged):
            con.execute("UPDATE exercises SET retired='obsolete' WHERE id=?", (ex['id'],))


def judge_puzzle_clarity():
    """Puzzles in rotation, or left out by an older clarity rule, not yet judged by the current one are judged once, on
    the analysis worker; those whose point does not show within three moves leave the rotation (retired = 'unclear'),
    those that pass now come back."""
    with database() as con:
        ids = [r[0] for r in con.execute('''SELECT id FROM exercises WHERE (retired IS NULL OR retired='unclear')
            AND (clarity IS NULL OR json_extract(clarity,'$.v') IS NOT ?)''', (clarity.VERSION,))]
    for exercise_id in ids:
        judge_exercise(exercise_id)


HABIT_SESSIONS = 2  # a wrong move played in this many sessions is a habit of the player, judged as a try (clarity.tried)


def judge_exercise(exercise_id):
    """Judge one puzzle with the current clarity rule: the game move, the player's habits and Maia's likely moves
    against the solution the hints explain."""
    with database() as con:
        rating = problems.current_rating(con)[0]
        row = con.execute('''SELECT e.*,g.moves AS game_moves FROM exercises e JOIN games g ON g.id=e.game_id
            WHERE e.id=? AND (e.retired IS NULL OR e.retired='unclear')''', (exercise_id,)).fetchone()
        if row is None:
            return None
        sessions = {}
        for session, move, _ in puzzle_history.wrong_moves(con, exercise_id):
            sessions.setdefault(move, set()).add(session)
    habits = [m for m, s in sessions.items() if len(s) >= HABIT_SESSIONS]
    history, game = json.loads(row['history']), json.loads(row['game_moves'])
    # The game move is the known wrong answer, while the game still has the same moves up to the puzzle.
    played = game[row['ply']] if len(game) > row['ply'] and game[:row['ply']] == history else None
    solution = (json.loads(row['solution']) if row['solution'] else {}).get('move') or row['best_move']
    found = clarity.judge(reconstruct(row['initial_fen'], history), played=played, elo=rating, solution=solution, habits=habits)
    if found is None:
        return None
    with database() as con:
        con.execute("UPDATE exercises SET clarity=?,retired=CASE WHEN ? THEN NULL ELSE 'unclear' END WHERE id=? AND (retired IS NULL OR retired='unclear')",
                    (json.dumps(found), clarity.clear(found), exercise_id))
    return found


def judge_later(exercise_id):
    # A wrong move that came back from an earlier session is a habit now: the clarity is judged again with it, on the
    # analysis worker (one search at a time), after the answer.
    def run():
        try:
            judge_exercise(exercise_id)
        except Exception:
            pass
    executor.submit(run)


def store_exercise(con, snapshot, moves, item, timestamp, found=None):
    """One puzzle per position: the same mistake in another game brings the existing puzzle back instead of a copy.
    found is the clarity verdict that let the position become a puzzle."""
    history = moves[:item['ply']]
    key = position_key(reconstruct(snapshot['initial_fen'], history))
    values = (item['best']['pv'][0], item['loss'], item['theme'])
    verdict, hard = json.dumps(found) if found else None, int(bool(item.get('hard')))
    existing = con.execute("SELECT * FROM exercises WHERE position_key=? AND retired IS NOT 'duplicate' ORDER BY rowid LIMIT 1", (key,)).fetchone()
    if existing is None:
        con.execute("""INSERT INTO exercises(id,game_id,ply,initial_fen,history,theme,best_move,loss,due_at,position_key,clarity,hard)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(game_id,ply) DO UPDATE SET
          best_move=excluded.best_move,loss=excluded.loss,theme=excluded.theme,position_key=excluded.position_key,hard=excluded.hard,
          clarity=COALESCE(excluded.clarity,clarity)""",
                    (f"{snapshot['id']}:{snapshot['revision']}:{item['ply']}", snapshot['id'], item['ply'], snapshot['initial_fen'],
                     json.dumps(history), item['theme'], *values[:2], timestamp, key, verdict, hard))
        ex_id = con.execute('SELECT id FROM exercises WHERE game_id=? AND ply=?', (snapshot['id'], item['ply'])).fetchone()[0]
        con.execute('INSERT OR REPLACE INTO exercise_sources VALUES(?,?,?,?)', (ex_id, snapshot['id'], item['ply'], timestamp))
        return ex_id
    known = con.execute('SELECT exercise_id FROM exercise_sources WHERE game_id=? AND ply=?', (snapshot['id'], item['ply'])).fetchone()
    con.execute('UPDATE exercises SET best_move=?,loss=?,theme=?,hard=min(hard,?),clarity=COALESCE(?,clarity) WHERE id=?', (*values, hard, verdict, existing['id']))
    if known is None or known[0] != existing['id']:
        # A repeated mistake: the puzzle was not learnt, even if it had left the rotation.
        con.execute('INSERT OR REPLACE INTO exercise_sources VALUES(?,?,?,?)', (existing['id'], snapshot['id'], item['ply'], timestamp))
        con.execute('UPDATE exercises SET retired=NULL,streak=0,due_at=min(due_at,?) WHERE id=?', (timestamp, existing['id']))
        con.execute("DELETE FROM training_memory WHERE kind='puzzle' AND target_id=?", (existing['id'],))
    return existing['id']


def puzzle_code(game_number, board):
    """Short visible name of a puzzle: game number, move number and side to move ('35-20N'), unique by UNIQUE(game_id, ply)."""
    return None if game_number is None else f"{game_number}-{board.fullmove_number}{'B' if board.turn else 'N'}"


def exercise_view(row):
    board = reconstruct(row["initial_fen"], json.loads(row["history"]))
    number = row['game_number'] if 'game_number' in row.keys() else None
    return {"id": row["id"], "gameId": row["game_id"], "ply": row["ply"], "theme": row["theme"], "code": puzzle_code(number, board),
            "gameTitle": row['game_title'] if 'game_title' in row.keys() else None,
            "gameCreatedAt": row['game_created_at'] if 'game_created_at' in row.keys() else None,
            "gameNumber": row['game_number'] if 'game_number' in row.keys() else None,
            "fen": board.fen(), "turn": "w" if board.turn else "b", "dueAt": row["due_at"],
            "streak": row["streak"], "phase": phase(board), "retired": row['retired'] if 'retired' in row.keys() else None,
            # Other games in which the same position came back with a mistake (see store_exercise).
            "repeats": max(0, row['occurrences'] - 1) if 'occurrences' in row.keys() else 0,
            "legalMoves": [m.uci() for m in board.legal_moves],
            # The opponent's move that led here: some puzzles make no sense without it (en passant).
            "lastMove": board.peek().uci() if board.move_stack else None}


def find_by_code(con, code):
    """The puzzle named by its short code ('#46-16B', 'PUZZLE #46-16b'); a merged duplicate leads to the live copy."""
    match = re.fullmatch(r'(?:PUZZLE)?\s*#?\s*(\d+)\s*-\s*(\d+)\s*([BNW])', code.strip().upper())
    if match is None:
        raise HTTPException(422, "Codice non valido: scrivi per esempio #46-16B (partita, mossa, B o N).")
    number, move, side = int(match[1]), int(match[2]), 'B' if match[3] in 'BW' else 'N'
    wanted = f"{number}-{move}{side}"
    rows = con.execute('''SELECT e.*,g.title AS game_title,g.created_at AS game_created_at,g.number AS game_number,
        (SELECT count(*) FROM exercise_sources s WHERE s.exercise_id=e.id) AS occurrences
        FROM exercises e JOIN games g ON g.id=e.game_id WHERE g.number=?''', (number,)).fetchall()
    row = next((r for r in rows if puzzle_code(number, reconstruct(r["initial_fen"], json.loads(r["history"]))) == wanted), None)
    if row is None:
        raise HTTPException(404, f"Nessun puzzle con codice #{wanted}.")
    if row["retired"] == "duplicate" and row["position_key"]:
        live = con.execute('''SELECT e.*,g.title AS game_title,g.created_at AS game_created_at,g.number AS game_number,
            (SELECT count(*) FROM exercise_sources s WHERE s.exercise_id=e.id) AS occurrences
            FROM exercises e JOIN games g ON g.id=e.game_id WHERE e.position_key=? AND e.retired IS NULL LIMIT 1''', (row["position_key"],)).fetchone()
        row = live or row
    return row


def exercise_code(con, exercise_id):
    row = con.execute("SELECT e.initial_fen,e.history,g.number FROM exercises e JOIN games g ON g.id=e.game_id WHERE e.id=?", (exercise_id,)).fetchone()
    return puzzle_code(row["number"], reconstruct(row["initial_fen"], json.loads(row["history"]))) if row else None


@app.get("/api/exercises/code/{code}")
def exercise_by_code(code: str):
    with database() as con:
        return exercise_view(find_by_code(con, code))


def find_exercise(con, exercise_id):
    row = con.execute("SELECT * FROM exercises WHERE id=?", (exercise_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Esercizio non trovato")
    return row


@app.get("/api/exercises")
def exercises():
    with database() as con:
        return [exercise_view(r) for r in listed_exercises(con, now())[0][:100]]


def listed_exercises(con, timestamp):
    """The puzzles in rotation, the number of new ones held back and the number of due reviews postponed: puzzles never
    tried enter a few a day (new_puzzle_quota), the costliest first, so a backlog of new puzzles does not swamp the
    reviews; due reviews are offered up to review_puzzle_quota a day, the least recently shown first, and those already
    opened today stay."""
    # Due puzzles rotate: never shown first, then the least recently shown. Opening a puzzle without
    # answering leaves its due date unchanged, so ordering by due date alone always started with the same few.
    rows = con.execute('''SELECT e.*,g.title AS game_title,g.created_at AS game_created_at,g.number AS game_number,
        (SELECT count(*) FROM exercise_sources s WHERE s.exercise_id=e.id) AS occurrences,
        EXISTS(SELECT 1 FROM attempts a WHERE a.exercise_id=e.id) AS tried
        FROM exercises e JOIN games g ON g.id=e.game_id WHERE e.retired IS NULL
        ORDER BY e.due_at<=? DESC, e.last_shown_at IS NOT NULL, e.last_shown_at, e.due_at''', (timestamp,)).fetchall()
    # A new puzzle already opened keeps its place, then the costliest; the errors out of reach last.
    fresh = sorted((r for r in rows if not r['tried']), key=lambda r: (r['last_shown_at'] is None, r['hard'], -r['loss']))
    released = {r['id'] for r in fresh[:training_schedule.new_puzzle_quota(con, timestamp)]}
    start = training_schedule.day_start(con, timestamp)
    due = [r for r in rows if r['tried'] and r['due_at'] <= timestamp and not (r['last_shown_at'] and r['last_shown_at'] >= start)]
    postponed = {r['id'] for r in due[training_schedule.review_puzzle_quota(con, timestamp):]}
    listed = [r for r in rows if (r['tried'] or r['id'] in released) and r['id'] not in postponed]
    return listed, len(fresh) - len(released), len(postponed)


@app.get("/api/exercises/{exercise_id}")
def exercise_detail(exercise_id: str):
    with database() as con:
        row = con.execute("SELECT e.*,g.title AS game_title,g.created_at AS game_created_at,g.number AS game_number,(SELECT count(*) FROM exercise_sources s WHERE s.exercise_id=e.id) AS occurrences FROM exercises e JOIN games g ON g.id=e.game_id WHERE e.id=?", (exercise_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "Esercizio non trovato")
        return exercise_view(row)


@app.post("/api/exercises/{exercise_id}/sessions")
def puzzle_session(exercise_id: str):
    session_id = str(uuid.uuid4())
    with database() as con:
        con.execute("BEGIN IMMEDIATE")
        ex = find_exercise(con, exercise_id)
        con.execute("UPDATE exercises SET last_shown_at=? WHERE id=?", (now(), exercise_id))
        seen = con.execute("SELECT count(*) FROM puzzle_sessions WHERE exercise_id=?", (exercise_id,)).fetchone()[0]
        active = con.execute("SELECT * FROM puzzle_sessions WHERE exercise_id=? AND status='active' ORDER BY created_at DESC LIMIT 1", (exercise_id,)).fetchone()
        if active:
            return {"id": active["id"], "version": active["guesses"], "exposure": active["exposure"]}
        exposure = "practice" if not training_schedule.eligible(con,"puzzle",exercise_id,now()) else "new" if not seen else "review" if ex["due_at"] <= now() else "practice"
        con.execute("INSERT INTO puzzle_sessions(id,exercise_id,created_at,exposure) VALUES(?,?,?,?)", (session_id, exercise_id, now(), exposure))
    return {"id": session_id, "version": 0, "exposure": exposure}


def active_session(con, exercise_id, session_id, version=None):
    session = con.execute("SELECT * FROM puzzle_sessions WHERE id=? AND exercise_id=?", (session_id, exercise_id)).fetchone()
    if session is None:
        raise HTTPException(404, "Sessione non trovata")
    if session["status"] != "active" or (version is not None and version != session["guesses"]):
        raise HTTPException(409, "Tentativo già registrato: seleziona di nuovo l'esercizio")
    return session


GENERIC_HINT = "Prima di decidere: cerca gli scacchi, poi le catture e le minacce di entrambi i colori. Confronta almeno due mosse candidate."


def exercise_solution(row):
    """The kind of solution of a puzzle, classified once per exercise; the endgame flag and the motif feed the gap analysis.
    Solutions stored before the motif existed get it on the next read, without asking Stockfish again."""
    found = json.loads(row["solution"]) if row.get("solution") else None
    stale = bool(found) and found.get("rules", 1) < diagnosis.SOLUTION_RULES and found.get("kind") in ("quiet_threat", "improvement", "prophylaxis")
    if found and "motif" in found and not stale:
        return found
    board = reconstruct(row["initial_fen"], json.loads(row["history"]))
    if stale:
        # Only these kinds can change with the newer rules: the kind's evidence is replaced, the rest is kept.
        fresh = diagnosis.solution_of(board)
        if fresh:
            kept = {k: v for k, v in found.items() if k not in ("kind", "threat", "stopped", "blocked", "facts", "forcing", "urgent", "fork", "reply")}
            found = {**kept, **fresh}
    if found is None:
        found = diagnosis.solution_of(board)
        if found:
            found["endgame"] = gaps.endgame(board)
    if found:
        found["motif"] = diagnosis.motif(board, found)
        with database() as con:
            con.execute("UPDATE exercises SET solution=? WHERE id=?", (json.dumps(found), row["id"]))
    return found


def solution_by_id(exercise_id):
    with database() as con:
        row = dict(find_exercise(con, exercise_id))
    return exercise_solution(row)


def classify_later(exercise_id):
    # A solved puzzle is classified in the background, so the gap analysis knows its kind without slowing the answer.
    def run():
        try:
            solution_by_id(exercise_id)
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()


def exercise_extras(row, found, board):
    """Maia's tempting move and the candidate moves for a puzzle, stored with its solution once Maia could judge them."""
    if found.get("tempting") and found["tempting"].get("v", 1) < diagnosis.TEMPT_VERSION:
        # Stored before the deeper lines and the material note: redone on the next hint.
        found.pop("tempting")
    if "tempting" not in found or "candidates" not in found:
        with database() as con:
            rating = problems.current_rating(con)[0]
        tempt = found["tempting"] if "tempting" in found else diagnosis.tempting(board, found, rating)
        choices = diagnosis.candidates(board, found, rating, tempt)
        if not diagnosis.maia.available():
            return tempt, choices
        found["tempting"], found["candidates"] = tempt, choices
        with database() as con:
            con.execute("UPDATE exercises SET solution=? WHERE id=?", (json.dumps(found), row["id"]))
    return found["tempting"], found["candidates"]


@app.post("/api/exercises/{exercise_id}/hint")
def hint(exercise_id: str, body: SessionInput):
    with database() as con:
        row = dict(find_exercise(con, exercise_id))
        active_session(con, exercise_id, body.session_id)
    found = exercise_solution(row)
    board = reconstruct(row["initial_fen"], json.loads(row["history"]))
    given = diagnosis.hints(board, found, *exercise_extras(row, found, board)) if found else [{"level": 1, "title": "Metodo", "text": GENERIC_HINT}]
    if found and found.get("motif"):
        # As in Problemi: the motif's name, recognised from the position, after the kind of move.
        given.insert(1, {"level": 2, "title": "Motivo", "text": "", "themes": [found["motif"]]})
        for level, item in enumerate(given, 1):
            item["level"] = level
    with database() as con:
        con.execute("BEGIN IMMEDIATE")
        session = active_session(con, exercise_id, body.session_id)
        level = min(session["hints"] + 1, len(given))
        con.execute("UPDATE puzzle_sessions SET hints=?,last_hint=?,solution=COALESCE(solution,?) WHERE id=?",
                    (level, puzzle_history.hint_key(given[level - 1]["title"]), json.dumps(found) if found else None, body.session_id))
    return {"hint": given[level - 1]["text"], "hints": given[:level], "last": level == len(given)}


def judge_try(exercise_id, board, move):
    """The verdict of a puzzle try: (success, stands-only-within-three-moves, best, actual, loss)."""
    best, actual, loss = evaluator.compare(board, move, nodes=80000)
    with database() as con:
        known = puzzle_history.accepted_before(con, exercise_id, move.uci())
    success = known or mistakes.judge(board, move, best, actual)
    # A try the engine rejects only at depth stands: puzzles are about what shows within three moves.
    alternative = not success and clarity.stands(board, best, actual)
    return success or alternative, alternative, best, actual, loss


@app.post("/api/exercises/{exercise_id}/attempts")
def attempt(exercise_id: str, body: AttemptInput):
    with database() as con:
        row = dict(find_exercise(con, exercise_id))
        active_session(con, exercise_id, body.session_id, body.version)
    board = reconstruct(row["initial_fen"], json.loads(row["history"]))
    move = chess.Move.from_uci(body.move)
    if move not in board.legal_moves:
        raise HTTPException(422, "Mossa non legale")
    success, alternative, best, actual, loss = judge_try(exercise_id, board, move)
    if not success:
        # The refutation is shown and stored: never a lone quiet reply.
        actual = evaluator.extend(board, actual)
    with database() as con:
        con.execute("BEGIN IMMEDIATE")
        session = active_session(con, exercise_id, body.session_id, body.version)
        current = find_exercise(con, exercise_id)
        assisted = session["hints"] > 0
        first = session["guesses"] == 0
        due = current["due_at"]
        # A wrong idea already played here in an earlier session: said at once, and the puzzle comes back sooner.
        repeated = None if success else puzzle_history.repeated(con, exercise_id, body.session_id, body.move)
        cap = puzzle_history.PERSISTENT_STAGE if repeated or puzzle_history.persistent(con, exercise_id) else None
        # A stubborn puzzle comes back after 1, 3 and 7 days instead of the usual intervals.
        hours = stubborn.HOURS if stubborn.is_stubborn(puzzle_history.wrong_moves(con, exercise_id)) else None
        scheduled = training_schedule.record(con,"puzzle",current,session,success,assisted,now(),cap,hours)
        if scheduled and find_exercise(con, exercise_id)["streak"] >= MASTERED_STREAK:
            # Learnt: out of the rotation until the same position comes back with a mistake in a game.
            con.execute("UPDATE exercises SET retired='mastered' WHERE id=?", (exercise_id,))
        due = find_exercise(con,exercise_id)["due_at"]
        inserted = con.execute("INSERT INTO attempts(exercise_id,move,success,assisted,created_at,session_id,is_first,exposure,hint_level,hint) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (exercise_id, body.move, int(success), int(assisted), now(), body.session_id, int(first), session["exposure"], session["hints"], session["last_hint"]))
        if not success:
            mistakes.record(con, 'puzzle', exercise_id, inserted.lastrowid, board, move, best, actual, now())
        con.execute("UPDATE puzzle_sessions SET guesses=guesses+1,status=? WHERE id=?", ("complete" if success else "active", body.session_id))
    if success and not row.get("solution"):
        classify_later(exercise_id)
    if repeated:
        judge_later(exercise_id)
    # A rejected move that mates all the same only misses a quicker mate: never shown as refuted (puzzle 78-34B).
    slower = actual['mate'] if not success and actual['mate'] is not None and actual['mate'] > 0 else None
    # A rejected move that stays won (beyond the outcome cap) only misses a mate: never shown as refuted (puzzle 33-22B).
    still_won = (not success and actual['mate'] is None and actual['cp'] >= OUTCOME_CAP_CP and (best['mate'] or 0) > 0
                 and not stubborn.gives_away(board, move, stubborn.refutations({body.move: actual['pv']})[body.move]))
    missed = best['mate'] if still_won else None
    return {"success": success, "slowerMate": slower, "missedMate": missed, "assisted": assisted, "loss": loss, "best": best if success else None, "actual": actual,
            "insight": insights.public(insights.compare(board.fen(), body.move, best, actual)),
            "dueAt": due, "version": body.version + 1, "closed": success,
            "alternative": best['san'][0] if alternative and best['san'] else None,
            "firstTry": first, "scheduled": scheduled, "repeated": repeated and {**repeated, "san": board.san(move)},
            "message": "Mossa valida: entro tre mosse non perde nulla, anche se Stockfish preferisce un'altra mossa." if alternative else "Mossa valida: mantiene la qualità della posizione." if success else f"Anche questa mossa dà matto (in {slower}), ma ce n'è uno più rapido: cercalo. Il primo tentativo è già registrato." if slower else f"Anche questa mossa vince, ma c'è un matto in {missed}: cercalo. Il primo tentativo è già registrato." if missed else "C'è un'alternativa migliore. Puoi riprovare: il primo tentativo è già registrato."}


@app.get("/api/exercises/{exercise_id}/stubborn")
def stubborn_view(exercise_id: str, session_id: str | None = None):
    """Why a puzzle keeps failing: the groups of wrong moves once the session has a try; after the puzzle is closed
    also the right idea played too early and what the solution threatens. Nothing before the first try of a session."""
    with database() as con:
        row = dict(find_exercise(con, exercise_id))
        wrong = puzzle_history.wrong_moves(con, exercise_id)
        if not stubborn.is_stubborn(wrong):
            return {"active": False}
        session = con.execute("SELECT status,guesses FROM puzzle_sessions WHERE id=? AND exercise_id=?", (session_id, exercise_id)).fetchone() if session_id else None
        if session is None or (session["status"] == "active" and not session["guesses"]):
            return {"active": True, "waiting": True}
        stored, winning, won = {}, set(), set()
        for r in con.execute('''SELECT m.evidence FROM training_mistakes m JOIN exercises e ON e.id=m.target_id WHERE m.kind='puzzle'
                AND e.position_key=(SELECT position_key FROM exercises WHERE id=?) ORDER BY m.id''', (exercise_id,)):
            evidence = json.loads(r["evidence"])
            stored[evidence["move"]] = evidence["actual"]
        cached = con.execute("SELECT moves,version,data FROM stubborn_puzzles WHERE exercise_id=?", (exercise_id,)).fetchone()
    board = reconstruct(row["initial_fen"], json.loads(row["history"]))
    lines = {}
    for _, move, _ in wrong:
        if move not in lines and chess.Move.from_uci(move) in board.legal_moves:
            # Tries older than the stored refutations get theirs from Stockfish.
            actual = stored.get(move) or evaluator.evaluate(board, chess.Move.from_uci(move), nodes=stubborn.NODES)
            lines[move] = actual["pv"]
            if (actual.get("mate") or 0) > 0:
                winning.add(move)
            elif actual.get("mate") is None and actual["cp"] >= OUTCOME_CAP_CP:
                won.add(move)
    groups = stubborn.groups(board, lines, winning, won)
    out = {"active": True, "closed": session["status"] != "active", "fen": board.fen(), "wrong": len(lines),
           "summary": stubborn.summary(groups, len(lines)), "groups": groups}
    if out["closed"]:
        key = json.dumps(sorted(lines))
        if cached and cached["moves"] == key and cached["version"] == stubborn.VERSION:
            extra = json.loads(cached["data"])
        else:
            extra = {"order": stubborn.order(board, row["best_move"], lines),
                     "threat": stubborn.threat(board, row["best_move"], groups[0]["leverUci"] if groups else None)}
            with database() as con:
                con.execute("INSERT OR REPLACE INTO stubborn_puzzles VALUES(?,?,?,?)", (exercise_id, key, stubborn.VERSION, json.dumps(extra)))
        out.update(extra)
    return out


@app.post("/api/exercises/{exercise_id}/reveal")
def reveal(exercise_id: str, body: SessionInput):
    with database() as con:
        row = dict(find_exercise(con, exercise_id))
        active_session(con, exercise_id, body.session_id)
    found = exercise_solution(row)
    best = evaluator.evaluate(reconstruct(row["initial_fen"], json.loads(row["history"])), nodes=80000)
    with database() as con:
        con.execute("BEGIN IMMEDIATE")
        session = active_session(con, exercise_id, body.session_id)
        con.execute("UPDATE puzzle_sessions SET solution=COALESCE(solution,?) WHERE id=?", (json.dumps(found) if found else None, body.session_id))
        if not session["guesses"]:
            con.execute("INSERT INTO attempts(exercise_id,move,success,assisted,created_at,session_id,is_first,exposure) VALUES(?,?,0,1,?,?,1,?)",
                        (exercise_id, "reveal", now(), body.session_id, session["exposure"]))
        due = find_exercise(con, exercise_id)["due_at"]
        training_schedule.record(con,"puzzle",find_exercise(con,exercise_id),session,False,True,now())
        due = find_exercise(con,exercise_id)["due_at"]
        con.execute("UPDATE puzzle_sessions SET status='revealed',hints=hints+1 WHERE id=?", (body.session_id,))
    # The classified solution comes with it: why the move works, without a questionnaire first.
    return {"success": False, "assisted": True, "best": best, "actual": None, "loss": None, "dueAt": due, "solution": found,
            "version": session["guesses"], "closed": True, "message": "Soluzione mostrata. Riprova dopo una pausa per verificare cosa ricordi."}


@app.post("/api/exercises/{exercise_id}/practice")
def practice(exercise_id: str, body: PracticeInput):
    """Free retry from the start once the session is closed: same criterion as an attempt, nothing is recorded."""
    with database() as con:
        row = dict(find_exercise(con, exercise_id))
        session = con.execute("SELECT status FROM puzzle_sessions WHERE id=? AND exercise_id=?", (body.session_id, exercise_id)).fetchone()
    if session is None or session["status"] == "active":
        raise HTTPException(409, "La pratica libera si apre dopo aver chiuso il puzzle")
    board = reconstruct(row["initial_fen"], json.loads(row["history"]))
    move = chess.Move.from_uci(body.move)
    if move not in board.legal_moves:
        raise HTTPException(422, "Mossa non legale")
    best, actual, loss = evaluator.compare(board, move, nodes=80000)
    with database() as con:
        known = puzzle_history.accepted_before(con, exercise_id, body.move)
    success = known or mistakes.judge(board, move, best, actual) or clarity.stands(board, best, actual)
    return {"success": success, "san": board.san(move), "actual": actual}


def puzzle_diagnosis_position(con, exercise_id, session_id):
    row = find_exercise(con, exercise_id)
    active_session(con, exercise_id, session_id)

    # Same criterion as an attempt.
    def accepts(board, move, evaluation, best):
        return mistakes.accepted(best, evaluation)
    tried = [r[0] for r in con.execute("SELECT move FROM attempts WHERE session_id=? AND success=0 AND move!='reveal' ORDER BY id", (session_id,))]
    return {'board': reconstruct(row["initial_fen"], json.loads(row["history"])), 'accepts': accepts, 'tried': tried}


diagnosis.register('puzzle', puzzle_diagnosis_position)


def repertoire_games(con):
    """The player's games from the standard start, newest first, as openings.repertoire wants them.
    Drills (preset openings), refutation games and snapshots are left out."""
    rows = con.execute("""SELECT * FROM games WHERE source NOT IN ('snapshot','drill','stockfish') AND initial_fen=?
                          ORDER BY created_at DESC""", (chess.STARTING_FEN,)).fetchall()
    result = []
    for r in rows:
        moves = json.loads(r['moves'])
        outcome = played_result(r)
        win = '1-0' if r['player_color'] == 'w' else '0-1'
        result.append({'id': r['id'], 'number': r['number'], 'title': r['title'], 'color': r['player_color'], 'moves': moves,
                       'opening': openings.classify(r['initial_fen'], moves), 'decisions': per_game('losses', r, lambda r: [{'ply': d['ply'], 'loss': d['loss']} for d in learning.decisions(r)]),
                       'score': None if outcome == '*' else 1 if outcome == win else 0.5 if outcome == '1/2-1/2' else 0})
    return result


def opening_exit_drill(f):
    return {"name": f"Fine della teoria: {f['family']}", "theme": "Piano dopo l’apertura",
            "goal": "La teoria finisce qui: scegli un piano coerente con l’apertura e controlla scacchi, catture e minacce."}


@app.get('/api/openings/repertoire')
def opening_repertoire():
    with database() as con:
        return openings.repertoire(repertoire_games(con))


@app.get("/api/drills")
def drill_catalog():
    with database() as con:
        history = [json.loads(r[0]) for r in con.execute("SELECT moves FROM games WHERE source IN ('maia','pgn')")]
        personal = con.execute("""SELECT e.*, g.title AS game_title, g.number AS game_number FROM exercises e JOIN games g ON g.id=e.game_id
                                  WHERE e.retired IS NULL ORDER BY e.due_at,e.loss DESC LIMIT 10""").fetchall()
    result = []
    for template in CATALOG:
        _, moves, fen = materialize(template)
        matches = sum(bool(moves) and h[:len(moves)] == moves for h in history)
        result.append({**{k: template[k] for k in ('id','name','kind','theme','goal')}, "fen": fen,
                       "color": template.get("color"), "reason": f"Presente in {matches} tue partite." if matches else "Posizione del catalogo iniziale."})
    with database() as con:
        families = openings.repertoire(repertoire_games(con))['families']
    for f in sorted([f for f in families if f['exit']], key=lambda f: (f['status'] != 'weak', -f['games']))[:3][::-1]:
        result.insert(0, {**opening_exit_drill(f), "id": "opening:" + f['exit']['gameId'], "kind": "personal",
                          "fen": f['exit']['fen'], "color": f['color'],
                          "reason": f"Apertura da curare: {f['games']} partite." if f['status'] == 'weak' else f"Una delle aperture che giochi di più: {f['games']} partite.",
                          "source": f"{training_schedule.numbered(f['exit']['title'], f['exit']['number'])} · fine della teoria"})
    for ex in personal:
        board = reconstruct(ex["initial_fen"], json.loads(ex["history"]))
        result.insert(0, {"id": "personal:" + ex["id"], "name": "Riparti da una tua decisione", "kind": "personal",
                          "theme": ex["theme"], "goal": "Trova una buona mossa e continua il piano contro Maia.",
                          "fen": board.fen(), "color": "w" if board.turn else "b", "reason": "Da un momento critico di una tua partita analizzata.",
                          "source": f"{training_schedule.numbered(ex['game_title'], ex['game_number'])} · mossa {board.fullmove_number}"})
    return result


@app.get("/api/conversions")
def conversions():
    with database() as con:
        return conversion.catalog(con, played_result)


@app.post("/api/drills/{template_id}/start")
def start_drill(template_id: str, body: DrillInput):
    if template_id.startswith("opening:"):
        with database() as con:
            row = find_game(con, template_id.removeprefix("opening:"))
        opening = openings.classify(row["initial_fen"], json.loads(row["moves"]))
        if not opening:
            raise HTTPException(404, "Apertura non riconosciuta")
        initial, moves = row["initial_fen"], json.loads(row["moves"])[:opening["bookPlies"]]
        template = {**opening_exit_drill({'family': openings.family(opening['name'])}), "color": row["player_color"]}
    elif template_id.startswith("line:"):
        line = opening_lines.LINE.get(template_id.removeprefix("line:"))
        if line is None:
            raise HTTPException(404, "Linea non trovata")
        initial, moves = chess.STARTING_FEN, line["moves"]
        template = {"name": f"{opening_lines.FAMILY[line['family']]['name']}: {line['name']}", "theme": "Dopo la linea di teoria",
                    "goal": "La linea finisce qui: continua con un piano coerente con l’apertura e controlla scacchi, catture e minacce."}
    elif template_id.startswith(conversion.PREFIX):
        with database() as con:
            row = find_game(con, template_id.removeprefix(conversion.PREFIX))
        point = conversion.turning_point(row) if row["source"] == "maia" else None
        if point is None:
            raise HTTPException(404, "In questa partita non c’è un vantaggio da convertire")
        initial, moves = row["initial_fen"], json.loads(row["moves"])[:point["ply"]]
        template = {"name": f"Converti il vantaggio · partita #{row['number']}", "theme": "Converti il vantaggio", "color": row["player_color"],
                    "goal": "Qui stavi vincendo e la vittoria è sfuggita: portala a casa. A ogni mossa chiediti prima che cosa minaccia Maia."}
        # The same opponent as in the game, to the end: the point is winning, not a number of moves.
        body = body.model_copy(update={"elo": row["elo"], "target": 0})
    elif template_id.startswith("personal:"):
        with database() as con:
            ex = find_exercise(con, template_id.removeprefix("personal:"))
            initial, moves = ex["initial_fen"], json.loads(ex["history"])
            board = reconstruct(initial, moves)
            template = {"name": "Drill dalla tua partita", "theme": ex["theme"], "goal": "Scegli una buona mossa e continua il piano contro Maia.", "color": "w" if board.turn else "b"}
    else:
        template = next((t for t in CATALOG if t["id"] == template_id), None)
        if template is None:
            raise HTTPException(404, "Drill non trovato")
        initial, moves, _ = materialize(template)
    game_id = str(uuid.uuid4())
    with database() as con:
        con.execute("INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source) VALUES(?,?,?,?,?,?,?,?,?,?)", (game_id, initial, json.dumps(moves), template.get("color", body.color), body.elo,
                    template["name"], now(), None, None, "drill"))
        con.execute("INSERT INTO drill_sessions VALUES(?,?,?,?,?,?,?)", (game_id, template_id, template["name"], template["theme"], template["goal"], len(moves), body.target))
    return get_game(game_id)


def drill_done(session, count):
    return session["target"] > 0 and count >= session["target"]


class DrillTarget(BaseModel):
    version: int = Field(ge=0, le=600)
    revision: int = Field(ge=0)
    # 0 extends the drill with no limit; the current number of decisions ends it now.
    target: int = Field(ge=0, le=200)


@app.post("/api/games/{game_id}/drill/target")
def drill_target(game_id: str, body: DrillTarget):
    with database() as con:
        con.execute("BEGIN IMMEDIATE")
        row = find_game(con, game_id)
        session = con.execute("SELECT * FROM drill_sessions WHERE game_id=?", (game_id,)).fetchone()
        moves = json.loads(row["moves"])
        if session is None:
            raise HTTPException(404, "Drill non trovato")
        if len(moves) != body.version or row["revision"] != body.revision:
            raise HTTPException(409, "La posizione è cambiata: ricarica il drill")
        count = decisions_played(row["initial_fen"], moves, session["start_ply"], row["player_color"])
        if body.target and body.target < max(1, count):
            raise HTTPException(422, "Il drill ha già più decisioni di così")
        con.execute("UPDATE drill_sessions SET target=? WHERE game_id=?", (body.target, game_id))
        snapshot = dict(row)
    if body.target and count >= body.target:
        queue_analysis(snapshot, automatic=True)
    return get_game(game_id)


def decision_kinds(row):
    """The flagged decisions of a game: (position and move, tactical or positional kind)."""
    found = []
    for d in load_analysis(row['analysis']).get('decisions', []):
        if flagged(d):
            saved = d.get('insight')
            current = saved if saved and saved.get('version') == insights.VERSION else insights.compare(d['fen'], d['played'], d['best'], d['actual'], d.get('stockfishCandidates'))
            found.append(((d['fen'], d['played']), current['kind']))
    return found


@app.get("/api/profile")
def profile():
    with database() as con:
        game_count = con.execute("SELECT count(*) FROM games WHERE source!='snapshot'").fetchone()[0]
        attempts_count = con.execute("SELECT count(*) FROM attempts").fetchone()[0]
        unaided = con.execute("SELECT count(*) FROM attempts WHERE success=1 AND assisted=0 AND is_first=1 AND exposure IN ('new','review')").fetchone()[0]
        independent = con.execute("SELECT count(*) FROM attempts WHERE assisted=0 AND is_first=1 AND exposure IN ('new','review')").fetchone()[0]
        listed, waiting, postponed = listed_exercises(con, now())
        due = sum(r['due_at'] <= now() for r in listed)
        themes = [dict(r) for r in con.execute("SELECT theme,count(*) AS examples FROM exercises WHERE retired IS NOT 'duplicate' GROUP BY theme ORDER BY examples DESC")]
        domains = {key:0 for key in ('tactical','positional','mixed','unclear')}
        seen = set()
        for row in con.execute("SELECT * FROM games WHERE analysis IS NOT NULL AND source NOT IN ('snapshot','stockfish')"):
            for identity, kind in per_game('kinds', row, decision_kinds):
                if identity in seen:continue
                seen.add(identity)
                if kind in domains:domains[kind]+=1
    return {"games": game_count, "attempts": attempts_count, "independentAttempts": independent, "unaidedSuccesses": unaided, "due": due, "newWaiting": waiting, "reviewsPostponed": postponed,
            "themes": themes, "domains": [{'kind':key,'label':insights.LABELS[key],'examples':value} for key,value in domains.items()], "confidence": "Dati raccolti finora"}


@app.get('/api/tutor/status')
def tutor_status():
    try:
        key, model = tutor.configuration()
    except tutor.TutorError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    return {'configured': bool(key), 'provider': 'DeepSeek', 'model': model}


@app.get('/api/games/{game_id}/tutor')
def saved_tutor(game_id: str):
    with database() as con:
        row = find_game(con, game_id)
        if not row['analysis'] or row['analysis_version'] != len(json.loads(row['moves'])):
            return None
        fingerprint = hashlib.sha256(row['analysis'].encode()).hexdigest()
        review = con.execute('SELECT response FROM tutor_reviews WHERE game_id=? AND analysis_hash=? ORDER BY created_at DESC LIMIT 1', (game_id, fingerprint)).fetchone()
    return {**json.loads(review['response']), 'cached': True} if review else None


@app.post('/api/games/{game_id}/tutor')
def request_tutor(game_id: str, body: TutorInput):
    if not tutor_lock.acquire(blocking=False):
        raise HTTPException(429, 'Il tutor sta preparando una risposta. Attendi prima di richiederne un’altra.')
    try:
        key, model = tutor.configuration()
        if not key:
            raise tutor.TutorError('DeepSeek non è configurato sul server.', 503)
        with database() as con:
            row = dict(find_game(con, game_id))
            if body.version != len(json.loads(row['moves'])) or row['analysis_version'] != body.version or not row['analysis']:
                raise HTTPException(409, 'Completa l’analisi Stockfish della versione attuale prima di chiedere al tutor.')
            analysis = load_analysis(row['analysis'])
            decisions = sorted(analysis['decisions'], key=lambda d: -severity(d))[:3]
            for d in decisions:
                d['insight'] = insights.compare(d['fen'],d['played'],d['best'],d['actual'],d.get('stockfishCandidates'))
            if not decisions:
                raise HTTPException(422, 'Non ci sono decisioni analizzate da discutere.')
            selected_plies = {d['ply'] for d in decisions}
            exercise_rows = [dict(r) for r in con.execute('SELECT e.id,s.ply,e.theme,e.due_at FROM exercise_sources s JOIN exercises e ON e.id=s.exercise_id WHERE s.game_id=?', (game_id,)) if r['ply'] in selected_plies]
            decision_summary = learning.game_quality(con, row)
            judgments = [learning.public_judgment(r) for r in con.execute(
                'SELECT * FROM position_judgments WHERE game_id=? AND answer IS NOT NULL', (game_id,)) if r['ply'] in selected_plies]
        stats = profile()
        exercise_context = [{'id': e['id'], 'ply': e['ply'], 'theme': e['theme'], 'dueAt': e['due_at']} for e in exercise_rows]
        drills = [{'id': t['id'], 'name': t['name'], 'goal': t['goal']} for t in CATALOG]
        drills += [{'id': 'personal:' + e['id'], 'name': 'Continua dalla tua decisione', 'goal': e['theme']} for e in exercise_rows]
        context = {'playerColor': row['player_color'], 'referenceElo': row['elo'], 'source': row['source'],
                   'engine': analysis['engine'], 'analysisNote': analysis['note'], 'analyzedDecisions': len(analysis['decisions']),
                   'decisions': decisions, 'decisionQuality': decision_summary, 'positionJudgments': judgments,
                   'reflection': body.reflection.strip(), 'exercises': exercise_context, 'drills': drills,
                   'practice': {k: stats[k] for k in ('games', 'attempts', 'independentAttempts', 'unaidedSuccesses', 'due', 'themes','domains')}}
        fingerprint = hashlib.sha256(row['analysis'].encode()).hexdigest()
        cache_key = hashlib.sha256(json.dumps([tutor.PROMPT_VERSION, game_id, fingerprint, model, context], sort_keys=True).encode()).hexdigest()
        with database() as con:
            cached = con.execute('SELECT response FROM tutor_reviews WHERE cache_key=?', (cache_key,)).fetchone()
        if cached:
            return {**json.loads(cached['response']), 'cached': True}
        response = tutor.generate(context, model)
        response.update({'gameId': game_id, 'version': body.version, 'createdAt': now(), 'reflection': body.reflection.strip(),
                         'evidence': [{'ply': d['ply'], 'playedSan': d['playedSan'], 'bestSan': d['best']['san'], 'theme': d['theme'], 'insight':insights.public(d['insight'])} for d in decisions],
                         'cached': False})
        # A concurrent move or re-analysis invalidates the coaching; never attach it to a newer state.
        with database() as con:
            con.execute('BEGIN IMMEDIATE')
            current = find_game(con, game_id)
            if current['analysis'] != row['analysis'] or current['moves'] != row['moves']:
                raise HTTPException(409, 'La partita è cambiata durante la risposta: rivedi la nuova analisi.')
            con.execute('INSERT OR IGNORE INTO tutor_reviews VALUES(?,?,?,?,?)', (cache_key, game_id, fingerprint, now(), json.dumps(response)))
        return response
    except tutor.TutorError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    finally:
        tutor_lock.release()


prevention.install(app, database, reconstruct, now)
maia_api.install(app)
mistakes.install(app, database, tutor_lock)
final_review.install(app, database, find_game, game_pgn, now, tutor_lock)
study.install(app, database, find_game, now, tutor_lock)
auth.install(app, ENV_PATH, lambda: DB_PATH.parent)
problems.install(app, database, lambda: DB_PATH.parent, now)
gaps.install(app, database, lambda: problems.open_store(DB_PATH.parent), solution_by_id, now)
piece_moves.install(app)
position_analysis.install(app)
visualization.install(app, database, now)
safety.install(app, database, now)
pressure.install(app, database, lambda: now())
serious.install(app, database, played_result)
daily.install(app, database, lambda: now(), played_result)
lessons.install(app, database, now)
def candidate_verdict(exercise_id, board, move):
    success, _, _, actual, _ = judge_try(exercise_id, board, move)
    return success, actual


candidates.install(app, database, find_exercise, lambda row: reconstruct(row["initial_fen"], json.loads(row["history"])),
                   candidate_verdict, solution_by_id, now)
notes.install(app, database, now, lambda con, exercise_id: exercise_code(con, exercise_id))
lessons.install_walks(app, database, now)
diagnosis.install(app, database, now)
# A move found in the guided path reaches the game only through the usual checks on version and revision.
alternatives.install(app, database, now, find_game, PLAYABLE,
                     lambda game_id, move, version, revision: make_move(game_id, MoveInput(move=move, version=version, actor='human', revision=revision)),
                     lambda: DB_PATH.parent / problems.PUZZLES_FILE)
training_schedule.PROVIDERS.append(alternatives.plan_rows)
opening_lines.install(app, database, now)
training_schedule.PROVIDERS.append(opening_lines.plan_rows)

DIST = ROOT / "web" / "dist"
@app.get('/api/training-guide')
def training_guide():
    return FileResponse(ROOT/'docs'/'training-guide.md',media_type='text/markdown',filename='SparringMate-tutorial-allenamento.md')

@app.get('/api/training-guide/html')
def training_guide_html(download: bool = False):
    return FileResponse(ROOT/'docs'/'training-guide.html', media_type='text/html',
                        filename='SparringMate-tutorial-allenamento.html' if download else None)

training_schedule.install(app,database,lambda:now())
pgn_import.install(app,import_game,ImportInput,database,find_game,queue_analysis)

if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="web")
