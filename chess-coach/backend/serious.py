"""«Partita seria»: a game against Maia with no help while it lasts, and a level proposed from its results.

The server refuses every aid on a running serious game, so hiding a button is never the only protection.
The level is replayed from the results at every request: nothing to keep in step with the games. See docs/partita-seria.md.
"""
import json

import chess
from fastapi import HTTPException

from . import learning

# The quick levels of Play; a serious game starts from START until its results say otherwise.
LADDER = [600, 800, 1100, 1400, 1700, 2000, 2300]
START = 800
# Points out of the last WINDOW games at a level that move the proposal up, or down when they are the opponent's.
WINDOW, NEEDED = 10, 7
# One move selection for all: results at a level compare only against the same opponent.
SELECTION = 'temperature-0.7-top-p-0.95'
# A game given up before both sides moved says nothing.
MIN_PLIES = 2


def init_schema(con):
    if 'serious' not in {r[1] for r in con.execute('PRAGMA table_info(games)')}:
        con.execute('ALTER TABLE games ADD COLUMN serious INTEGER NOT NULL DEFAULT 0')


def running(row):
    if not row['serious'] or row['termination']:
        return False
    board = chess.Board(row['initial_fen'])
    for uci in json.loads(row['moves']):
        board.push_uci(uci)
    return not board.is_game_over(claim_draw=True)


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


def summary(con, game_result):
    results, levels = [], {}
    for row in con.execute('SELECT * FROM games WHERE serious=1 ORDER BY created_at,number').fetchall():
        moves = json.loads(row['moves'])
        board = chess.Board(row['initial_fen'])
        for uci in moves:
            board.push_uci(uci)
        result = game_result(row, board)
        if result == '*' or len(moves) < MIN_PLIES:
            continue
        score = points(row, result)
        results.append((row['elo'], score))
        at = levels.setdefault(row['elo'], {'level': row['elo'], 'games': 0, 'wins': 0, 'draws': 0, 'losses': 0, 'analyzed': 0, 'errors': 0})
        at['games'] += 1
        at['wins' if score == 1 else 'losses' if score == 0 else 'draws'] += 1
        if row['analysis'] and row['analysis_version'] == len(moves):
            quality = learning.quality(learning.decisions(row))
            at['analyzed'] += 1
            at['errors'] += quality['errors'] + quality['missedMates']
    current = open_game(con)
    return {**propose(results), 'window': WINDOW, 'needed': NEEDED, 'ladder': LADDER,
            'open': {'id': current['id'], 'number': current['number'], 'elo': current['elo']} if current else None,
            'levels': sorted(levels.values(), key=lambda x: x['level'])}


def install(app, database, game_result):
    @app.get('/api/serious')
    def read_summary():
        with database() as con:
            return summary(con, game_result)
