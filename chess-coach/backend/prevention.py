"""Personal blunder avoidance: absolute safety, independent of best-move matching."""
import hashlib
import json
import re
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import chess
from fastapi import HTTPException
from pydantic import BaseModel, Field

from .engine import SHORT_MATE, capped, evaluator, expected
from .maia import maia
from . import mistakes
from . import insights
from . import training_schedule
from . import diagnosis
from . import prevention_scope
from .reach import within

SAFE_CP = -100
# A blunder costs at least this much expected score (points out of 100, Lichess curve, as in «Valuta la posizione») against
# the best move: what is lost in points, not in pawns, so +8 to +7 is nothing and +0.50 to -1.80 is a blunder.
BLUNDER_DROP = 0.20
# Near the threshold the verdict is repeated with a deeper search.
DEEP_MARGIN = 0.03
# Not raised when the 20-point rule replaced the 2.00 gap (11 Nov 2026): positions already verified stay in the catalog.
RULE_VERSION = 1
RULE = ('Basta evitare il blunder della partita: è accettata ogni mossa diversa da quella giocata allora che non è a sua '
        'volta un blunder, cioè non perde 20 punti o più di punteggio atteso rispetto alla migliore (per esempio dal 55% '
        'al 35%) e non concede un matto forzato. Non è richiesta la migliore: vicino alla parità una mossa che perde '
        'anche 2,00 va bene, mentre con un vantaggio grande conta poco perdere qualche pedone. Un matto vale come +6,00 '
        '(o −6,00), come nel resto dell’app.')


# «Alla portata»: a blunder is a lapse (abbaglio), not a skill gap, when humans of the player's level rarely play it
# and the refutation is elementary or easy for the opponent to find. Maia gives the human side, Stockfish the line.
REACH_VERSION = 2  # 2: at the player's rating (as in Problemi), no longer at the level of the bot of the game
TYPICAL_PROBABILITY = 0.25  # Maia plays the blunder at least this often: an error typical of the level.
OBVIOUS_REPLY = 0.20  # Maia, for the opponent at the same level, finds the refutation at least this often.
ELEMENTARY_PLIES = 4  # Plies after the blunder in which the loss must become concrete.
ELEMENTARY_MATERIAL = 2  # Net material, in pawns, lost within those plies.
# While the blunder of the game comes back in one of the last HABIT_SESSIONS sessions, a solved position returns
# within a day at most (review stage HABIT_STAGE), as a persistent puzzle does.
HABIT_SESSIONS = 3
HABIT_STAGE = 2
ROME = ZoneInfo('Europe/Rome')
VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
REACH_RULE = ('Sono un abbaglio i blunder che Maia, al tuo livello (il rating dei Problemi), gioca meno del 25% delle volte e la cui '
              'confutazione è elementare (matto in 1–2 o almeno 2 pedoni di materiale persi entro 4 semimosse) '
              'oppure viene trovata da Maia per l’avversario almeno il 20% delle volte.')


def balance(board, color):
    return sum(VALUES.get(p.piece_type, 0) * (1 if p.color == color else -1) for p in board.piece_map().values())


def elementary(board, actual):
    """The refutation needs no deep calculation: a short mate, or material gone within a few plies of the line."""
    if actual['mate'] is not None and actual['mate'] < 0 and -actual['mate'] <= SHORT_MATE:
        return True
    line, after, color = actual.get('pv') or [], board.copy(stack=False), board.turn
    start = balance(after, color)
    for uci in line[:1 + ELEMENTARY_PLIES]:
        move = chess.Move.from_uci(uci)
        if move not in after.legal_moves:
            break
        after.push(move)
    return after.is_checkmate() or balance(after, color) <= start - ELEMENTARY_MATERIAL


def assess_reach(items):
    """items: (board before the blunder, blunder uci, Stockfish line after it, level). One verdict per item, None without evidence."""
    if not maia.available():
        return [None] * len(items)
    requests, plan = [], []
    for board, move, actual, level in items:
        line = actual.get('pv') or []
        if len(line) < 2 or line[0] != move:
            plan.append(None)
            continue
        after = board.copy(stack=False)
        after.push_uci(move)
        plan.append(len(requests))
        requests += [(board.fen(), level, level), (after.fen(), level, level)]
    predictions = maia.predict_many(requests)
    verdicts = []
    for (board, move, actual, level), index in zip(items, plan):
        if index is None:
            verdicts.append(None)
            continue
        probability = lambda prediction, uci: next((m['probability'] for m in prediction['moves'] if m['uci'] == uci), 0.0)
        typical = probability(predictions[index], move)
        reply = actual['pv'][1]
        found = probability(predictions[index + 1], reply)
        simple = elementary(board, actual)
        status = 'typical' if typical >= TYPICAL_PROBABILITY else 'lapse' if simple or found >= OBVIOUS_REPLY else 'complex'
        verdicts.append({'version': REACH_VERSION, 'status': status, 'level': level, 'blunderProbability': round(typical, 4),
                         'reply': reply, 'replyProbability': round(found, 4), 'elementary': simple})
    return verdicts


def safe(value):
    return value['mate'] > 0 if value['mate'] is not None else value['cp'] >= SAFE_CP


def score(value):
    # On the capped outcome scale (engine.capped): a mate counts as ±6.00, so giving up a mate for a won ending is no blunder.
    return expected({'cp': capped(value), 'mate': None})


def drop(best, actual):
    """Expected score, out of 1, that the move gives up against the best one."""
    return score(best) - score(actual)


def blunder(best, actual):
    """A forced mate against, or a loss of at least BLUNDER_DROP of expected score."""
    if actual['mate'] is not None and actual['mate'] < 0:
        return not (best['mate'] is not None and best['mate'] < 0)
    return drop(best, actual) >= BLUNDER_DROP


def accepted(best, actual, original=False):
    """The answer avoids the game's blunder: it is not the game move and is not a blunder itself."""
    return not original and not blunder(best, actual)


def eligible(best, actual):
    """A blunder from a position that was not already lost (the best move keeps at least -1.00)."""
    return safe(best) and blunder(best, actual)


def check(board, move):
    best, actual, _ = evaluator.compare(board, move, nodes=300000)
    near_drop = abs(drop(best, actual) - BLUNDER_DROP) <= DEEP_MARGIN
    if near_drop or (best['mate'] is None and abs(best['cp'] - SAFE_CP) <= 50):
        best, actual, _ = evaluator.compare(board, move, nodes=1200000)
    return best, actual


def scope_of(board, original):
    """How many moves hold, the opponent's threat and what the holding moves do (prevention_scope), judged as attempts are."""
    near = lambda best, actual: abs(drop(best, actual) - BLUNDER_DROP) <= prevention_scope.RECHECK_MARGIN
    return prevention_scope.survey(board, original, accepted, near, lambda move: accepted(*check(board, move)))


# Each listed position is verified and surveyed once, ahead of time, by a background thread (prepare_pending); opening one
# not yet prepared does the same work on the spot. Searches start only after PREPARE_IDLE seconds without API requests,
# so training and game analysis keep Stockfish to themselves.
PREPARE_IDLE = 60
PREPARE_POLL = 10
activity = [time.monotonic()]
position_locks = {}
locks_guard = threading.Lock()
failed = set()


def code_of(game_number, board):
    """Visible name of a position, as for puzzles (main.puzzle_code): game number, move number and side to move, '88-13B'."""
    return None if game_number is None else f"{game_number}-{board.fullmove_number}{'B' if board.turn else 'N'}"


def touch():
    activity[0] = time.monotonic()


def prepare(database, reconstruct, position_id):
    """The stored scope, after verifying and surveying now what is missing or outdated. None when the position is excluded."""
    with locks_guard:
        lock = position_locks.setdefault(position_id, threading.Lock())
    # One search per position: a session opened while the background thread prepares it waits for that result.
    with lock:
        with database() as con:
            row = con.execute('SELECT * FROM prevention_positions WHERE id=?', (position_id,)).fetchone()
        if row is None or not row['enabled']:
            return None
        board = reconstruct(row['initial_fen'], json.loads(row['history']))
        verification = json.loads(row['verification']) if row['verification'] else None
        if not verification or verification.get('ruleVersion') != RULE_VERSION:
            best, actual = check(board, chess.Move.from_uci(row['original_move']))
            verification = {'best': best, 'actual': actual, 'ruleVersion': RULE_VERSION, 'engine': evaluator.name}
            valid = eligible(best, actual)
            with database() as con:
                con.execute('UPDATE prevention_positions SET verification=?,enabled=? WHERE id=?',
                            (json.dumps(verification), int(valid), position_id))
            if not valid:
                return None
        scope = json.loads(row['scope']) if row['scope'] else None
        if not scope or scope.get('version') != prevention_scope.VERSION:
            scope = scope_of(board, row['original_move'])
            with database() as con:
                con.execute('UPDATE prevention_positions SET scope=? WHERE id=?', (json.dumps(scope), position_id))
        return scope


def unprepared(con):
    """Listed positions whose verification or scope is missing or outdated, the soonest due first."""
    return [r[0] for r in con.execute("""SELECT p.id FROM prevention_positions p WHERE """+training_schedule.PREVENTION_LISTED.format('p.')+"""
        AND (p.verification IS NULL OR json_extract(p.verification,'$.ruleVersion') IS NOT ?
             OR p.scope IS NULL OR json_extract(p.scope,'$.version') IS NOT ?) ORDER BY p.due_at, p.id""",
        (RULE_VERSION, prevention_scope.VERSION))]


def prepare_next(database, reconstruct):
    """Prepare one pending position, skipping those that already failed in this run; its id, or None when none is left."""
    with database() as con:
        position_id = next((i for i in unprepared(con) if i not in failed), None)
    if position_id is None:
        return None
    try:
        prepare(database, reconstruct, position_id)
    except Exception as exc:
        failed.add(position_id)
        print(f'Blunder prevention: preparazione di {position_id} non riuscita: {exc}', flush=True)
    return position_id


def prepare_pending(database, reconstruct, stop, idle=PREPARE_IDLE, poll=PREPARE_POLL):
    """Background loop: one position at a time, only while the app has been idle for `idle` seconds."""
    while not stop.wait(poll):
        while not stop.is_set() and time.monotonic() - activity[0] >= idle and prepare_next(database, reconstruct):
            pass


def init_schema(con):
    con.executescript('''
    CREATE TABLE IF NOT EXISTS prevention_positions(
      id TEXT PRIMARY KEY, game_id TEXT NOT NULL REFERENCES games(id), ply INTEGER NOT NULL,
      initial_fen TEXT NOT NULL, history TEXT NOT NULL, original_move TEXT NOT NULL,
      due_at TEXT NOT NULL, streak INTEGER NOT NULL DEFAULT 0,
      enabled INTEGER NOT NULL DEFAULT 1, verification TEXT);
    CREATE TABLE IF NOT EXISTS prevention_sessions(
      id TEXT PRIMARY KEY, position_id TEXT NOT NULL REFERENCES prevention_positions(id),
      created_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active', guesses INTEGER NOT NULL DEFAULT 0,
      exposure TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS prevention_attempts(
      id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL REFERENCES prevention_sessions(id),
      move TEXT NOT NULL, success INTEGER NOT NULL, assisted INTEGER NOT NULL,
      is_first INTEGER NOT NULL, created_at TEXT NOT NULL);
    ''')
    columns = {r[1] for r in con.execute('PRAGMA table_info(prevention_positions)')}
    for name in ('last_shown_at', 'reach', 'reach_status', 'scope'):
        if name not in columns:
            con.execute(f'ALTER TABLE prevention_positions ADD COLUMN {name} TEXT')
    if 'hard' not in columns:
        con.execute('ALTER TABLE prevention_positions ADD COLUMN hard INTEGER NOT NULL DEFAULT 0')


def seed_game(con, row, analysis, timestamp, reach=True):
    """Index the player's blunders; with reach, also judge new or outdated ones (see assess_reach) at the player's rating."""
    from . import problems
    level = problems.current_rating(con)[0]
    moves = json.loads(row['moves'])
    board = chess.Board(row['initial_fen'])
    decisions = {d['ply']: d for d in analysis.get('decisions', [])}
    pending = []
    for ply, uci in enumerate(moves):
        d = decisions.get(ply)
        # Derive ownership and position from the saved line, not from stale analysis flags.
        if (d and d.get('played') == uci and d.get('fen') == board.fen()
                and board.turn == (row['player_color'] == 'w') and board.legal_moves.count() > 1
                and eligible(d['best'], d['actual'])):
            history = json.dumps(moves[:ply])
            identity = json.dumps([row['initial_fen'], moves[:ply], uci])
            position_id = hashlib.sha256(identity.encode()).hexdigest()[:32]
            con.execute('''INSERT OR IGNORE INTO prevention_positions
              (id,game_id,ply,initial_fen,history,original_move,due_at) VALUES(?,?,?,?,?,?,?)''',
                        (position_id, row['id'], ply, row['initial_fen'], history, uci, timestamp))
            con.execute('UPDATE prevention_positions SET hard=? WHERE id=?', (int(not within(d)), position_id))
            stored = con.execute('SELECT reach FROM prevention_positions WHERE id=?', (position_id,)).fetchone()[0]
            if reach and (stored is None or json.loads(stored).get('version') != REACH_VERSION):
                pending.append((position_id, (board.copy(stack=False), uci, d['actual'], level)))
        board.push_uci(uci)
    for (position_id, _), verdict in zip(pending, assess_reach([item for _, item in pending])):
        if verdict:
            con.execute('UPDATE prevention_positions SET reach=?,reach_status=? WHERE id=?', (json.dumps(verdict), verdict['status'], position_id))


def backfill_reach(database, load_analysis):
    """Judge positions indexed before the reach rule (or by an older version), one game at a time."""
    with database() as con:
        ids = [r[0] for r in con.execute('''SELECT DISTINCT g.id FROM prevention_positions p JOIN games g ON g.id=p.game_id
            WHERE g.analysis IS NOT NULL AND (p.reach IS NULL OR json_extract(p.reach,'$.version')!=?)''', (REACH_VERSION,))]
    for game_id in ids:
        with database() as con:
            row = con.execute('SELECT * FROM games WHERE id=?', (game_id,)).fetchone()
            if row and row['analysis'] and row['analysis_version'] == len(json.loads(row['moves'])):
                seed_game(con, row, load_analysis(row['analysis']), row['created_at'])


class SessionBody(BaseModel):
    session_id: str = Field(min_length=1, max_length=50)
    version: int = Field(ge=0)


class AttemptBody(SessionBody):
    move: str = Field(pattern=r'^[a-h][1-8][a-h][1-8][qrbn]?$')


class PracticeBody(BaseModel):
    session_id: str = Field(min_length=1, max_length=50)
    move: str = Field(pattern=r'^[a-h][1-8][a-h][1-8][qrbn]?$')


def install(app, database, reconstruct, now):
    def find(con, position_id):
        row = con.execute('SELECT * FROM prevention_positions WHERE id=?', (position_id,)).fetchone()
        if row is None:
            raise HTTPException(404, 'Posizione non trovata')
        if not row['enabled']:
            raise HTTPException(409, 'Posizione esclusa dalla verifica: scegli la prossima.')
        return row

    def active(con, position_id, session_id, version=None):
        s = con.execute('SELECT * FROM prevention_sessions WHERE id=? AND position_id=?', (session_id, position_id)).fetchone()
        if s is None:
            raise HTTPException(404, 'Sessione non trovata')
        if s['status'] != 'active' or (version is not None and s['guesses'] != version):
            raise HTTPException(409, 'Tentativo già registrato. Riapri la posizione per continuare.')
        return s

    def board_for(row):
        return reconstruct(row['initial_fen'], json.loads(row['history']))

    def explanation(row, verification):
        board = board_for(row)
        return {'move': row['original_move'], 'san': board.san(chess.Move.from_uci(row['original_move'])),
                'evaluation': verification['actual']}

    def diagnosis_position(con, position_id, session_id):
        row = find(con, position_id)
        active(con, position_id, session_id)
        tried = [r[0] for r in con.execute('SELECT move FROM prevention_attempts WHERE session_id=? AND success=0 AND assisted=0 ORDER BY id', (session_id,))]
        return {'board': board_for(row), 'accepts': lambda board, move, evaluation, best: accepted(best, evaluation, move.uci() == row['original_move']), 'tried': tried}

    diagnosis.register('prevention', diagnosis_position)

    def view(row):
        board = board_for(row)
        return {'id': row['id'], 'gameId': row['game_id'], 'title': row['title'], 'ply': row['ply'], 'code': code_of(row['game_number'], board),
                'gameCreatedAt': row['game_created_at'], 'gameNumber': row['game_number'],
                'fen': board.fen(), 'turn': 'w' if board.turn else 'b', 'moveNumber': board.fullmove_number,
                'legalMoves': [m.uci() for m in board.legal_moves], 'dueAt': row['due_at'], 'streak': row['streak']}

    @app.get('/api/prevention/code/{code}')
    def by_code(code: str):
        """Any enabled position, listed or not, from its code ('#88-13B', 'BLUNDER #88-13b')."""
        match = re.fullmatch(r'(?:BLUNDER|PUZZLE)?\s*#?\s*(\d+)\s*-\s*(\d+)\s*([BNW])', code.strip().upper())
        if match is None:
            raise HTTPException(422, 'Codice non valido: scrivi per esempio #88-13B (partita, mossa, B o N).')
        wanted = f"{match[1]}-{match[2]}{'B' if match[3] in 'BW' else 'N'}"
        with database() as con:
            rows = con.execute('''SELECT p.*,g.title,g.number AS game_number,g.created_at AS game_created_at FROM prevention_positions p
                JOIN games g ON g.id=p.game_id WHERE g.number=? AND p.enabled=1''', (int(match[1]),)).fetchall()
        row = next((r for r in rows if code_of(r['game_number'], board_for(r)) == wanted), None)
        if row is None:
            raise HTTPException(404, f'Nessuna posizione di Blunder prevention con codice #{wanted}.')
        return view(row)

    @app.get('/api/prevention')
    def catalog():
        with database() as con:
            rows = con.execute('''SELECT p.*,g.title,g.number AS game_number,g.created_at AS game_created_at FROM prevention_positions p JOIN games g ON g.id=p.game_id
                WHERE '''+training_schedule.PREVENTION_LISTED.format('p.')+'''
                ORDER BY p.due_at<=? DESC, p.last_shown_at IS NOT NULL, p.last_shown_at, p.due_at, p.id''', (now(),)).fetchall()
            items = [view(row) for row in rows]
            stats = con.execute('''SELECT count(*) AS firstAttempts,coalesce(sum(a.success),0) AS firstSuccesses
                FROM prevention_attempts a JOIN prevention_sessions s ON s.id=a.session_id
                WHERE a.is_first=1 AND a.assisted=0 AND s.exposure IN ('new','review')''').fetchone()
            analyzed = con.execute('SELECT count(*) FROM games WHERE analysis IS NOT NULL').fetchone()[0]
            counts = dict(con.execute("SELECT coalesce(reach_status,'pending'),count(*) FROM prevention_positions WHERE enabled=1 GROUP BY 1").fetchall())
        # Lapses left to the Puzzle rotation (training_schedule.PREVENTION_LISTED), named in the catalog note.
        in_puzzles = counts.get('lapse', 0) + counts.get('pending', 0) - len(rows)
        return {'positions': items, 'stats': dict(stats), 'analyzedGames': analyzed,
                'reach': {'lapse': counts.get('lapse', 0), 'typical': counts.get('typical', 0), 'complex': counts.get('complex', 0),
                          'pending': counts.get('pending', 0), 'inPuzzles': in_puzzles, 'available': maia.available(), 'description': REACH_RULE},
                'rule': {'safeCp': SAFE_CP, 'blunderDrop': round(BLUNDER_DROP * 100), 'description': RULE}}

    @app.post('/api/prevention/{position_id}/sessions')
    def session(position_id: str):
        with database() as con:
            find(con, position_id)
        scope = prepare(database, reconstruct, position_id)
        if scope is None:
            return {'excluded': True, 'message': 'Il controllo approfondito non conferma un blunder evitabile: questa posizione è stata esclusa.'}
        with database() as con:
            con.execute('BEGIN IMMEDIATE')
            row = find(con, position_id)
            # Due positions rotate in the catalog: opening one sends it behind those not yet shown.
            con.execute('UPDATE prevention_positions SET last_shown_at=? WHERE id=?', (now(), position_id))
            previous = con.execute("SELECT * FROM prevention_sessions WHERE position_id=? AND status='active'", (position_id,)).fetchone()
            if previous:
                return {'id': previous['id'], 'version': previous['guesses'], 'exposure': previous['exposure'],
                        'scope': prevention_scope.public(scope, failures(con, previous['id']))}
            seen = con.execute('SELECT 1 FROM prevention_sessions WHERE position_id=? LIMIT 1', (position_id,)).fetchone()
            exposure = 'practice' if not training_schedule.eligible(con,'prevention',position_id,now()) else 'new' if not seen else 'review' if row['due_at'] <= now() else 'practice'
            sid = str(uuid.uuid4())
            con.execute('INSERT INTO prevention_sessions(id,position_id,created_at,exposure) VALUES(?,?,?,?)', (sid, position_id, now(), exposure))
        return {'id': sid, 'version': 0, 'exposure': exposure, 'scope': prevention_scope.public(scope, 0)}

    def failures(con, session_id):
        return con.execute('SELECT count(*) FROM prevention_attempts WHERE session_id=? AND success=0 AND assisted=0', (session_id,)).fetchone()[0]

    def habit(con, position_id, session_id):
        """Earlier sessions in which the blunder of the game was played again: count and last time, or None."""
        earlier = con.execute('''SELECT s.id, a.created_at FROM prevention_attempts a JOIN prevention_sessions s ON s.id=a.session_id
            JOIN prevention_positions p ON p.id=s.position_id WHERE s.position_id=? AND a.move=p.original_move AND s.id!=?
            ORDER BY a.id''', (position_id, session_id)).fetchall()
        return {'sessions': len({r[0] for r in earlier}), 'at': earlier[-1][1]} if earlier else None

    def persistent(con, position_id):
        """The blunder of the game came back in one of the last sessions: the position returns within a day."""
        return con.execute('''SELECT 1 FROM prevention_attempts a JOIN prevention_positions p ON a.move=p.original_move
            WHERE p.id=? AND a.session_id IN (SELECT id FROM prevention_sessions WHERE position_id=? AND guesses>0
            ORDER BY created_at DESC LIMIT ?) LIMIT 1''', (position_id, position_id, HABIT_SESSIONS)).fetchone() is not None

    def finish(con, row, body, move, success, assisted):
        s = active(con, row['id'], body.session_id, body.version)
        first = s['guesses'] == 0
        cap = HABIT_STAGE if move == row['original_move'] or persistent(con, row['id']) else None
        promoted=training_schedule.record(con,'prevention',row,s,success,assisted,now(),cap)
        inserted = con.execute('INSERT INTO prevention_attempts(session_id,move,success,assisted,is_first,created_at) VALUES(?,?,?,?,?,?)',
                    (body.session_id, move, int(success), int(assisted), int(first), now()))
        closed = success or assisted
        con.execute('UPDATE prevention_sessions SET guesses=guesses+1,status=? WHERE id=?',
                    ('revealed' if assisted else 'complete' if success else 'active', body.session_id))
        return {'scheduled':promoted,'dueAt':find(con,row['id'])['due_at'],'attemptId': inserted.lastrowid, 'closed': closed, 'version': s['guesses'] + 1, 'firstTry': first and s['exposure'] != 'practice' and not assisted}

    @app.post('/api/prevention/{position_id}/practice')
    def practice(position_id: str, body: PracticeBody):
        """Free retry from the start once the session is closed: same criterion as an attempt, nothing is recorded."""
        with database() as con:
            row = dict(find(con, position_id))
            s = con.execute('SELECT status FROM prevention_sessions WHERE id=? AND position_id=?', (body.session_id, position_id)).fetchone()
        if s is None or s['status'] == 'active':
            raise HTTPException(409, 'La pratica libera si apre dopo aver chiuso la posizione')
        board = board_for(row)
        move = chess.Move.from_uci(body.move)
        if move not in board.legal_moves:
            raise HTTPException(422, 'Mossa non legale')
        best, actual = check(board, move)
        return {'success': accepted(best, actual, body.move == row['original_move']), 'san': board.san(move), 'actual': actual}

    @app.post('/api/prevention/{position_id}/attempts')
    def attempt(position_id: str, body: AttemptBody):
        with database() as con:
            row = dict(find(con, position_id))
            active(con, position_id, body.session_id, body.version)
        board = board_for(row)
        move = chess.Move.from_uci(body.move)
        if move not in board.legal_moves:
            raise HTTPException(422, 'Mossa non legale')
        best, actual = check(board, move)
        original = body.move == row['original_move']
        success = accepted(best, actual, original)
        with database() as con:
            con.execute('BEGIN IMMEDIATE')
            current = find(con, position_id)
            again = habit(con, position_id, body.session_id) if original else None
            result = finish(con, current, body, body.move, success, False)
            if not success:
                mistakes.record(con, 'prevention', position_id, result['attemptId'], board, move, best, actual, now())
            scope = prevention_scope.public(json.loads(current['scope']) if current['scope'] else None, failures(con, body.session_id))
        return {**result, 'scope': scope, 'success': success, 'assisted': False, 'move': body.move, 'san': board.san(move), 'actual': actual,
                'insight': insights.public(insights.compare(board.fen(),body.move,best,actual)),
                'example': best if success else None,
                'original': explanation(row, json.loads(row['verification'])) if success else None, 'habit': again,
                'message': ('Blunder evitato: non serve che sia la migliore.' if success else
                            'È di nuovo la mossa della partita: l’avevi già rigiocata il '
                            f'{datetime.fromisoformat(again["at"]).astimezone(ROME):%d/%m}. È un’abitudine, non una svista: '
                            'la posizione tornerà ogni giorno finché non la eviti. Cerca dove sta l’abbaglio.' if again else
                            'È la stessa mossa della partita: cerca dove sta l’abbaglio.' if original else
                            'Anche questa mossa è un blunder: secondo Stockfish perde almeno 20 punti di punteggio atteso rispetto alla migliore. Riprova.')}

    @app.post('/api/prevention/{position_id}/reveal')
    def reveal(position_id: str, body: SessionBody):
        with database() as con:
            con.execute('BEGIN IMMEDIATE')
            row = find(con, position_id)
            active(con, position_id, body.session_id, body.version)
            verification = json.loads(row['verification'])
            best = verification['best']
            result = finish(con, row, body, 'reveal', False, True)
        return {**result, 'success': False, 'assisted': True, 'move': best['pv'][0], 'san': best['san'][0],
                'actual': best, 'example': best, 'original': explanation(row, verification),
                'message': 'Ecco una mossa sicura. Non è l’unica necessariamente accettata. Questo tentativo è con aiuto.'}
