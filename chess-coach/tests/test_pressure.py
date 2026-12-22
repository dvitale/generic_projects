import json

import chess
import pytest
from backend import main, pressure, safety
from test_coach import client
from test_safety import evidence

# The serious game #268: 10…Rg8 joins the queen on the g file, 11. Nf5 leaves g2 to the king alone, 11…Qxg2#.
MOVES = 'e2e4 e7e5 g1f3 d7d6 f1c4 g7g5 d2d4 d8e7 c1g5 f7f6 g5e3 f8h6 e3h6 g8h6 d1d2 e7g7 e1g1 h6f7 f3h4 h8g8 h4f5 g7g2'.split()


@pytest.fixture(autouse=True)
def fresh():
    pressure._CACHE.clear()


def seed(ident='g', moves=MOVES, ply=20, best=evidence(423, pv=['f2f4']), actual=evidence(-99999, -1, pv=['h4f5', 'g7g2']), **columns):
    board = main.reconstruct(chess.STARTING_FEN, moves[:ply])
    d = {'ply': ply, 'fen': board.fen(), 'played': moves[ply], 'playedSan': '', 'best': best, 'actual': actual, 'theme': '', 'forced': False}
    columns = {'id': ident, 'initial_fen': chess.STARTING_FEN, 'moves': json.dumps(moves), 'player_color': 'w' if board.turn else 'b', 'elo': 800, 'title': 'Partita',
               'created_at': main.now(), 'analysis': json.dumps({'decisions': [d], 'moves': [d]}), 'analysis_version': len(moves), 'source': 'maia', **columns}
    with main.database() as con:
        con.execute(f"INSERT INTO games({','.join(columns)}) VALUES({','.join('?' * len(columns))})", tuple(columns.values()))


def quiet():
    seed('quiet', ['e2e4', 'e7e5', 'g1f3', 'a7a6', 'b1c3', 'h7h6', 'a2a3', 'a6a5', 'h2h3', 'b7b6', 'd2d3'], 10, evidence(30, pv=['d2d4']), evidence(20, pv=['d2d3']))


def ask(client):
    return client.post('/api/pressure/next').json()


def answer(client, q, *squares):
    return client.post(f"/api/pressure/{q['id']}/answer", json={'squares': squares})


def names(targets):
    return {chess.square_name(s): sorted(chess.square_name(a) for a in by) for s, by in targets.items()}


def test_a_rook_joining_its_queen_bears_on_what_the_queen_already_attacked():
    before = main.reconstruct(chess.STARTING_FEN, MOVES[:19])
    assert names(pressure.new_targets(before, chess.Move.from_uci('h8g8'))) == {'g2': ['g8']}


def test_discovered_lines_count_and_the_same_piece_from_another_square_does_not():
    board = chess.Board('4k3/8/8/3n4/8/8/3P4/4K3 b - - 0 1')
    assert names(pressure.new_targets(chess.Board('3rk3/8/8/3n4/8/8/3P4/4K3 b - - 0 1'), chess.Move.from_uci('d5b6'))) == {'d2': ['d8']}
    assert names(pressure.new_targets(board, chess.Move.from_uci('d5b6'))) == {}
    # The rook already bore on d2 from d8.
    assert names(pressure.new_targets(chess.Board('3rk3/8/8/8/8/8/3P4/4K3 b - - 0 1'), chess.Move.from_uci('d8d6'))) == {}


def test_the_piece_is_named_and_the_cost_in_the_game_is_shown(client):
    seed()
    q = ask(client)
    assert q['move'] == 'h8g8' and q['color'] == 'w' and 'g2' in q['pieces'] and 'g1' not in q['pieces']
    # Neither the question nor a repeated request gives the answer away.
    assert not {'targets', 'gameId', 'kind'} & set(q) and ask(client)['id'] == q['id']
    assert answer(client, q, 'g7').status_code == 422
    r = answer(client, q, 'g2').json()
    assert (r['outcome'], r['right']) == ('seen', True)
    assert r['targets'] == [{'square': 'g2', 'from': ['g8'], 'text': 'Pedone in g2 ← torre in g8 (dietro: donna in g7)'}]
    assert (r['cost']['played'], r['cost']['reply']) == ('11. Nf5', 'Qxg2#') and r['cost']['explanation']['text']
    assert answer(client, q).status_code == 409
    assert r['summary']['seen'] == r['summary']['pressures'] == 1


def test_missing_it_and_naming_too_much(client):
    seed()
    assert answer(client, ask(client)).json()['outcome'] == 'missed'
    assert answer(client, ask(client), 'g2', 'd4').json()['outcome'] == 'partial'
    assert answer(client, ask(client), 'd4').json()['outcome'] == 'missed'


def test_a_quiet_move_is_calm_or_a_false_alarm(client):
    quiet()
    r = answer(client, ask(client)).json()
    assert r['outcome'] == 'calm' and r['targets'] == [] and r['cost'] is None
    assert answer(client, ask(client), 'e4').json()['outcome'] == 'false_alarm'
    assert client.get('/api/pressure/summary').json()['quiet'] == 2


def test_without_games_and_in_the_first_moves_nothing_is_asked(client, monkeypatch):
    assert client.post('/api/pressure/next').status_code == 409
    seed()
    monkeypatch.setattr(pressure, 'FIRST_PLY', 30)
    assert client.post('/api/pressure/next').status_code == 409


def test_something_and_nothing_are_equally_likely(client, monkeypatch):
    seed(); quiet()
    drawn = []
    monkeypatch.setattr(pressure.random, 'Random', lambda: type('R', (), {'choice': lambda s, o: drawn.append(o) or o[0], 'sample': lambda s, o, n: o, 'shuffle': lambda s, o: None})())
    ask(client)
    assert drawn == [[['none'], ['costly', 'some']]]


def test_overlooked_counts_the_blunders_the_last_move_announced(client):
    seed()
    with main.database() as con:
        row = con.execute("SELECT * FROM games WHERE id='g'").fetchone()
        assert pressure.overlooked(row, json.loads(row['analysis'])['decisions']) == 1
