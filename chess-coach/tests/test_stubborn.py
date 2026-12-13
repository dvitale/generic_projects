from datetime import datetime
from urllib.parse import quote

import chess

from test_coach import client, seed_exercise
from backend import main, stubborn

# Puzzle #40-10B: the knight on e5 is pinned by Re8 against Qe2 and ...f6 wins it; b4 drives the bishop away first.
HISTORY = ["e2e4","e7e5","g1f3","g8f6","f3e5","f6e4","d1e2","d7d5","d2d4","f8b4","c2c3","b4a5","b1d2","e4d2","c1d2","e8g8","g2g3","f8e8"]
KEY = '7k/8/5KQ1/8/8/8/8/8 w - -'


def board():
    b = chess.Board()
    for m in HISTORY:
        b.push_uci(m)
    return b


def test_wrong_moves_are_grouped_by_what_they_lose_and_the_pin_is_named():
    lines = {'f1g2': ['f7f6', 'f2f4', 'f6e5', 'd4e5'], 'e2e3': ['f7f6', 'f2f4', 'f6e5'],
             'e2h5': ['g7g6', 'h5h6', 'f7f6', 'f2f4', 'f6e5'], 'e2f3': ['f7f6'],
             'e5c6': ['e8e2', 'f1e2', 'b7c6'], 'd2e3': ['c7c5', 'e5f3']}
    groups = stubborn.groups(board(), lines)
    first = groups[0]
    assert sorted(first['moves']) == ['Bg2', 'Qe3', 'Qf3', 'Qh5'] and first['lever'] == '…f6'
    assert first['what'] == 'perdono il cavallo in e5'
    assert first['pin'].startswith('Il cavallo in e5 è inchiodato dalla torre in e8 contro la donna in e2')
    queen = next(g for g in groups if g['moves'] == ['Nc6'])
    assert queen['what'] == 'perde la donna in e2' and queen['lever'] == '…Rxe2+'
    assert stubborn.summary(groups, 6).startswith('4 delle tue 6 mosse sbagliate perdono il cavallo in e5 per …f6')


def test_a_slower_mate_is_not_read_as_a_loss():
    b = chess.Board('7k/8/5KQ1/8/8/8/6P1/8 w - - 0 2')
    [slow] = stubborn.groups(b, {'g6e8': ['h8h7', 'e8h5', 'h7g8', 'h5h7']}, {'g6e8'})
    assert slow['kind'] == 'slow' and slow['what'].startswith('vince ancora, ma più lentamente')


def test_a_move_that_stays_won_is_not_read_as_refuted():
    # Puzzle 33-22B: Nxe7 and Nxh6 stay at +9/+10 against Nxd6#; they were "refuted" with a line ending at +10,
    # even one where Stockfish later gives the rook back (Rxa6 ... Qxa6), still at +9.
    b = chess.Board('B2qkb2/3brp2/p2p3p/2p1pNp1/4P3/3P2BP/1PPQ1PP1/R4RK1 w - - 1 22')
    lines = {'f5e7': ['f8e7', 'a8d5', 'h6h5', 'a1a6', 'd8c8', 'd3d4', 'c8a6', 'd4c5', 'h5h4'], 'f5h6': ['f8h6', 'a1a6', 'e7e6'],
             'f5g7': ['f8g7', 'a1a6', 'e8f8']}
    won, knight = stubborn.groups(b, lines, won=set(lines))
    assert won['kind'] == 'won' and won['what'] == 'vincono ancora, ma lasciano sfuggire il matto'
    assert won['moves'] == ['Nxe7', 'Nxh6'] and won['line'] == ['f5e7', 'f8e7', 'a8d5', 'h6h5', 'a1a6', 'd8c8']
    assert stubborn.summary([won, knight], 3) == '2 delle tue 3 mosse sbagliate vincono ancora, ma lasciano sfuggire il matto: Nxe7, Nxh6.'
    assert knight['moves'] == ['Ng7+'] and knight['what'] == 'perde il cavallo in g7'


def test_the_right_idea_too_early_and_the_threat_of_the_solution():
    b = board()
    lines = {'d2e3': ['c7c5', 'e5f3'], 'f1g2': ['f7f6', 'f2f4', 'f6e5']}
    [early] = stubborn.order(b, 'b2b4', lines)
    assert early['move'] == 'Be3'
    assert "il pedone in c3 inchiodato dall'alfiere in a5 contro il re" in early['text'] and 'b4 attacca prima' in early['text']
    threat = stubborn.threat(b, 'b2b4', 'f7f6')
    assert 'minaccia bxa5' in threat['text'] and 'comunque …f6, rispondi bxa5' in threat['text']


def test_stubborn_needs_three_wrong_tries_in_a_session_or_four_different_moves():
    assert not stubborn.is_stubborn([('s', 'a', ''), ('s', 'b', '')])
    assert stubborn.is_stubborn([('s', 'a', ''), ('s', 'a', ''), ('s', 'b', '')])
    assert stubborn.is_stubborn([('s1', 'a', ''), ('s2', 'b', ''), ('s3', 'c', ''), ('s4', 'd', '')])


def guess(client, session, move, version):
    return client.post('/api/exercises/ex/attempts', json={'session_id': session, 'move': move, 'version': version}).json()


def test_the_panel_waits_for_a_try_shows_groups_while_open_and_the_rest_once_closed(client):
    seed_exercise()
    with main.database() as con:
        con.execute("UPDATE exercises SET position_key=? WHERE id='ex'", (KEY,))
    s = client.post('/api/exercises/ex/sessions').json()['id']
    assert client.get('/api/exercises/ex/stubborn', params={'session_id': s}).json() == {'active': False}
    for version, move in enumerate(['g6g8', 'g6h7', 'g6e8']):
        assert not guess(client, s, move, version)['success']
    open_ = client.get('/api/exercises/ex/stubborn', params={'session_id': s}).json()
    assert open_['active'] and not open_['closed'] and open_['wrong'] == 3 and 'order' not in open_
    assert sum(len(g['moves']) for g in open_['groups']) == 3
    client.post('/api/exercises/ex/reveal', json={'session_id': s})
    closed = client.get('/api/exercises/ex/stubborn', params={'session_id': s}).json()
    assert closed['closed'] and 'order' in closed and 'threat' in closed
    # A new session: nothing before its first try, so the first answer stays independent.
    s2 = client.post('/api/exercises/ex/sessions').json()['id']
    assert client.get('/api/exercises/ex/stubborn', params={'session_id': s2}).json() == {'active': True, 'waiting': True}


def test_a_puzzle_opens_from_its_code_in_any_spelling(client):
    seed_exercise()
    with main.database() as con:
        con.execute("UPDATE games SET number=46 WHERE id='seed'")
    for code in ('#46-1B', 'PUZZLE #46-1b', ' 46 - 1 W '):
        assert client.get('/api/exercises/code/' + quote(code)).json()['id'] == 'ex'
    assert client.get('/api/exercises/code/%2346-1N').status_code == 404
    assert client.get('/api/exercises/code/abc').status_code == 422


def test_a_stubborn_puzzle_comes_back_after_a_day_not_four_hours(client):
    seed_exercise()
    with main.database() as con:
        con.execute("UPDATE exercises SET position_key=? WHERE id='ex'", (KEY,))
        con.execute("INSERT INTO puzzle_sessions(id,exercise_id,created_at,status,guesses,exposure) VALUES('old','ex',?,'revealed',3,'review')", (main.now(),))
        for move in ('g6g8', 'g6h7', 'g6e8'):
            con.execute("INSERT INTO attempts(exercise_id,move,success,assisted,created_at,session_id,is_first,exposure) VALUES('ex',?,0,0,?,'old',0,'review')", (move, main.now()))
    s = client.post('/api/exercises/ex/sessions').json()['id']
    result = guess(client, s, 'g6g7', 0)
    assert result['success'] and result['scheduled']
    hours = (datetime.fromisoformat(result['dueAt']) - datetime.fromisoformat(main.now())).total_seconds() / 3600
    assert 23 < hours <= 24
