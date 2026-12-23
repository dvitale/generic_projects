from datetime import datetime, timedelta

import chess
from backend import conversion, daily, main, pressure, serious, training_schedule
from test_coach import client, seed_exercise
from test_pressure import MOVES, answer, ask, fresh, seed


def step(client, name):
    return next(s for s in client.get('/api/today').json()['steps'] if s['id'] == name)


def on(monkeypatch, turn):
    """The first day from today whose turn it is."""
    clock = datetime.fromisoformat(main.now())
    while ('safety', 'pressure', 'convert')[clock.date().toordinal() % 3] != turn:
        clock += timedelta(days=1)
    clock = clock.replace(hour=12)
    monkeypatch.setattr(main, 'now', lambda: clock.isoformat())


def test_the_day_has_three_steps_and_reviews_end_with_the_queue(client, monkeypatch):
    on(monkeypatch, 'pressure')
    found = client.get('/api/today').json()['steps']
    assert [s['id'] for s in found] == ['reviews', 'serious', 'pressure']
    assert found[0]['complete'] and found[1]['state'] == 'todo' and (found[2]['done'], found[2]['target']) == (0, 5)
    seed_exercise()
    reviews = step(client, 'reviews')
    assert not reviews['complete'] and reviews['next']['id'] == 'ex' and reviews['target'] == 5


def test_the_plan_takes_two_new_positions_and_only_costly_puzzles(client):
    seed_exercise()
    with main.database() as con:
        row = con.execute("SELECT * FROM exercises WHERE id='ex'").fetchone()
        con.execute("UPDATE exercises SET loss=200 WHERE id='ex'")
        for i, loss in enumerate((299, 300, 900, 500)):
            con.execute('INSERT INTO exercises(id,game_id,ply,initial_fen,history,theme,best_move,loss,due_at) VALUES(?,?,?,?,?,?,?,?,?)',
                        (f'n{i}', 'seed', i + 1, row['initial_fen'], '[]', 'Test', 'g6g7', loss, row['due_at']))
    assert {q['id'] for q in client.get('/api/training-plan').json()['queue']} == {'n2', 'n3'}
    # The others are still in the Puzzle list.
    assert {'ex', 'n0', 'n1'} <= {e['id'] for e in client.get('/api/exercises').json()}


def test_new_positions_are_shared_between_puzzles_and_prevention(client):
    seed_exercise()
    with main.database() as con:
        row = con.execute("SELECT * FROM exercises WHERE id='ex'").fetchone()
        for i in range(1, 7):
            con.execute('INSERT INTO exercises(id,game_id,ply,initial_fen,history,theme,best_move,loss,due_at) VALUES(?,?,?,?,?,?,?,?,?)',
                        (f'n{i}', 'seed', i, row['initial_fen'], '[]', 'Test', 'g6g7', 900, row['due_at']))
            con.execute('INSERT INTO prevention_positions(id,game_id,ply,initial_fen,history,original_move,due_at) VALUES(?,?,?,?,?,?,?)',
                        (f'p{i}', 'seed', i + 10, row['initial_fen'], '[]', 'g6g8', row['due_at']))
    assert sorted(q['kind'] for q in client.get('/api/training-plan').json()['queue']) == ['prevention', 'puzzle']


def test_a_lost_serious_game_asks_the_reason_and_leaves_a_rule(client):
    seed(serious=1, analysis_version=0)
    assert step(client, 'serious')['state'] == 'analyzing'
    with main.database() as con:
        con.execute('UPDATE games SET analysis_version=?', (len(MOVES),))
    assert step(client, 'serious')['state'] == 'cause'
    s = client.get('/api/serious').json()
    assert s['rule'] is None and (s['last']['error']['ply'], s['last']['error']['label'], s['last']['error']['reply']) == (20, '11. Nf5', 'Qxg2#')
    error, board = s['last']['error'], chess.Board(s['last']['error']['fen'])
    assert board.move_stack == [] and board.piece_at(chess.F5).symbol() == 'N' and error['move'].endswith('f5')
    assert board.san(chess.Move.from_uci(error['replyMove'])) == 'Qxg2#' and error['color'] == 'w'
    assert s['levels'][0]['overlooked'] == 1
    assert client.post('/api/games/g/cause', json={'cause': 'luck'}).status_code == 422
    assert client.post('/api/games/missing/cause', json={'cause': 'plan'}).status_code == 404
    assert client.post('/api/games/g/cause', json={'cause': 'alternative'}).json()['rule'] == 'Ho uno scacco o una cattura migliore?'
    s = client.post('/api/games/g/cause', json={'cause': 'threat'}).json()
    assert s['rule'] == 'Che cosa fa la sua ultima mossa?' and s['last']['state'] == 'done'
    assert step(client, 'serious')['complete']


def test_a_won_or_older_game_needs_no_correction_today(client):
    seed(serious=1, player_color='b')
    assert step(client, 'serious')['state'] == 'done'
    with main.database() as con:
        con.execute("UPDATE games SET created_at='2026-01-01T10:00:00+00:00'")
    assert step(client, 'serious')['state'] == 'todo'


def test_the_focus_alternates_and_falls_back_when_nothing_is_left_to_convert(client, monkeypatch):
    on(monkeypatch, 'convert')
    assert step(client, 'safety')['done'] == 0
    seed()
    assert step(client, 'convert')['target'] == 1
    g = client.post('/api/drills/convert:g/start', json={}).json()
    assert not step(client, 'convert')['complete']
    with main.database() as con:
        con.execute("UPDATE games SET termination='resign' WHERE id=?", (g['id'],))
    assert step(client, 'convert')['complete']
    on(monkeypatch, 'pressure')
    for i in range(5):
        assert step(client, 'pressure')['done'] == i
        answer(client, ask(client), 'g2')
    assert step(client, 'pressure')['complete']
    on(monkeypatch, 'safety')
    assert step(client, 'safety')['done'] == 0
    with main.database() as con:
        for i in range(5):
            con.execute('INSERT INTO safety_checks(id,created_at,game_id,ply,position,fen,move,safe,evidence,answered_at) VALUES(?,?,?,?,?,?,?,?,?,?)',
                        (str(i), main.now(), 'g', 20, '', '', '', 1, '{}', main.now()))
    assert step(client, 'safety')['complete']
