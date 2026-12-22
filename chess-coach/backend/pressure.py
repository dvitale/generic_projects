"""«Cosa è cambiato?»: the opponent's last move in the player's games; tell which of one's pieces it newly bears on, or none.

Geometry decides, not an evaluation: a piece can be under pressure and still well defended (a rook joining its queen on the
file of a guarded pawn). That is the thing to notice before moving the guard away. See docs/cosa-e-cambiato.md.
"""
import json
import random
import uuid

import chess
from fastapi import HTTPException
from pydantic import BaseModel, Field

from . import explain, live_eval, prevention, safety
from .engine import load_analysis, objective

FIRST_PLY = 8  # As in «È sicura?»: the first moves are the same in every game.
MAX_TARGETS = 3  # More pieces than this make a counting exercise.
RECENT = 30
NAMES = {chess.PAWN: 'pedone', chess.KNIGHT: 'cavallo', chess.BISHOP: 'alfiere', chess.ROOK: 'torre', chess.QUEEN: 'donna', chess.KING: 're'}
_CACHE = {}  # game id -> (stamp, items): the stored analyses are large and rarely change.


def init_schema(con):
    con.execute('''CREATE TABLE IF NOT EXISTS pressure_checks(
      id TEXT PRIMARY KEY, created_at TEXT NOT NULL, game_id TEXT NOT NULL REFERENCES games(id), ply INTEGER NOT NULL,
      position TEXT NOT NULL, before_fen TEXT NOT NULL, move TEXT NOT NULL, targets TEXT NOT NULL,
      said TEXT, outcome TEXT, answered_at TEXT)''')


def bearing(board, color, square):
    """Squares of the pieces of `color` that attack `square`, also from behind another of their own line pieces."""
    found, occupied = 0, board.occupied
    while True:
        seen = int(board.attackers_mask(color, square, occupied)) & occupied
        if not seen & ~found:
            return chess.SquareSet(found)
        found |= seen
        occupied &= ~(seen & (board.queens | board.rooks | board.bishops))


def new_targets(before, move):
    """The pieces of the side to move after `move` that it newly bears on: {square: [attacking squares]}."""
    after = before.copy(stack=False)
    after.push(move)
    mover, found = before.turn, {}
    for square in chess.SquareSet(after.occupied_co[not mover] & ~after.kings):
        # The moved piece keeps its identity: bearing on the same target from another square is nothing new.
        old = {move.to_square if s == move.from_square else s for s in bearing(before, mover, square)}
        if new := [s for s in bearing(after, mover, square) if s not in old]:
            found[square] = new
    return found


def punished_on(decision, targets):
    """The blunder of the game was answered at once by a capture or a check on a piece the last move bore on."""
    if safety.kind(decision['fen'], decision['played'], decision['best'], decision['actual']) != 'danger':
        return False
    return chess.Move.from_uci(decision['actual']['pv'][1]).to_square in targets


def positions(row, decisions):
    """(decision, position before the opponent's last move, that move, its targets), the player not in check."""
    boards, board = [], chess.Board(row['initial_fen'])
    moves = json.loads(row['moves'])
    for uci in moves:
        boards.append(board.copy(stack=False))
        board.push_uci(uci)
    for d in decisions:
        if 1 <= d['ply'] < len(moves) and not chess.Board(d['fen']).is_check():
            before, move = boards[d['ply'] - 1], chess.Move.from_uci(moves[d['ply'] - 1])
            yield d, before, move, new_targets(before, move)


def overlooked(row, decisions):
    """Blunders of a game that the opponent's last move had announced this way."""
    return sum(punished_on(d, targets) for d, _, _, targets in positions(row, decisions))


def items_of(row):
    stamp = (row['revision'], row['analysis_version'], len(row['analysis']))
    found = _CACHE.get(row['id'])
    if found is None or found[0] != stamp:
        items = []
        asked = [d for d in load_analysis(row['analysis']).get('decisions', []) if d['ply'] >= FIRST_PLY and not d.get('forced')]
        for d, before, move, targets in positions(row, asked) if row['analysis_version'] == len(json.loads(row['moves'])) else ():
            if len(targets) <= MAX_TARGETS:
                what = 'none' if not targets else 'costly' if punished_on(d, targets) else 'some'
                items.append({'kind': what, 'game': row['id'], 'ply': d['ply'], 'fen': before.fen(), 'move': move.uci(),
                              'targets': sorted(chess.square_name(s) for s in targets),
                              'position': ' '.join(before.fen().split()[:4]) + ' ' + move.uci()})
        found = _CACHE[row['id']] = (stamp, items)
    return found[1]


def verdict(said, targets):
    if not targets:
        return 'false_alarm' if said else 'calm'
    return 'seen' if set(said) == set(targets) else 'partial' if set(said) & set(targets) else 'missed'


def right(outcome):
    return outcome in ('seen', 'calm')


def summary(con):
    done = [r[0] for r in con.execute('SELECT outcome FROM pressure_checks WHERE answered_at IS NOT NULL ORDER BY answered_at DESC LIMIT ?', (RECENT,))]
    count = {o: done.count(o) for o in ('seen', 'partial', 'missed', 'calm', 'false_alarm')}
    return {**count, 'answered': len(done), 'pressures': count['seen'] + count['partial'] + count['missed'],
            'quiet': count['calm'] + count['false_alarm']}


def describe(board, square, attackers):
    """'Pedone in g2 ← torre in g8, dietro la donna in g7'."""
    def one(s):
        front = chess.SquareSet(chess.between(s, square) & board.occupied)
        behind = ' e '.join(f'{NAMES[board.piece_type_at(f)]} in {chess.square_name(f)}' for f in front)
        return f"{NAMES[board.piece_type_at(s)]} in {chess.square_name(s)}" + (f' (dietro: {behind})' if behind else '')
    return f"{NAMES[board.piece_type_at(square)].capitalize()} in {chess.square_name(square)} ← {', '.join(one(s) for s in attackers)}"


def install(app, database, now):
    class AnswerBody(BaseModel):
        # The player's pieces under new pressure; empty: none.
        squares: list[str] = Field(max_length=16)

    def question(row):
        before, move = chess.Board(row['before_fen']), chess.Move.from_uci(row['move'])
        after = before.copy(stack=False)
        after.push(move)
        return {'id': row['id'], 'beforeFen': row['before_fen'], 'fen': after.fen(), 'color': 'w' if after.turn else 'b', 'move': row['move'],
                'label': explain.label(before, move),
                'pieces': [chess.square_name(s) for s in chess.SquareSet(after.occupied_co[after.turn] & ~after.kings)]}

    @app.get('/api/pressure/summary')
    def pressure_summary():
        with database() as con:
            return summary(con)

    @app.post('/api/pressure/next')
    def pressure_next():
        with database() as con:
            pending = con.execute('SELECT * FROM pressure_checks WHERE answered_at IS NULL ORDER BY created_at DESC LIMIT 1').fetchone()
            if pending:
                return question(pending)
            rows = con.execute('''SELECT id,revision,initial_fen,moves,analysis,analysis_version FROM games
                                  WHERE analysis IS NOT NULL AND source IN ('maia','drill','pgn')''').fetchall()
            last = {r['position']: {'right': right(r['outcome']), 'at': r['answered_at']} for r in con.execute(
                'SELECT position,outcome,answered_at FROM pressure_checks WHERE answered_at IS NOT NULL ORDER BY answered_at')}
        rng, timestamp = random.Random(), now()
        found = [i for row in rows for i in items_of(row)]
        # Even odds between something and nothing; half of the first kind cost the player a game position.
        kinds = rng.choice([['none'], rng.sample(['costly', 'some'], 2)])
        kinds = kinds + [k for k in ('some', 'costly', 'none') if k not in kinds]
        item = next((i for k in kinds for i in safety.order([i for i in found if i['kind'] == k], last, timestamp, rng)), None)
        if item is None:
            raise HTTPException(409, 'Servono partite analizzate: gioca una partita contro Maia o importane una, poi analizzala.')
        with database() as con:
            ident = str(uuid.uuid4())
            con.execute('INSERT INTO pressure_checks(id,created_at,game_id,ply,position,before_fen,move,targets) VALUES(?,?,?,?,?,?,?,?)',
                        (ident, timestamp, item['game'], item['ply'], item['position'], item['fen'], item['move'], json.dumps(item['targets'])))
            return question(con.execute('SELECT * FROM pressure_checks WHERE id=?', (ident,)).fetchone())

    @app.post('/api/pressure/{identity}/answer')
    def pressure_answer(identity: str, body: AnswerBody):
        with database() as con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT c.*,g.number,g.analysis FROM pressure_checks c JOIN games g ON g.id=c.game_id WHERE c.id=?', (identity,)).fetchone()
            if row is None:
                raise HTTPException(404, 'Domanda non trovata')
            if row['answered_at']:
                raise HTTPException(409, 'Domanda già risposta')
            said = sorted(set(body.squares))
            if not set(said) <= set(question(row)['pieces']):
                raise HTTPException(422, 'Scegli soltanto i tuoi pezzi')
            outcome = verdict(said, json.loads(row['targets']))
            con.execute('UPDATE pressure_checks SET said=?,outcome=?,answered_at=? WHERE id=?', (json.dumps(said), outcome, now(), identity))
            totals = summary(con)
        before, move = chess.Board(row['before_fen']), chess.Move.from_uci(row['move'])
        targets = new_targets(before, move)
        after = before.copy(stack=False)
        after.push(move)
        decision = next((d for d in load_analysis(row['analysis'] or '{}').get('decisions', []) if d['ply'] == row['ply'] and d['fen'] == after.fen()), None)
        cost = None
        if decision and punished_on(decision, targets):
            best, actual = decision['best'], decision['actual']
            cost = {'played': explain.label(after, chess.Move.from_uci(decision['played'])),
                    'reply': safety.after_move(decision['fen'], decision['played']).san(chess.Move.from_uci(actual['pv'][1])),
                    'before': objective(best, after.turn), 'after': objective(actual, after.turn),
                    'explanation': explain.explain(decision['fen'], decision['played'], best, actual) or live_eval.fallback(decision['fen'], best, actual)}
        return {'outcome': outcome, 'right': right(outcome), 'said': said,
                'targets': [{'square': chess.square_name(s), 'from': [chess.square_name(a) for a in by], 'text': describe(after, s, by)} for s, by in targets.items()],
                'cost': cost, 'gameId': row['game_id'], 'ply': row['ply'], 'number': row['number'], 'summary': totals}
