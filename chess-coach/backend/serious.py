"""«Partita seria»: a game against Maia with no help while it lasts, and a level proposed from its results.

The server refuses every aid on a running serious game, so hiding a button is never the only protection.
The level is replayed from the results at every request: nothing to keep in step with the games. See docs/partita-seria.md.
"""
import json
from typing import Literal

import chess
from fastapi import HTTPException
from pydantic import BaseModel

from . import explain, learning, pressure, prevention, safety
from .engine import ERROR_CP, board_outcome, objective

# The quick levels of Play; a serious game starts from START until its results say otherwise.
LADDER = [600, 800, 1100, 1400, 1700, 2000, 2300]
START = 800
# Points out of the last WINDOW games at a level that move the proposal up, or down when they are the opponent's.
WINDOW, NEEDED = 10, 7
# One move selection for all: results at a level compare only against the same opponent.
SELECTION = 'temperature-0.7-top-p-0.95'
# A game given up before both sides moved says nothing.
MIN_PLIES = 2
# Why the decisive error happened, in the player's words, and the one question to carry into the next game.
RULES = {'threat': 'Che cosa fa la sua ultima mossa?', 'calculation': 'Dopo la mia mossa, quali scacchi e catture ha?',
         'alternative': 'Ho uno scacco o una cattura migliore?', 'plan': 'Quale mio pezzo lavora di meno?'}


def init_schema(con):
    if 'serious' not in {r[1] for r in con.execute('PRAGMA table_info(games)')}:
        con.execute('ALTER TABLE games ADD COLUMN serious INTEGER NOT NULL DEFAULT 0')
    if 'serious_cause' not in {r[1] for r in con.execute('PRAGMA table_info(games)')}:
        con.execute('ALTER TABLE games ADD COLUMN serious_cause TEXT')


def running(row):
    if not row['serious'] or row['termination']:
        return False
    board = chess.Board(row['initial_fen'])
    for uci in json.loads(row['moves']):
        board.push_uci(uci)
    return board_outcome(board) is None


def refuse_help(row):
    if running(row):
        raise HTTPException(409, 'Partita seria in corso: analisi e aiuti si aprono quando finisce')


def open_game(con):
    return next((r for r in con.execute('SELECT * FROM games WHERE serious=1 AND termination IS NULL ORDER BY created_at DESC') if running(r)), None)


def points(row, result):
    return .5 if result == '1/2-1/2' else float(result == ('1-0' if row['player_color'] == 'w' else '0-1'))


def propose(results):
    """`results`: (level, points) of the finished games, oldest first. Playing at another level restarts from there."""
    level, window, moved = START, [], None
    for elo, score in results:
        if elo != level:
            level, window = elo, []
        window, moved = (window + [score])[-WINDOW:], None
        higher, lower = next((x for x in LADDER if x > level), None), next((x for x in reversed(LADDER) if x < level), None)
        if sum(window) >= NEEDED and higher:
            level, window, moved = higher, [], 'up'
        elif len(window) - sum(window) >= NEEDED and lower:
            level, window, moved = lower, [], 'down'
    return {'level': level, 'points': sum(window), 'played': len(window), 'moved': moved}


def finished(con, result_of):
    """Finished serious games that count, oldest first, with their result."""
    for row in con.execute('SELECT * FROM games WHERE serious=1 ORDER BY created_at,number').fetchall():
        if len(json.loads(row['moves'])) >= MIN_PLIES and (result := result_of(row)) != '*':
            yield row, result


def decisive(row):
    """The error of the player that gave up the most, on the capped scale: a hard one (backend/reach.py) only when no error was
    within reach, also if that came in a lost position, because only there a reason can be given. None without errors."""
    errors = [d for d in learning.decisions(row) if d['loss'] >= ERROR_CP or d.get('missedMate')]
    if not errors:
        return None
    def weight(d):
        return not d.get('hard'), prevention.drop(d['best'], d['actual'])
    d = max(errors, key=weight)
    move, white, reply = chess.Move.from_uci(d['played']), row['player_color'] == 'w', d['actual']['pv'][1:2]
    after = safety.after_move(d['fen'], d['played'])
    return {'ply': d['ply'], 'label': explain.label(chess.Board(d['fen']), move), 'before': objective(d['best'], white), 'after': objective(d['actual'], white),
            'reply': after.san(chess.Move.from_uci(reply[0])) if reply else None,
            # What Play puts on the board while the reason is missing: the move just played and the answer to it.
            'fen': after.fen(), 'move': d['played'], 'replyMove': reply[0] if reply else None, 'color': row['player_color'],
            'mark': 'missedMate' if d.get('missedMate') else 'hard' if d.get('hard') else 'blunder' if d['loss'] >= 300 else 'error'}


def last_game(con, result_of):
    """The last finished game and its correction: 'analyzing', 'cause' (not won, the reason still to give) or 'done'."""
    row, result = next(reversed(list(finished(con, result_of))), (None, None))
    if row is None:
        return None
    analyzed = bool(row['analysis']) and row['analysis_version'] == len(json.loads(row['moves']))
    error = decisive(row) if analyzed and points(row, result) < 1 else None
    return {'id': row['id'], 'number': row['number'], 'createdAt': row['created_at'], 'error': error, 'cause': row['serious_cause'],
            'state': 'done' if points(row, result) == 1 or row['serious_cause'] or analyzed and not error else 'cause' if error else 'analyzing'}


def rule(con):
    row = con.execute('SELECT serious_cause FROM games WHERE serious=1 AND serious_cause IS NOT NULL ORDER BY created_at DESC LIMIT 1').fetchone()
    return row and RULES[row[0]]


def summary(con, result_of):
    results, levels = [], {}
    for row, result in finished(con, result_of):
        score = points(row, result)
        results.append((row['elo'], score))
        at = levels.setdefault(row['elo'], {'level': row['elo'], 'games': 0, 'wins': 0, 'draws': 0, 'losses': 0, 'analyzed': 0, 'errors': 0, 'overlooked': 0})
        at['games'] += 1
        at['wins' if score == 1 else 'losses' if score == 0 else 'draws'] += 1
        if row['analysis'] and row['analysis_version'] == len(json.loads(row['moves'])):
            decisions = learning.decisions(row)
            quality = learning.quality(decisions)
            at['analyzed'] += 1
            at['errors'] += quality['errors'] - quality['hardErrors'] + quality['missedMates']
            at['overlooked'] += pressure.overlooked(row, decisions)
    current = open_game(con)
    return {**propose(results), 'window': WINDOW, 'needed': NEEDED, 'ladder': LADDER, 'last': last_game(con, result_of), 'rule': rule(con),
            'open': {'id': current['id'], 'number': current['number'], 'elo': current['elo']} if current else None,
            'levels': sorted(levels.values(), key=lambda x: x['level'])}


def install(app, database, result_of):
    class CauseBody(BaseModel):
        cause: Literal['threat', 'calculation', 'alternative', 'plan']

    @app.get('/api/serious')
    def read_summary():
        with database() as con:
            return summary(con, result_of)

    @app.post('/api/games/{game_id}/cause')
    def save_cause(game_id: str, body: CauseBody):
        with database() as con:
            row = con.execute('SELECT * FROM games WHERE id=? AND serious=1', (game_id,)).fetchone()
            if row is None:
                raise HTTPException(404, 'Partita seria non trovata')
            refuse_help(row)
            con.execute('UPDATE games SET serious_cause=? WHERE id=?', (body.cause, game_id))
            return summary(con, result_of)
