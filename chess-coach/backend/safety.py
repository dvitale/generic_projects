"""«È sicura?»: one move of the player's games, blunders punished at once and good moves mixed; tell which, and punish it."""
import json
import random
import uuid
from datetime import datetime, timedelta

import chess
from fastapi import HTTPException
from pydantic import BaseModel, Field

from . import explain, live_eval, prevention
from .engine import evaluator, flagged, load_analysis, objective

# A good move gives up less than this (expected score out of 1) against the best one: nothing between it and a blunder is asked.
SOUND_DROP = 0.05
FIRST_PLY = 8  # Earlier moves are nearly all sound: an opening position would give the answer away.
RETRY = timedelta(days=1)  # A wrong answer comes back after this, before the positions never seen.
REPLY_NODES = 100000
TRIES = 8  # Stored verdicts come from short searches: a deeper one confirms each question, or the next is tried.
RECENT = 30
_CACHE = {}  # game id -> (stamp, items): the stored analyses are large and rarely change.


def init_schema(con):
    con.execute('''CREATE TABLE IF NOT EXISTS safety_checks(
      id TEXT PRIMARY KEY, created_at TEXT NOT NULL, game_id TEXT NOT NULL REFERENCES games(id), ply INTEGER NOT NULL,
      position TEXT NOT NULL, fen TEXT NOT NULL, move TEXT NOT NULL, safe INTEGER NOT NULL, evidence TEXT NOT NULL,
      said_safe INTEGER, reply TEXT, outcome TEXT, answered_at TEXT)''')


def forcing(board, move):
    return board.is_capture(move) or board.gives_check(move)


def after_move(fen, uci):
    board = chess.Board(fen)
    board.push_uci(uci)
    return board


def loses(fen, actual):
    """Mated, or material down once the exchanges of the line are over: what the player can count on the board."""
    if actual['mate'] is not None:
        return actual['mate'] < 0
    board = chess.Board(fen)
    positions, taken = explain.walk(board, actual['pv'])
    return explain.settled(positions, actual['pv'], board.turn, taken) < explain.material(board, board.turn)


def kind(fen, played, best, actual):
    """'danger': a blunder punished at once by a capture, a check or a mate, that loses material or the king; 'sound': a good
    move that loses nothing and leaves the opponent a capture or a check, so looking for one is always needed; None: anything
    else, never asked. An even trade that only misses something better is a mistake, but not an unsafe move."""
    if not best['pv'] or not actual['pv'] or not prevention.safe(best):
        return None
    after = after_move(fen, played)
    if after.is_game_over():
        return None
    if prevention.blunder(best, actual):
        return 'danger' if len(actual['pv']) > 1 and forcing(after, chess.Move.from_uci(actual['pv'][1])) and loses(fen, actual) else None
    return 'sound' if prevention.drop(best, actual) < SOUND_DROP and any(forcing(after, m) for m in after.legal_moves) and not loses(fen, actual) else None


def items_of(row):
    stamp = (row['revision'], row['analysis_version'], len(row['analysis']))
    found = _CACHE.get(row['id'])
    if found is None or found[0] != stamp:
        items = []
        for d in load_analysis(row['analysis']).get('decisions', []):
            what = None if d['ply'] < FIRST_PLY or d.get('forced') or d.get('missedMate') else kind(d['fen'], d['played'], d['best'], d['actual'])
            if what and not (what == 'sound' and flagged(d)):
                items.append({'kind': what, 'game': row['id'], 'ply': d['ply'], 'fen': d['fen'], 'move': d['played'],
                              'position': ' '.join(d['fen'].split()[:4]) + ' ' + d['played']})
        found = _CACHE[row['id']] = (stamp, items)
    return found[1]


def order(items, last, now, rng):
    """Wrong answers old enough first, then positions never asked, then the ones answered longest ago."""
    items = list({i['position']: i for i in items}.values())
    rng.shuffle(items)

    def key(item):
        seen = last.get(item['position'])
        if seen is None:
            return 1, ''
        retry = not seen['right'] and datetime.fromisoformat(now) - datetime.fromisoformat(seen['at']) >= RETRY
        return (0 if retry else 2), seen['at']
    return sorted(items, key=key)


def right(outcome):
    return outcome in ('punished', 'trusted')


def summary(con):
    done = [r[0] for r in con.execute('SELECT outcome FROM safety_checks WHERE answered_at IS NOT NULL ORDER BY answered_at DESC LIMIT ?', (RECENT,))]
    count = {o: done.count(o) for o in ('punished', 'sensed', 'missed', 'trusted', 'false_alarm')}
    return {**count, 'answered': len(done), 'dangers': count['punished'] + count['sensed'] + count['missed'],
            'sound': count['trusted'] + count['false_alarm']}


def install(app, database, now):
    class AnswerBody(BaseModel):
        safe: bool
        # The opponent's reply that punishes the move: needed to call it unsafe.
        reply: str | None = Field(default=None, min_length=4, max_length=5)

    def question(row):
        after = after_move(row['fen'], row['move'])
        board = chess.Board(row['fen'])
        return {'id': row['id'], 'fen': row['fen'], 'color': 'w' if board.turn else 'b', 'move': row['move'],
                'label': explain.label(board, chess.Move.from_uci(row['move'])), 'afterFen': after.fen(),
                'replies': [m.uci() for m in after.legal_moves]}

    @app.get('/api/safety/summary')
    def safety_summary():
        with database() as con:
            return summary(con)

    @app.post('/api/safety/next')
    def safety_next():
        with database() as con:
            pending = con.execute('SELECT * FROM safety_checks WHERE answered_at IS NULL ORDER BY created_at DESC LIMIT 1').fetchone()
            # A question left open under an older rule is not asked again.
            if pending and kind(pending['fen'], pending['move'], *(json.loads(pending['evidence'])[k] for k in ('best', 'actual'))) == ('sound' if pending['safe'] else 'danger'):
                return question(pending)
            rows = con.execute("SELECT id,revision,analysis,analysis_version FROM games WHERE analysis IS NOT NULL AND source IN ('maia','drill','pgn')").fetchall()
            last = {r['position']: {'right': right(r['outcome']), 'at': r['answered_at']} for r in con.execute(
                'SELECT position,outcome,answered_at FROM safety_checks WHERE answered_at IS NOT NULL ORDER BY answered_at')}
        rng, timestamp = random.Random(), now()
        found = [i for row in rows for i in items_of(row)]
        groups = {k: order([i for i in found if i['kind'] == k], last, timestamp, rng) for k in ('danger', 'sound')}
        # An even chance each time, whatever came before: the kind of the next question cannot be guessed.
        kinds = rng.sample(['danger', 'sound'], 2)
        for item in [i for k in kinds for i in groups[k][:TRIES]]:
            best, actual = prevention.check(chess.Board(item['fen']), chess.Move.from_uci(item['move']))
            if kind(item['fen'], item['move'], best, actual) != item['kind']:
                continue
            with database() as con:
                ident = str(uuid.uuid4())
                con.execute('INSERT INTO safety_checks(id,created_at,game_id,ply,position,fen,move,safe,evidence) VALUES(?,?,?,?,?,?,?,?,?)',
                            (ident, timestamp, item['game'], item['ply'], item['position'], item['fen'], item['move'],
                             int(item['kind'] == 'sound'), json.dumps({'best': best, 'actual': actual})))
                return question(con.execute('SELECT * FROM safety_checks WHERE id=?', (ident,)).fetchone())
        raise HTTPException(409, 'Servono partite analizzate: gioca una partita contro Maia o importane una, poi analizzala.')

    @app.post('/api/safety/{identity}/answer')
    def safety_answer(identity: str, body: AnswerBody):
        with database() as con:
            row = con.execute('SELECT c.*, g.number FROM safety_checks c JOIN games g ON g.id=c.game_id WHERE c.id=?', (identity,)).fetchone()
        if row is None:
            raise HTTPException(404, 'Domanda non trovata')
        if row['answered_at']:
            raise HTTPException(409, 'Domanda già risposta')
        evidence = json.loads(row['evidence'])
        best, actual = evidence['best'], evidence['actual']
        board, after = chess.Board(row['fen']), after_move(row['fen'], row['move'])
        white, reply, after_reply = board.turn == chess.WHITE, None, None
        if not body.safe:
            try:
                reply = chess.Move.from_uci(body.reply or '')
            except ValueError:
                reply = None
            if reply not in after.legal_moves:
                raise HTTPException(422, 'Gioca la risposta dell’avversario che punisce la mossa')
            e = evaluator.evaluate(after, reply, REPLY_NODES)
            after_reply = {**e, 'cp': -e['cp'], 'mate': -e['mate'] if e['mate'] is not None else None}
        if row['safe']:
            outcome = 'trusted' if body.safe else 'false_alarm'
        elif body.safe:
            outcome = 'missed'
        else:
            # Any reply that keeps the move a blunder punishes it, not only Stockfish's first choice.
            punishes = body.reply == actual['pv'][1] or prevention.blunder(best, after_reply)
            outcome = 'punished' if punishes else 'sensed'
        # The capture to count: the one the player feared, else Stockfish's reply.
        answered = body.reply if reply else actual['pv'][1] if len(actual['pv']) > 1 else None
        why = explain.sound(row['fen'], row['move'], answered) if row['safe'] and answered else None
        with database() as con:
            con.execute('BEGIN IMMEDIATE')
            saved = con.execute('UPDATE safety_checks SET said_safe=?,reply=?,outcome=?,answered_at=? WHERE id=? AND answered_at IS NULL',
                                (int(body.safe), None if body.safe else body.reply, outcome, now(), identity))
            if not saved.rowcount:
                raise HTTPException(409, 'Domanda già risposta')
            totals = summary(con)
        line = None
        if not row['safe']:
            line = explain.explain(row['fen'], row['move'], best, actual) or live_eval.fallback(row['fen'], best, actual)
        return {'outcome': outcome, 'right': right(outcome), 'safe': bool(row['safe']), 'before': objective(best, white),
                'after': objective(actual, white), 'reply': after.san(reply) if reply else None,
                'replyScore': objective(after_reply, white) if after_reply else None,
                'bestReply': actual['san'][1] if len(actual['san']) > 1 else None,
                'explanation': line, 'why': why, 'gameId': row['game_id'], 'ply': row['ply'], 'number': row['number'], 'summary': totals}
