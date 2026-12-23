import json

import chess
import pytest
from backend import main, safety
from test_coach import client

# 1. e4 e5 2. Qh5 Nc6 3. Qxe5+?? drops the queen.
# After 1. e4 d5, 2. exd5 is sound and leaves Black a capture to look at.
MOVES = ['e2e4', 'e7e5', 'd1h5', 'b8c6', 'h5e5']


@pytest.fixture(autouse=True)
def from_the_first_move(monkeypatch):
    monkeypatch.setattr(safety, 'FIRST_PLY', 0)
    safety._CACHE.clear()


def evidence(cp=0, mate=None, pv=()):
    return {'cp': cp, 'mate': mate, 'pv': list(pv), 'san': [], 'perspective': 'w'}


def game(ident, moves, best, actual, forced=False):
    board = chess.Board()
    for m in moves[:-1]:
        board.push_uci(m)
    decision = {'ply': len(moves) - 1, 'fen': board.fen(), 'played': moves[-1], 'playedSan': '', 'best': best, 'actual': actual, 'theme': '', 'forced': forced}
    with main.database() as con:
        con.execute('''INSERT INTO games(id,initial_fen,moves,player_color,elo,title,created_at,analysis,analysis_version,source)
                       VALUES(?,?,?,?,?,?,?,?,?,?)''', (ident, chess.STARTING_FEN, json.dumps(moves), 'w', 600, 'Partita', main.now(),
                    json.dumps({'decisions': [decision], 'moves': [decision]}), len(moves), 'maia'))


def danger():
    game('danger', MOVES, evidence(30, pv=['f1c4']), evidence(-800, pv=['h5e5', 'c6e5']))


def sound():
    game('sound', ['e2e4', 'd7d5', 'e4d5'], evidence(30, pv=['e4d5', 'd8d5']), evidence(30, pv=['e4d5', 'd8d5']))


def answer(client, q, **body):
    return client.post(f"/api/safety/{q['id']}/answer", json=body)


def test_a_dangerous_move_must_be_punished_on_the_board(client):
    danger()
    q = client.post('/api/safety/next').json()
    assert q['move'] == 'h5e5' and q['color'] == 'w' and 'c6e5' in q['replies']
    # Neither the question nor a repeated request says whether the move is safe.
    assert not {'safe', 'evidence', 'gameId', 'kind'} & set(q) and client.post('/api/safety/next').json()['id'] == q['id']
    assert answer(client, q, safe=False).status_code == 422
    assert answer(client, q, safe=False, reply='e1e2').status_code == 422
    r = answer(client, q, safe=False, reply='c6e5').json()
    assert (r['outcome'], r['right'], r['safe'], r['reply']) == ('punished', True, False, 'Nxe5') and r['explanation']['text']
    assert answer(client, q, safe=True).status_code == 409
    assert r['summary']['punished'] == r['summary']['dangers'] == 1


def test_sensing_the_danger_is_not_finding_it_and_missing_it_is_wrong(client):
    danger()
    r = answer(client, client.post('/api/safety/next').json(), safe=False, reply='e8e7')
    assert r.status_code == 422  # The king cannot step into the attacked square: only legal replies count.
    q = client.post('/api/safety/next').json()
    assert answer(client, q, safe=False, reply='g8e7').json()['outcome'] == 'sensed'
    assert answer(client, client.post('/api/safety/next').json(), safe=True).json()['outcome'] == 'missed'


def test_a_sound_move_is_trusted_or_a_false_alarm(client):
    sound()
    assert answer(client, client.post('/api/safety/next').json(), safe=True).json()['outcome'] == 'trusted'
    r = answer(client, client.post('/api/safety/next').json(), safe=False, reply='d8d5').json()
    assert r['outcome'] == 'false_alarm' and not r['right'] and r['replyScore'] and r['explanation'] is None
    assert r['why'] == 'exd5 ha già preso un pedone, quindi 2… Qxd5 non cattura il pedone gratis: è un cambio alla pari e dopo non perdi altro.'
    assert client.get('/api/safety/summary').json()['sound'] == 2


def test_moves_in_between_are_never_asked(client):
    assert client.post('/api/safety/next').status_code == 409
    fen = main.reconstruct(chess.STARTING_FEN, MOVES[:-1]).fen()
    ask = lambda move, best, actual: safety.kind(fen, move, best, actual)
    best = evidence(30, pv=['f1c4'])
    assert ask('h5e5', best, evidence(-800, pv=['h5e5', 'c6e5'])) == 'danger'
    # A blunder answered by a quiet move, an inaccuracy, and a position already lost.
    assert ask('h5h4', best, evidence(-800, pv=['h5h4', 'a7a6'])) is None
    assert ask('h5h4', best, evidence(-100, pv=['h5h4', 'd8h4'])) is None
    assert ask('h5e5', evidence(-300, pv=['f1c4']), evidence(-900, pv=['h5e5', 'c6e5'])) is None


def test_an_even_trade_is_never_called_unsafe_and_an_old_question_about_it_is_dropped(client):
    # Knights traded: a blunder for the score, but nothing is lost on the board. With a piece falling afterwards it is a danger.
    fen = '4k3/8/2n5/8/3n4/5N2/8/4K1R1 w - - 0 1'
    best, trade = evidence(500, pv=['g1g8']), ['f3d4', 'c6d4']
    assert safety.kind(fen, 'f3d4', best, evidence(-300, pv=trade)) is None
    assert safety.kind(fen, 'f3d4', best, evidence(-300, pv=trade + ['g1g2', 'd4f3', 'e1e2', 'f3g1'])) is None  # The rook had moved: nothing taken.
    assert safety.kind(fen, 'f3d4', best, evidence(-300, pv=trade + ['e1f2', 'd4f3', 'f2f1', 'f3g1'])) == 'danger'
    assert safety.kind(fen, 'f3d4', best, evidence(-99990, mate=-5, pv=trade)) == 'danger'
    # A good score does not make a piece given away safe.
    assert safety.kind(fen, 'g1g6', evidence(900, pv=['f3d4']), evidence(890, pv=['g1g6', 'd4f3'])) is None
    danger()
    with main.database() as con:
        con.execute('INSERT INTO safety_checks(id,created_at,game_id,ply,position,fen,move,safe,evidence) VALUES(?,?,?,?,?,?,?,?,?)',
                    ('old', main.now(), 'danger', 0, 'p', fen, 'f3d4', 0, json.dumps({'best': best, 'actual': evidence(-300, pv=trade)})))
    q = client.post('/api/safety/next').json()
    assert q['id'] != 'old' and q['move'] == 'h5e5' and client.post('/api/safety/next').json()['id'] == q['id']


def test_the_first_moves_are_left_out(client, monkeypatch):
    monkeypatch.setattr(safety, 'FIRST_PLY', 8)
    danger()
    assert client.post('/api/safety/next').status_code == 409


def test_a_wrong_answer_returns_after_a_day_before_new_positions():
    import random
    items = [{'position': p} for p in ('new', 'wrong', 'recent', 'known')]
    last = {'wrong': {'right': False, 'at': '2026-12-20T10:00:00+00:00'}, 'recent': {'right': False, 'at': '2026-12-22T09:00:00+00:00'},
            'known': {'right': True, 'at': '2026-12-01T10:00:00+00:00'}}
    found = safety.order(items + items[:1], last, '2026-12-22T10:00:00+00:00', random.Random(1))
    assert [i['position'] for i in found] == ['wrong', 'new', 'known', 'recent']
